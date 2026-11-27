"""Memoria a largo plazo: recuerdos guardados en SQLite y buscados por significado.

Dos piezas:
    - Embebedor: convierte textos en vectores (embeddings) con Ollama.
    - Memoria: guarda cada recuerdo (texto + vector) en una base de datos SQLite
      y busca los más parecidos a una pregunta con la similitud coseno.

SQLite es una base de datos completa dentro de UN archivo (data/memoria.db).
Viene incluida con Python (módulo sqlite3). Se habla con ella en SQL, el
lenguaje estándar de las bases de datos:
    CREATE TABLE  -> crear una tabla (como una hoja de cálculo con columnas fijas)
    INSERT INTO   -> añadir una fila
    SELECT        -> leer filas
    DELETE        -> borrar filas
"""

import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

# EmbeddingGemma rinde mejor si sabe qué es cada texto (medido en
# ejemplos/embeddings.py: 3/4 sin prefijos, 4/4 con ellos).
PREFIJO_CONSULTA = "task: search result | query: "
PREFIJO_DOCUMENTO = "title: none | text: "


class Embebedor:
    """Convierte textos en vectores normalizados (longitud 1) usando Ollama."""

    def __init__(self, modelo: str, cliente=None):
        import ollama

        self.modelo = modelo
        self.cliente = cliente if cliente is not None else ollama.Client()

    def documentos(self, textos: list[str]) -> np.ndarray:
        return self._vectores([PREFIJO_DOCUMENTO + t for t in textos])

    def consulta(self, texto: str) -> np.ndarray:
        return self._vectores([PREFIJO_CONSULTA + texto])[0]

    def _vectores(self, textos: list[str]) -> np.ndarray:
        respuesta = self.cliente.embed(model=self.modelo, input=textos)
        vectores = np.array(respuesta["embeddings"], dtype=np.float32)
        # Normalizar: así la similitud coseno es un simple producto escalar
        return vectores / np.linalg.norm(vectores, axis=1, keepdims=True)


@dataclass(frozen=True)
class Recuerdo:
    id: int
    texto: str
    creado: datetime


@dataclass(frozen=True)
class Resultado:
    recuerdo: Recuerdo
    similitud: float


class Memoria:
    """Guarda, lista, borra y busca recuerdos."""

    def __init__(
        self,
        ruta: Path | str,
        documentos: Callable[[list[str]], np.ndarray],
        consulta: Callable[[str], np.ndarray],
        reloj: Callable[[], datetime] = datetime.now,
    ):
        """`documentos` y `consulta` son las funciones que crean los vectores.

        Normalmente las de un Embebedor; en los tests, unas falsas. Usamos
        ":memory:" como ruta en los tests: una base de datos que solo vive en
        la RAM y desaparece al terminar.
        """
        if str(ruta) != ":memory:":
            Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        # SEGURIDAD ENTRE HILOS: por defecto SQLite prohíbe usar la conexión desde
        # un hilo distinto del que la creó (el HUD la crea en un hilo y la usa en
        # otro). check_same_thread=False lo permite, y el CERROJO garantiza que
        # nunca la usen dos hilos a la vez (lo mismo que en temporizadores.py).
        self._conexion = sqlite3.connect(str(ruta), check_same_thread=False)
        self._cerrojo = threading.Lock()
        self._documentos = documentos
        self._consulta = consulta
        self._reloj = reloj
        # IF NOT EXISTS: la primera vez crea la tabla; las siguientes no hace nada
        self._conexion.execute(
            """
            CREATE TABLE IF NOT EXISTS recuerdos (
                id     INTEGER PRIMARY KEY AUTOINCREMENT,  -- número único automático
                texto  TEXT NOT NULL,
                creado TEXT NOT NULL,                      -- fecha en formato ISO
                vector BLOB NOT NULL                       -- el embedding, en bytes
            )
            """
        )
        self._conexion.commit()

    def guardar(self, texto: str) -> Recuerdo:
        texto = texto.strip()
        vector = self._documentos([texto])[0].astype(np.float32)
        creado = self._reloj()
        # Los ? son "parámetros": SQLite inserta los valores de forma SEGURA.
        # Nunca construyas SQL juntando textos con f-strings: si el texto
        # contuviera comillas o código SQL, podría romper o borrar la base de
        # datos (un ataque clásico llamado "inyección SQL").
        with self._cerrojo:
            cursor = self._conexion.execute(
                "INSERT INTO recuerdos (texto, creado, vector) VALUES (?, ?, ?)",
                (texto, creado.isoformat(), vector.tobytes()),
            )
            self._conexion.commit()  # commit: guarda los cambios en el disco
        return Recuerdo(cursor.lastrowid, texto, creado)

    def listar(self) -> list[Recuerdo]:
        with self._cerrojo:
            filas = self._conexion.execute(
                "SELECT id, texto, creado FROM recuerdos ORDER BY id"
            ).fetchall()
        return [
            Recuerdo(id_, texto, datetime.fromisoformat(creado)) for id_, texto, creado in filas
        ]

    def borrar(self, id_recuerdo: int) -> bool:
        with self._cerrojo:
            cursor = self._conexion.execute("DELETE FROM recuerdos WHERE id = ?", (id_recuerdo,))
            self._conexion.commit()
        return cursor.rowcount > 0  # rowcount: cuántas filas se han borrado

    def borrar_todo(self) -> int:
        with self._cerrojo:
            cursor = self._conexion.execute("DELETE FROM recuerdos")
            self._conexion.commit()
        return cursor.rowcount

    def buscar(self, consulta: str, maximo: int = 3, umbral: float = 0.0) -> list[Resultado]:
        """Los recuerdos más parecidos a la consulta, de más a menos parecido."""
        with self._cerrojo:
            filas = self._conexion.execute(
                "SELECT id, texto, creado, vector FROM recuerdos"
            ).fetchall()
        if not filas:
            return []

        # np.frombuffer convierte los bytes guardados de nuevo en un vector.
        # El embedding de la consulta se calcula FUERA del cerrojo: tarda unos
        # milisegundos y no hace falta bloquear la base de datos mientras tanto.
        matriz = np.stack([np.frombuffer(fila[3], dtype=np.float32) for fila in filas])
        similitudes = matriz @ self._consulta(consulta)  # todas las similitudes de golpe

        orden = np.argsort(similitudes)[::-1]  # argsort ordena de menor a mayor; [::-1] lo invierte
        resultados = []
        for i in orden[:maximo]:
            if similitudes[i] < umbral:
                break  # están ordenados: los siguientes son aún menores
            id_, texto, creado, _ = filas[i]
            recuerdo = Recuerdo(id_, texto, datetime.fromisoformat(creado))
            resultados.append(Resultado(recuerdo, float(similitudes[i])))
        return resultados

    def cerrar(self) -> None:
        with self._cerrojo:
            self._conexion.close()

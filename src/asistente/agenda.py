"""Agenda: calendario de eventos y tablero de tareas por sprints (estilo Trello).

Todo se guarda en data/agenda.db (SQLite, en tu disco). Sin cuentas ni nube.

Tres tablas RELACIONADAS:
    eventos  (calendario)   id, titulo, fecha, hora, notas
    sprints                 id, nombre, inicio, fin
    tareas   (tablero)      id, titulo, descripcion, estado, sprint_id -> sprints.id

sprint_id es una CLAVE FORÁNEA: el número de una fila de otra tabla. Así cada
tarea "apunta" a su sprint sin copiar sus datos. ON DELETE SET NULL: si se borra
un sprint, sus tareas no desaparecen, se quedan "sin sprint".

Igual que Memoria: segura entre hilos (check_same_thread=False + cerrojo).
"""

import difflib
import sqlite3
import threading
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

from asistente.comandos import quitar_tildes
from asistente.config import RAIZ_PROYECTO

RUTA_AGENDA = RAIZ_PROYECTO / "data" / "agenda.db"
ESTADOS = ("pendiente", "en_curso", "hecha")  # las tres columnas del tablero
_SELECT_TAREAS = "SELECT id, titulo, descripcion, estado, sprint_id FROM tareas"
NOMBRES_ESTADO = {"pendiente": "Por hacer", "en_curso": "En curso", "hecha": "Hecho"}


@dataclass(frozen=True)
class Evento:
    id: int
    titulo: str
    fecha: str  # "AAAA-MM-DD": en texto ISO, así se ordena bien alfabéticamente
    hora: str | None  # "HH:MM" o None si es de todo el día
    notas: str = ""


@dataclass(frozen=True)
class Sprint:
    id: int
    nombre: str
    inicio: str | None
    fin: str | None


@dataclass(frozen=True)
class Tarea:
    id: int
    titulo: str
    descripcion: str
    estado: str
    sprint_id: int | None


def como_diccionario(objeto) -> dict:
    """Para enviar al HUD (JSON). asdict convierte una dataclass en diccionario."""
    return asdict(objeto)


class Agenda:
    def __init__(self, ruta: Path | str = RUTA_AGENDA):
        if str(ruta) != ":memory:":
            Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        self._conexion = sqlite3.connect(str(ruta), check_same_thread=False)
        self._conexion.execute("PRAGMA foreign_keys = ON")  # SQLite no las activa por defecto
        self._cerrojo = threading.Lock()
        # executescript: varias órdenes SQL de golpe
        self._conexion.executescript(
            """
            CREATE TABLE IF NOT EXISTS eventos (
                id     INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL,
                fecha  TEXT NOT NULL,
                hora   TEXT,
                notas  TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS sprints (
                id     INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                inicio TEXT,
                fin    TEXT
            );
            CREATE TABLE IF NOT EXISTS tareas (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo      TEXT NOT NULL,
                descripcion TEXT NOT NULL DEFAULT '',
                estado      TEXT NOT NULL DEFAULT 'pendiente'
                            CHECK (estado IN ('pendiente', 'en_curso', 'hecha')),
                sprint_id   INTEGER REFERENCES sprints(id) ON DELETE SET NULL
            );
            """
        )
        self._conexion.commit()

    def _ejecutar(self, sql: str, parametros: tuple = ()) -> sqlite3.Cursor:
        """Ejecuta una orden de escritura con el cerrojo y guarda los cambios."""
        with self._cerrojo:
            cursor = self._conexion.execute(sql, parametros)
            self._conexion.commit()
            return cursor

    def _consultar(self, sql: str, parametros: tuple = ()) -> list[tuple]:
        with self._cerrojo:
            return self._conexion.execute(sql, parametros).fetchall()

    # ============================================================ Eventos
    def crear_evento(
        self, titulo: str, fecha: date, hora: str | None = None, notas: str = ""
    ) -> Evento:
        cursor = self._ejecutar(
            "INSERT INTO eventos (titulo, fecha, hora, notas) VALUES (?, ?, ?, ?)",
            (titulo.strip(), fecha.isoformat(), hora, notas),
        )
        return Evento(cursor.lastrowid, titulo.strip(), fecha.isoformat(), hora, notas)

    def eventos_entre(self, desde: date, hasta: date) -> list[Evento]:
        """Eventos entre dos fechas (incluidas), ordenados por fecha y hora."""
        filas = self._consultar(
            # Las fechas en formato ISO se comparan bien como texto: "2026-12-01" < "2026-12-15"
            # IFNULL(hora, ''): los de todo el día (sin hora) van primero
            "SELECT id, titulo, fecha, hora, notas FROM eventos "
            "WHERE fecha BETWEEN ? AND ? ORDER BY fecha, IFNULL(hora, '')",
            (desde.isoformat(), hasta.isoformat()),
        )
        return [Evento(*fila) for fila in filas]  # *fila: reparte la tupla en los argumentos

    def eventos_del_mes(self, ano: int, mes: int) -> list[Evento]:
        primero = date(ano, mes, 1)
        siguiente = date(ano + (mes == 12), mes % 12 + 1, 1)  # True cuenta como 1
        return self.eventos_entre(primero, siguiente - timedelta(days=1))

    def borrar_evento(self, id_evento: int) -> bool:
        return self._ejecutar("DELETE FROM eventos WHERE id = ?", (id_evento,)).rowcount > 0

    # ============================================================ Sprints
    def crear_sprint(
        self, nombre: str, inicio: date | None = None, fin: date | None = None
    ) -> Sprint:
        datos = (nombre.strip(), inicio and inicio.isoformat(), fin and fin.isoformat())
        cursor = self._ejecutar("INSERT INTO sprints (nombre, inicio, fin) VALUES (?, ?, ?)", datos)
        return Sprint(cursor.lastrowid, *datos)

    def sprints(self) -> list[Sprint]:
        return [
            Sprint(*f)
            for f in self._consultar("SELECT id, nombre, inicio, fin FROM sprints ORDER BY id")
        ]

    def sprint_actual(self, hoy: date) -> Sprint | None:
        """El sprint que incluye hoy; si no hay ninguno, el último creado."""
        sprints = self.sprints()
        for sprint in sprints:
            if sprint.inicio and sprint.fin and sprint.inicio <= hoy.isoformat() <= sprint.fin:
                return sprint
        return sprints[-1] if sprints else None

    def borrar_sprint(self, id_sprint: int) -> bool:
        return self._ejecutar("DELETE FROM sprints WHERE id = ?", (id_sprint,)).rowcount > 0

    def buscar_sprint(self, nombre: str) -> Sprint | None:
        return _el_mas_parecido(nombre, self.sprints(), lambda s: s.nombre)

    # ============================================================ Tareas
    def crear_tarea(
        self,
        titulo: str,
        sprint_id: int | None = None,
        descripcion: str = "",
        estado: str = "pendiente",
    ) -> Tarea:
        cursor = self._ejecutar(
            "INSERT INTO tareas (titulo, descripcion, estado, sprint_id) VALUES (?, ?, ?, ?)",
            (titulo.strip(), descripcion, estado, sprint_id),
        )
        return Tarea(cursor.lastrowid, titulo.strip(), descripcion, estado, sprint_id)

    def tareas(self, sprint_id: int | None = None, todas: bool = False) -> list[Tarea]:
        """Las tareas de un sprint (o las que no tienen sprint), o todas."""
        if todas:
            filas = self._consultar(f"{_SELECT_TAREAS} ORDER BY id")
        else:
            # "IS ?" (y no "= ?") porque en SQL NULL = NULL no es verdadero, pero NULL IS NULL sí
            filas = self._consultar(
                f"{_SELECT_TAREAS} WHERE sprint_id IS ? ORDER BY id",
                (sprint_id,),
            )
        return [Tarea(*f) for f in filas]

    def mover_tarea(self, id_tarea: int, estado: str) -> bool:
        if estado not in ESTADOS:
            raise ValueError(f"Estado desconocido: {estado}")
        return (
            self._ejecutar("UPDATE tareas SET estado = ? WHERE id = ?", (estado, id_tarea)).rowcount
            > 0
        )

    def borrar_tarea(self, id_tarea: int) -> bool:
        return self._ejecutar("DELETE FROM tareas WHERE id = ?", (id_tarea,)).rowcount > 0

    def buscar_tarea(self, texto: str) -> Tarea | None:
        return _el_mas_parecido(texto, self.tareas(todas=True), lambda t: t.titulo)

    def cerrar(self) -> None:
        with self._cerrojo:
            self._conexion.close()


def _el_mas_parecido(texto: str, elementos: list, nombre_de):
    """El elemento cuyo nombre más se parece al texto (o None si ninguno se parece).

    Por voz, nadie dice el título exacto ("la tarea del logo" -> "Diseñar el logo").
    Primero buscamos si uno contiene al otro; si no, difflib mide el parecido
    entre textos (0 = nada que ver, 1 = idénticos).
    """
    clave = quitar_tildes(texto).lower().strip()
    if not clave:
        return None
    for elemento in elementos:
        nombre = quitar_tildes(nombre_de(elemento)).lower()
        if clave in nombre or nombre in clave:
            return elemento
    nombres = {quitar_tildes(nombre_de(e)).lower(): e for e in elementos}
    parecidos = difflib.get_close_matches(clave, list(nombres), n=1, cutoff=0.6)
    return nombres[parecidos[0]] if parecidos else None

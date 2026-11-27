"""Tests de la memoria con una base de datos en RAM y embeddings FALSOS.

Los embeddings falsos son muy simples: cada palabra "enciende" una posición
del vector. Así, dos textos que comparten palabras se parecen. No entiende
significados como el modelo real, pero es predecible: perfecto para probar
NUESTRA lógica (guardar, buscar, ordenar, borrar).
"""

import threading
import zlib
from datetime import datetime

import numpy as np
import pytest

from asistente.memoria import Embebedor, Memoria

DIMENSIONES = 64


def vector_falso(texto: str) -> np.ndarray:
    vector = np.zeros(DIMENSIONES, dtype=np.float32)
    for palabra in texto.lower().replace("?", "").replace("¿", "").split():
        vector[zlib.crc32(palabra.encode()) % DIMENSIONES] += 1  # crc32: un "hash" estable
    norma = np.linalg.norm(vector)
    return vector / norma if norma else vector


@pytest.fixture
def memoria():
    m = Memoria(
        ":memory:",
        documentos=lambda textos: np.stack([vector_falso(t) for t in textos]),
        consulta=vector_falso,
        reloj=lambda: datetime(2026, 11, 27, 18, 0),
    )
    yield m
    m.cerrar()


def test_guardar_y_listar(memoria):
    memoria.guardar("  El perro se llama Toby  ")
    memoria.guardar("Soy alérgico a los frutos secos")

    recuerdos = memoria.listar()

    assert [r.texto for r in recuerdos] == [
        "El perro se llama Toby",  # sin los espacios sobrantes
        "Soy alérgico a los frutos secos",
    ]
    assert [r.id for r in recuerdos] == [1, 2]
    assert recuerdos[0].creado == datetime(2026, 11, 27, 18, 0)


def test_buscar_devuelve_el_mas_parecido_primero(memoria):
    memoria.guardar("El perro se llama Toby")
    memoria.guardar("Mi cumpleaños es en marzo")
    memoria.guardar("Trabajo de programador")

    resultados = memoria.buscar("¿cómo se llama el perro?", maximo=2)

    assert resultados[0].recuerdo.texto == "El perro se llama Toby"
    assert resultados[0].similitud > resultados[1].similitud
    assert len(resultados) == 2


def test_buscar_respeta_el_umbral(memoria):
    memoria.guardar("El perro se llama Toby")
    memoria.guardar("Mi cumpleaños es en marzo")

    resultados = memoria.buscar("perro Toby", umbral=0.5)

    assert [r.recuerdo.texto for r in resultados] == ["El perro se llama Toby"]


def test_buscar_en_memoria_vacia(memoria):
    assert memoria.buscar("lo que sea") == []


def test_borrar(memoria):
    recuerdo = memoria.guardar("Algo que olvidar")

    assert memoria.borrar(recuerdo.id) is True
    assert memoria.borrar(recuerdo.id) is False  # ya no existe
    assert memoria.listar() == []


def test_borrar_todo(memoria):
    memoria.guardar("Uno")
    memoria.guardar("Dos")

    assert memoria.borrar_todo() == 2
    assert memoria.listar() == []


def test_texto_con_comillas_no_rompe_la_base_de_datos(memoria):
    """Gracias a los parámetros ?, un texto "malicioso" se guarda como texto normal."""
    peligroso = "'); DROP TABLE recuerdos; --"

    memoria.guardar(peligroso)

    assert memoria.listar()[0].texto == peligroso  # la tabla sigue ahí, intacta


def test_los_recuerdos_sobreviven_al_cerrar(tmp_path):
    """Lo importante de una memoria a largo plazo: persiste entre sesiones."""
    ruta = tmp_path / "datos" / "memoria.db"  # la carpeta "datos" aún no existe

    def documentos(textos):
        return np.stack([vector_falso(t) for t in textos])

    primera = Memoria(ruta, documentos, vector_falso)
    primera.guardar("El perro se llama Toby")
    primera.cerrar()

    segunda = Memoria(ruta, documentos, vector_falso)  # "otro día"
    assert [r.texto for r in segunda.listar()] == ["El perro se llama Toby"]
    segunda.cerrar()


def test_se_puede_usar_desde_otros_hilos(memoria):
    """El bug que encontró el HUD: la memoria se crea en un hilo y se usa en otro."""
    errores = []

    def trabajar(n):
        try:
            for i in range(20):
                memoria.guardar(f"Recuerdo {n}-{i}")
                memoria.buscar("Recuerdo")
        except Exception as error:
            errores.append(error)

    hilos = [threading.Thread(target=trabajar, args=(n,)) for n in range(4)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()

    assert errores == []
    assert len(memoria.listar()) == 80  # 4 hilos x 20: no se ha perdido ninguno


class ClienteEmbedFalso:
    def __init__(self):
        self.entradas = []

    def embed(self, model, input):
        self.entradas.extend(input)
        return {"embeddings": [[3.0, 4.0] for _ in input]}


def test_embebedor_pone_prefijos_y_normaliza():
    cliente = ClienteEmbedFalso()
    embebedor = Embebedor("falso", cliente=cliente)

    vector = embebedor.consulta("hola")
    embebedor.documentos(["dato"])

    assert cliente.entradas == ["task: search result | query: hola", "title: none | text: dato"]
    assert np.allclose(vector, [0.6, 0.8])  # [3, 4] tiene longitud 5 -> [3/5, 4/5]

"""Tests de las herramientas de memoria (con la memoria de embeddings falsos)."""

import numpy as np
import pytest

from asistente.herramientas.recuerdos import configurar_recuerdos
from asistente.herramientas.registro import RegistroHerramientas
from asistente.memoria import Memoria
from tests.test_memoria import vector_falso


@pytest.fixture
def entorno():
    memoria = Memoria(
        ":memory:", lambda textos: np.stack([vector_falso(t) for t in textos]), vector_falso
    )
    registro = RegistroHerramientas()
    configurar_recuerdos(registro, memoria)
    yield memoria, registro
    memoria.cerrar()


def test_recordar_guarda(entorno):
    memoria, registro = entorno

    resultado = registro.ejecutar("recordar_dato", {"dato": "El perro se llama Toby"})

    assert resultado == "Guardado en la memoria: El perro se llama Toby"
    assert [r.texto for r in memoria.listar()] == ["El perro se llama Toby"]


def test_no_guarda_duplicados(entorno):
    memoria, registro = entorno
    registro.ejecutar("recordar_dato", {"dato": "El perro se llama Toby"})

    resultado = registro.ejecutar("recordar_dato", {"dato": "el perro se llama toby"})

    assert resultado.startswith("Ya lo tenía guardado")
    assert len(memoria.listar()) == 1


def test_olvidar_el_mas_parecido(entorno):
    memoria, registro = entorno
    memoria.guardar("El perro se llama Toby")
    memoria.guardar("El cumpleaños es en marzo")

    resultado = registro.ejecutar("olvidar_dato", {"que": "el perro Toby"})

    assert resultado == "He olvidado: El perro se llama Toby"
    assert [r.texto for r in memoria.listar()] == ["El cumpleaños es en marzo"]


def test_olvidar_algo_que_no_existe_no_borra_nada(entorno):
    memoria, registro = entorno
    memoria.guardar("El perro se llama Toby")

    resultado = registro.ejecutar("olvidar_dato", {"que": "coche rojo"})

    assert resultado.startswith("No encuentro")
    assert len(memoria.listar()) == 1


def test_consultar_memoria(entorno):
    memoria, registro = entorno
    assert "vacía" in registro.ejecutar("consultar_memoria", {})

    memoria.guardar("El perro se llama Toby")

    assert "- El perro se llama Toby" in registro.ejecutar("consultar_memoria", {})

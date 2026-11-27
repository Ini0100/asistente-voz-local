"""Tests de temporizadores y recordatorios.

Para no esperar minutos de verdad, usamos temporizadores de centésimas de
segundo y un threading.Event para saber cuándo han sonado.
"""

import threading
from datetime import datetime

import pytest

from asistente.herramientas import REGISTRO, temporizadores
from asistente.herramientas.temporizadores import GestorTemporizadores


@pytest.fixture
def gestor(monkeypatch):
    """Un gestor nuevo para cada test, con el reloj congelado a las 17:00."""
    nuevo = GestorTemporizadores(reloj=lambda: datetime(2026, 11, 27, 17, 0))
    monkeypatch.setattr(temporizadores, "GESTOR", nuevo)
    yield nuevo  # con yield, lo de después se ejecuta al terminar el test
    nuevo.cancelar_todos()  # limpieza: que no queden hilos sonando


def test_el_temporizador_suena_y_desaparece(gestor):
    sonado = threading.Event()
    avisos = []
    gestor.al_sonar = lambda aviso: (avisos.append(aviso), sonado.set())

    gestor.programar(0.05, "¡Ya!")

    assert sonado.wait(timeout=2)  # espera a que suene (máximo 2 s)
    assert avisos == ["¡Ya!"]
    assert gestor.pendientes() == []


def test_cancelar_evita_que_suene(gestor):
    avisos = []
    gestor.al_sonar = avisos.append

    gestor.programar(0.2, "No debería sonar")
    assert gestor.cancelar_todos() == 1
    threading.Event().wait(0.3)  # esperamos más de lo que tardaría en sonar

    assert avisos == []


def test_herramienta_poner_temporizador(gestor):
    resultado = REGISTRO.ejecutar("poner_temporizador", {"minutos": 10, "motivo": "la pizza"})

    assert resultado == "Temporizador de 10 minutos puesto. Sonará a las 17:10:00."
    pendiente = gestor.pendientes()[0]
    assert pendiente.aviso == "Ha terminado el temporizador de 10 minutos: la pizza."
    assert pendiente.descripcion == "Temporizador de 10 minutos (la pizza)"


@pytest.mark.parametrize(
    ("argumentos", "duracion"),
    [
        ({"segundos": 6}, "6 segundos"),  # el caso que falló con el modelo real
        ({"minutos": 1, "segundos": 30}, "2 minutos"),  # 1,5 min se redondea
        ({"minutos": 90}, "1 h y 30 min"),
    ],
)
def test_temporizador_con_segundos_y_minutos(gestor, argumentos, duracion):
    assert f"Temporizador de {duracion} puesto" in REGISTRO.ejecutar(
        "poner_temporizador", argumentos
    )


@pytest.mark.parametrize("argumentos", [{}, {"minutos": 0}, {"minutos": -5}, {"minutos": 100_000}])
def test_duracion_fuera_de_rango(gestor, argumentos):
    assert REGISTRO.ejecutar("poner_temporizador", argumentos).startswith("Error")
    assert gestor.pendientes() == []


@pytest.mark.parametrize(
    ("hora", "esperado"),
    [
        ("18:30", "hoy a las 18:30"),
        ("09:00", "mañana a las 09:00"),  # las 9:00 ya han pasado (son las 17:00)
    ],
)
def test_recordatorio_hoy_o_manana(gestor, hora, esperado):
    resultado = REGISTRO.ejecutar("poner_recordatorio", {"hora": hora, "motivo": "llamar"})

    assert esperado in resultado


def test_recordatorio_con_hora_invalida(gestor):
    resultado = REGISTRO.ejecutar("poner_recordatorio", {"hora": "las seis", "motivo": "x"})

    assert resultado.startswith("Error")


def test_consultar_y_cancelar(gestor):
    assert "No hay" in REGISTRO.ejecutar("consultar_temporizadores", {})

    REGISTRO.ejecutar("poner_temporizador", {"minutos": 90})
    lista = REGISTRO.ejecutar("consultar_temporizadores", {})
    assert "todavía no han sonado" in lista
    assert "Temporizador de 1 h y 30 min: sonará a las 18:30, dentro de 1 h y 30 min" in lista
    assert "Ha terminado" not in lista  # el texto que confundía al modelo

    assert REGISTRO.ejecutar("cancelar_temporizadores", {}) == (
        "Cancelados 1 temporizadores o recordatorios."
    )

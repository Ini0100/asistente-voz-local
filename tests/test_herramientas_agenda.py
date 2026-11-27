"""Tests de las herramientas de agenda y de la de control de pantalla."""

from datetime import date

import pytest

from asistente.agenda import Agenda
from asistente.herramientas import REGISTRO, interfaz
from asistente.herramientas.agenda import configurar_agenda
from asistente.herramientas.registro import RegistroHerramientas

HOY = date(2026, 11, 27)  # viernes


@pytest.fixture
def entorno():
    agenda = Agenda(":memory:")
    registro = RegistroHerramientas()
    cambios = []
    configurar_agenda(registro, agenda, al_cambiar=lambda: cambios.append(1), hoy=lambda: HOY)
    yield agenda, registro, cambios
    agenda.cerrar()


def test_crear_evento_con_fecha_y_hora_habladas(entorno):
    agenda, registro, cambios = entorno

    resultado = registro.ejecutar(
        "crear_evento", {"titulo": "Dentista", "fecha": "el viernes", "hora": "5 de la tarde"}
    )

    assert (
        resultado
        == "Evento «Dentista» apuntado en el calendario para el viernes 4 de diciembre a las 17:00."
    )
    evento = agenda.eventos_del_mes(2026, 12)[0]
    assert (evento.fecha, evento.hora) == ("2026-12-04", "17:00")
    assert cambios == [1]  # el HUD recibe el aviso para actualizarse


def test_fecha_incomprensible_no_crea_nada(entorno):
    agenda, registro, cambios = entorno

    resultado = registro.ejecutar("crear_evento", {"titulo": "Algo", "fecha": "algún día"})

    assert resultado.startswith("Error")
    assert agenda.eventos_del_mes(2026, 11) == [] and cambios == []


def test_consultar_agenda_de_la_semana(entorno):
    agenda, registro, _ = entorno
    agenda.crear_evento("Dentista", date(2026, 11, 30), "10:00")
    agenda.crear_evento("Muy lejos", date(2027, 3, 1))
    sprint = agenda.crear_sprint("Sprint 1", date(2026, 11, 23), date(2026, 12, 6))
    agenda.crear_tarea("Diseñar el logo", sprint.id)
    hecha = agenda.crear_tarea("Ya terminada", sprint.id)
    agenda.mover_tarea(hecha.id, "hecha")

    texto = registro.ejecutar("consultar_agenda", {"periodo": "semana"})

    assert "- lunes 30 de noviembre a las 10:00: Dentista" in texto
    assert "Muy lejos" not in texto
    assert "- Diseñar el logo (Por hacer)" in texto
    assert "Ya terminada" not in texto  # las hechas no se cuentan como pendientes


def test_crear_tarea_va_al_sprint_actual(entorno):
    agenda, registro, _ = entorno
    sprint = agenda.crear_sprint("Sprint 1", date(2026, 11, 23), date(2026, 12, 6))

    resultado = registro.ejecutar("crear_tarea", {"titulo": "Grabar la demo"})

    assert "en el Sprint 1" in resultado
    assert agenda.tareas(sprint.id)[0].titulo == "Grabar la demo"


def test_mover_tarea_por_parte_del_titulo(entorno):
    agenda, registro, _ = entorno
    agenda.crear_tarea("Diseñar el logo")

    resultado = registro.ejecutar("mover_tarea", {"tarea": "el logo", "estado": "hecha"})

    assert resultado == "Tarea «Diseñar el logo» movida a «Hecho»."
    assert agenda.tareas()[0].estado == "hecha"


def test_mover_tarea_inexistente(entorno):
    _, registro, cambios = entorno

    assert registro.ejecutar("mover_tarea", {"tarea": "volar", "estado": "hecha"}).startswith(
        "Error"
    )
    assert cambios == []


# ------------------------------------------------------------------ Control de pantalla
def test_controlar_interfaz_con_pantalla(monkeypatch):
    ordenes = []
    monkeypatch.setattr(interfaz, "al_ordenar", ordenes.append)

    resultado = REGISTRO.ejecutar("controlar_interfaz", {"accion": "cerrar_chat"})

    assert ordenes == ["cerrar_chat"]
    assert resultado == "Hecho en la pantalla: cerrar el chat de texto."


def test_controlar_interfaz_sin_pantalla_no_finge(monkeypatch):
    """En la terminal no hay pantalla: la herramienta lo dice, no dice "hecho"."""
    monkeypatch.setattr(interfaz, "al_ordenar", None)

    assert REGISTRO.ejecutar("controlar_interfaz", {"accion": "abrir_mapa"}).startswith("Error")


def test_controlar_interfaz_solo_acciones_de_la_lista(monkeypatch):
    ordenes = []
    monkeypatch.setattr(interfaz, "al_ordenar", ordenes.append)

    assert REGISTRO.ejecutar("controlar_interfaz", {"accion": "borrar_disco"}).startswith("Error")
    assert ordenes == []

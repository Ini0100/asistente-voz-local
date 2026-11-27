"""Tests de la agenda (base de datos en RAM)."""

import threading
from datetime import date

import pytest

from asistente.agenda import Agenda


@pytest.fixture
def agenda():
    a = Agenda(":memory:")
    yield a
    a.cerrar()


def test_eventos_del_mes_ordenados(agenda):
    agenda.crear_evento("Cena", date(2026, 12, 24), "21:00")
    agenda.crear_evento("Navidad", date(2026, 12, 25))
    agenda.crear_evento("Dentista", date(2026, 12, 24), "10:30")
    agenda.crear_evento("Otro mes", date(2027, 1, 1))

    eventos = agenda.eventos_del_mes(2026, 12)

    assert [e.titulo for e in eventos] == ["Dentista", "Cena", "Navidad"]


def test_eventos_de_diciembre_no_se_cuelan_en_enero(agenda):
    """Caso límite: el mes 12 y el cambio de año."""
    agenda.crear_evento("Nochevieja", date(2026, 12, 31))

    assert agenda.eventos_del_mes(2027, 1) == []
    assert len(agenda.eventos_del_mes(2026, 12)) == 1


def test_borrar_evento(agenda):
    evento = agenda.crear_evento("Algo", date(2026, 12, 1))

    assert agenda.borrar_evento(evento.id)
    assert not agenda.borrar_evento(evento.id)


def test_tablero_por_sprints(agenda):
    sprint = agenda.crear_sprint("Sprint 1", date(2026, 11, 23), date(2026, 12, 6))
    agenda.crear_tarea("Diseñar el logo", sprint.id)
    agenda.crear_tarea("Tarea suelta")

    assert [t.titulo for t in agenda.tareas(sprint.id)] == ["Diseñar el logo"]
    assert [t.titulo for t in agenda.tareas(None)] == ["Tarea suelta"]  # las que no tienen sprint
    assert len(agenda.tareas(todas=True)) == 2


def test_mover_tarea_entre_columnas(agenda):
    tarea = agenda.crear_tarea("Programar el HUD")

    agenda.mover_tarea(tarea.id, "en_curso")

    assert agenda.tareas()[0].estado == "en_curso"
    with pytest.raises(ValueError):
        agenda.mover_tarea(tarea.id, "inventado")


def test_la_base_de_datos_rechaza_estados_invalidos(agenda):
    """CHECK en la tabla: aunque el código fallara, SQLite no acepta un estado raro."""
    import sqlite3

    with pytest.raises(sqlite3.IntegrityError):
        agenda.crear_tarea("x", estado="inventado")


def test_borrar_sprint_deja_sus_tareas_sin_sprint(agenda):
    """ON DELETE SET NULL: las tareas sobreviven a su sprint."""
    sprint = agenda.crear_sprint("Sprint 1")
    agenda.crear_tarea("Tarea", sprint.id)

    agenda.borrar_sprint(sprint.id)

    assert agenda.tareas(None)[0].titulo == "Tarea"


def test_sprint_actual(agenda):
    agenda.crear_sprint("Pasado", date(2026, 11, 1), date(2026, 11, 14))
    actual = agenda.crear_sprint("Actual", date(2026, 11, 23), date(2026, 12, 6))
    agenda.crear_sprint("Futuro", date(2026, 12, 7), date(2026, 12, 20))

    assert agenda.sprint_actual(date(2026, 11, 27)) == actual


@pytest.mark.parametrize(
    ("busqueda", "esperado"),
    [
        ("diseñar el logo", "Diseñar el logo"),  # igual, sin mayúsculas
        ("logo", "Diseñar el logo"),  # una parte del título
        ("disenar logo", "Diseñar el logo"),  # sin tilde y sin "el": parecido
        # Limitación conocida: hacen falta palabras en común con el título
        ("la de la interfaz", None),
        ("comprar pan", None),  # nada que ver
    ],
)
def test_buscar_tarea_por_voz(agenda, busqueda, esperado):
    agenda.crear_tarea("Diseñar el logo")
    agenda.crear_tarea("Programar el HUD")

    encontrada = agenda.buscar_tarea(busqueda)

    assert (encontrada.titulo if encontrada else None) == esperado


def test_segura_entre_hilos(agenda):
    def crear(n):
        for i in range(25):
            agenda.crear_tarea(f"tarea {n}-{i}")

    hilos = [threading.Thread(target=crear, args=(n,)) for n in range(4)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()

    assert len(agenda.tareas(todas=True)) == 100

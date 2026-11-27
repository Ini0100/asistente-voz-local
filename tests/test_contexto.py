"""Tests de la descripción de fecha y hora.

@pytest.mark.parametrize ejecuta el MISMO test con varios datos distintos:
así probamos casos límite (domingo, enero, diciembre, medianoche...) sin
repetir código.
"""

from datetime import datetime

import pytest

from asistente.contexto import contexto_actual, describir_momento, saludo


@pytest.mark.parametrize(
    ("momento", "esperado"),
    [
        (datetime(2026, 11, 25, 17, 42), "miércoles 25 de noviembre de 2026, 17:42"),
        (datetime(2026, 1, 1, 0, 0), "jueves 1 de enero de 2026, 00:00"),
        (datetime(2026, 12, 27, 9, 5), "domingo 27 de diciembre de 2026, 09:05"),
        (datetime(2026, 6, 1, 23, 59), "lunes 1 de junio de 2026, 23:59"),
    ],
)
def test_describir_momento(momento, esperado):
    assert describir_momento(momento) == esperado


@pytest.mark.parametrize(
    ("hora", "esperado"),
    [
        (6, "Buenos días"),  # justo en el límite: los límites son donde más fallos hay
        (13, "Buenos días"),
        (14, "Buenas tardes"),
        (20, "Buenas tardes"),
        (21, "Buenas noches"),
        (0, "Buenas noches"),
        (5, "Buenas noches"),
    ],
)
def test_saludo_segun_la_hora(hora, esperado):
    assert saludo(datetime(2026, 11, 25, hora, 30)) == esperado


def test_contexto_con_recuerdos():
    texto = contexto_actual(datetime(2026, 11, 25, 17, 42), recuerdos=["Le gusta el té"])

    assert "Cosas que recuerdas del usuario" in texto
    assert "- Le gusta el té" in texto


def test_contexto_sin_recuerdos_no_menciona_la_memoria():
    assert "recuerdas" not in contexto_actual(datetime(2026, 11, 25, 17, 42), recuerdos=[])


def test_contexto_incluye_la_fecha():
    texto = contexto_actual(datetime(2026, 11, 25, 17, 42))

    assert "miércoles 25 de noviembre de 2026, 17:42" in texto

"""Tests de la descripción de fecha y hora.

@pytest.mark.parametrize ejecuta el MISMO test con varios datos distintos:
así probamos casos límite (domingo, enero, diciembre, medianoche...) sin
repetir código.
"""

from datetime import datetime

import pytest

from asistente.contexto import contexto_actual, describir_momento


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


def test_contexto_incluye_la_fecha():
    texto = contexto_actual(datetime(2026, 11, 25, 17, 42))

    assert "miércoles 25 de noviembre de 2026, 17:42" in texto

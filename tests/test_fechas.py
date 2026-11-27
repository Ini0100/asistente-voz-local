"""Tests del intérprete de fechas y horas (hoy = viernes 27 de noviembre de 2026)."""

from datetime import date

import pytest

from asistente.fechas import interpretar_fecha, interpretar_hora

HOY = date(2026, 11, 27)  # viernes


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("hoy", date(2026, 11, 27)),
        ("mañana", date(2026, 11, 28)),
        ("Pasado mañana", date(2026, 11, 29)),
        ("el lunes", date(2026, 11, 30)),
        ("el próximo miércoles", date(2026, 12, 2)),
        ("el viernes", date(2026, 12, 4)),  # hoy es viernes: "el viernes" es el siguiente
        ("sábado que viene", date(2026, 11, 28)),
        ("dentro de 3 días", date(2026, 11, 30)),
        ("dentro de dos semanas", date(2026, 12, 11)),
        ("en una semana", date(2026, 12, 4)),
        ("15 de diciembre", date(2026, 12, 15)),
        ("para el 3 de enero", date(2027, 1, 3)),  # ya ha pasado este año: el que viene
        ("15 de marzo de 2028", date(2028, 3, 15)),
        ("24/12", date(2026, 12, 24)),
        ("1/2/27", date(2027, 2, 1)),
        ("2026-12-31", date(2026, 12, 31)),
        # Lo que no se entiende devuelve None (mejor que inventarse una fecha)
        ("31 de febrero", None),
        ("algún día", None),
        ("", None),
    ],
)
def test_interpretar_fecha(texto, esperado):
    assert interpretar_fecha(texto, HOY) == esperado


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("18:30", "18:30"),
        ("9:05", "09:05"),
        ("18h", "18:00"),
        ("a las 6 de la tarde", "18:00"),
        ("las 6 y media", "06:30"),
        ("seis y cuarto de la tarde", "18:15"),
        ("10 de la noche", "22:00"),
        ("8 de la mañana", "08:00"),
        ("mediodía", "12:00"),
        ("25:00", None),
        ("pronto", None),
    ],
)
def test_interpretar_hora(texto, esperado):
    assert interpretar_hora(texto) == esperado

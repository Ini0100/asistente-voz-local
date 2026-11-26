"""Tests del intérprete de comandos."""

import pytest

from asistente.comandos import interpretar_comando, quitar_tildes


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("/conversacion", "conversacion"),
        ("conversacion", "conversacion"),  # sin barra: el fallo que encontraste
        ("Conversación.", "conversacion"),  # tal cual lo transcribe Whisper
        ("  SALIR!  ", "salir"),
        ("¿Historial?", "historial"),
        ("/voz", "voz"),
        ("Reset", "reset"),
        ("Reposo.", "reposo"),
        # Lo que NO debe ser un comando:
        ("¿Cómo funciona un avión?", None),
        ("quiero salir a cenar", None),  # contiene "salir", pero no ES "salir"
        ("", None),
    ],
)
def test_interpretar_comando(texto, esperado):
    assert interpretar_comando(texto) == esperado


def test_quitar_tildes():
    assert quitar_tildes("Conversación rápida, ñandú") == "Conversacion rapida, nandu"

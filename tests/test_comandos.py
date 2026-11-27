"""Tests del intérprete de comandos."""

import pytest

from asistente.comandos import Comando, interpretar_comando, quitar_tildes


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("/conversacion", Comando("conversacion")),
        ("conversacion", Comando("conversacion")),  # sin barra: el fallo que encontraste
        ("Conversación.", Comando("conversacion")),  # tal cual lo transcribe Whisper
        ("  SALIR!  ", Comando("salir")),
        ("¿Historial?", Comando("historial")),
        ("/voz", Comando("voz")),
        ("Reset", Comando("reset")),
        ("Reposo.", Comando("reposo")),
        ("/memoria", Comando("memoria")),
        # Frases naturales para borrar la conversación
        ("Borra la conversación.", Comando("reset")),
        ("Empecemos de nuevo", Comando("reset")),
        ("Nueva conversación", Comando("reset")),
        ("borra la conversación de ayer sobre aviones", None),  # la frase debe ser exacta
        # Con argumento
        ("/olvidar 3", Comando("olvidar", "3")),
        ("Olvidar todo.", Comando("olvidar", "todo")),
        # Lo que NO debe ser un comando:
        ("¿Cómo funciona un avión?", None),
        ("quiero salir a cenar", None),  # contiene "salir", pero no ES "salir"
        ("salir a cenar", None),  # empieza por "salir", pero lleva más cosas
        ("olvidar", None),  # "olvidar" necesita saber QUÉ olvidar
        ("", None),
    ],
)
def test_interpretar_comando(texto, esperado):
    assert interpretar_comando(texto) == esperado


def test_quitar_tildes():
    assert quitar_tildes("Conversación rápida, ñandú") == "Conversacion rapida, nandu"

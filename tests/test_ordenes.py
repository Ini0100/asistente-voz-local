"""Tests de las órdenes de pantalla reconocidas con reglas."""

import pytest

from asistente.ordenes import interpretar_orden_pantalla


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Cierra el chat", "cerrar_chat"),
        ("Abre el chat.", "abrir_chat"),
        ("Muéstrame la conversación", "abrir_chat"),
        ("Pliega el chat, por favor", "cerrar_chat"),
        ("Quita el relieve del mapa", "desactivar_relieve"),
        ("Activa el relieve", "activar_relieve"),  # el caso que fallaba con el modelo
        ("Vuelve a poner el relieve", "activar_relieve"),  # y este
        ("Pon el 3D", "activar_relieve"),
        ("Abre el mapa", "abrir_mapa"),
        ("Cierra el mapa", "cerrar_mapa"),
        ("Abre el calendario", "abrir_calendario"),
        ("Abre la agenda", "abrir_calendario"),
        ("Enséñame el tablero de tareas", "abrir_tablero"),
        ("¿Me abres las tareas?", None),  # frase "rara": que la atienda el modelo
        ("Cierra la agenda", "cerrar_agenda"),
        ("Oculta el calendario", "cerrar_agenda"),
        # Lo que NO es una orden de pantalla (lo atiende el modelo con otras herramientas)
        ("Muéstrame el mapa de España", None),
        ("Abre la calculadora", None),
        ("Quita el volumen", None),
        ("¿Qué es un mapa?", None),
        ("Crea una tarea para el chat", None),
        ("", None),
    ],
)
def test_interpretar_orden_pantalla(texto, esperado):
    assert interpretar_orden_pantalla(texto) == esperado

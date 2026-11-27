"""Tests de las órdenes de pantalla reconocidas con reglas."""

import pytest

from asistente.ordenes import interpretar_atajo, interpretar_orden_pantalla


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


@pytest.mark.parametrize(
    ("texto", "titulo"),
    [
        ("Crea una tarea para preparar la presentación", "Preparar la presentación"),  # fallaba
        ("Añade la tarea: revisar el diseño.", "Revisar el diseño"),
        ("Apunta una nueva tarea de llamar al fontanero", "Llamar al fontanero"),
        ("crea tarea comprar pan", "Comprar pan"),
    ],
)
def test_atajo_crear_tarea(texto, titulo):
    assert interpretar_atajo(texto) == ("crear_tarea", {"titulo": titulo})


@pytest.mark.parametrize(
    ("texto", "tarea", "estado"),
    [
        ("Marca la tarea de la presentación como hecha", "presentación", "hecha"),  # fallaba
        ("Marca la tarea del logo como hecha.", "logo", "hecha"),
        ("Pasa diseñar el logo a en curso", "diseñar el logo", "en_curso"),
        ("Pon la tarea del README como pendiente", "README", "pendiente"),
        ("Mueve la presentación a por hacer", "presentación", "pendiente"),
    ],
)
def test_atajo_mover_tarea(texto, tarea, estado):
    assert interpretar_atajo(texto) == ("mover_tarea", {"tarea": tarea, "estado": estado})


@pytest.mark.parametrize(
    "texto",
    [
        "¿Qué tareas tengo?",
        "Pon el volumen al cincuenta por ciento",  # "pon ... a" pero no es una tarea
        "Abre el tablero de tareas",
        "Crea una tarea",  # sin título: mejor que el modelo pregunte cuál
    ],
)
def test_lo_que_no_es_crear_tarea(texto):
    assert interpretar_atajo(texto) is None

"""Herramienta: controlar la pantalla del HUD por voz ("cierra el chat", "quita el relieve").

Igual que el mapa: la herramienta no sabe que existe un HUD. Avisa al núcleo
mediante `al_ordenar`, y el núcleo lo convierte en un evento para la interfaz.
En la terminal no hay pantalla: `al_ordenar` es None y se lo decimos al modelo
(para que no diga "hecho" sin haber hecho nada, la lección de la Fase 7).
"""

from collections.abc import Callable

from asistente.herramientas.registro import REGISTRO, Parametro

ACCIONES = {
    "abrir_chat": "abrir el chat de texto",
    "cerrar_chat": "cerrar el chat de texto",
    "abrir_mapa": "abrir el mapa",
    "cerrar_mapa": "cerrar el mapa",
    "activar_relieve": "activar el relieve 3D del mapa",
    "desactivar_relieve": "desactivar el relieve 3D del mapa (vista plana)",
    "abrir_calendario": "abrir el calendario",
    "abrir_tablero": "abrir el tablero de tareas",
    "cerrar_agenda": "cerrar el calendario o el tablero",
}

# Lo que dice el asistente al obedecer una orden de pantalla reconocida por reglas
CONFIRMACIONES = {
    "abrir_chat": "Chat abierto.",
    "cerrar_chat": "Chat plegado.",
    "abrir_mapa": "Mapa en pantalla.",
    "cerrar_mapa": "Mapa cerrado.",
    "activar_relieve": "Relieve 3D activado.",
    "desactivar_relieve": "Vista plana.",
    "abrir_calendario": "Aquí tiene el calendario.",
    "abrir_tablero": "Aquí tiene el tablero de tareas.",
    "cerrar_agenda": "Agenda cerrada.",
}

# Lo fija el núcleo cuando hay pantalla (HUD). None = no hay pantalla (terminal).
al_ordenar: Callable[[str], None] | None = None


@REGISTRO.herramienta(
    "Controla la pantalla: abrir o cerrar el chat de texto, el mapa, el calendario o el "
    "tablero de tareas, y activar o desactivar el relieve 3D del mapa. Úsala cuando el "
    "usuario pida abrir, cerrar, mostrar, ocultar, plegar, desplegar, poner, quitar o "
    "volver a poner algo de la pantalla.",
    accion=Parametro("string", "Qué hacer en la pantalla", opciones=tuple(ACCIONES)),
)
def controlar_interfaz(accion: str) -> str:
    if al_ordenar is None:
        return "Error: ahora mismo no hay pantalla (el asistente funciona en modo terminal)."
    al_ordenar(accion)
    return f"Hecho en la pantalla: {ACCIONES[accion]}."

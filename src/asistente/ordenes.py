"""Órdenes de pantalla reconocidas con REGLAS, sin inteligencia artificial.

"Cierra el chat", "quita el relieve", "abre el tablero"... son frases cortas y
predecibles. Medido: el modelo fallaba algunas cuando iban seguidas de otra
parecida ("Quita el relieve" -> "Activa el relieve": se inventó una herramienta
"desactivar_relieve", ¡la contraria!). Con reglas:
    - 100 % fiable y al instante (sin esperar al modelo).
    - Si la frase es rara, la herramienta controlar_interfaz sigue de respaldo.

La frase ENTERA tiene que ser la orden (fullmatch): "muéstrame el mapa de
España" no encaja aquí y la sigue atendiendo la herramienta del mapa.
"""

import re

from asistente.comandos import quitar_tildes

# Verbos que significan "mostrar/activar" y "ocultar/desactivar"
_ABRIR = (
    r"(?:abre|abrir|abreme|muestra|muestrame|mostrar|ensena|ensename|despliega|desplegar"
    r"|pon|ponme|poner|activa|activar|enciende|vuelve a poner|saca|sacame|ver)"
)
_CERRAR = (
    r"(?:cierra|cerrar|oculta|ocultar|quita|quitar|pliega|plegar|esconde|desactiva"
    r"|desactivar|apaga|apagar)"
)
_ARTICULO = r"(?:(?:el|la|los|las|mi|tu) )?"
_CORTESIA = r"(?:,? por favor)?"

# objeto -> (orden al abrir, orden al cerrar)
_OBJETOS = {
    r"chat|chat de texto|conversacion|registro": ("abrir_chat", "cerrar_chat"),
    r"mapa|mapa del mundo": ("abrir_mapa", "cerrar_mapa"),
    r"relieve|relieve 3d|relieve del mapa|3d|modo 3d|vista 3d": (
        "activar_relieve",
        "desactivar_relieve",
    ),
    r"calendario": ("abrir_calendario", "cerrar_agenda"),
    r"tablero|tablero de tareas|tareas|agenda": ("abrir_tablero", "cerrar_agenda"),
}


def interpretar_orden_pantalla(texto: str) -> str | None:
    """Devuelve la orden ("cerrar_chat"...) o None si el texto no es una orden de pantalla."""
    t = quitar_tildes(texto).lower().strip(" .,;:!¡?¿")
    for objeto, (al_abrir, al_cerrar) in _OBJETOS.items():
        for verbos, orden in ((_ABRIR, al_abrir), (_CERRAR, al_cerrar)):
            if re.fullmatch(rf"{verbos} {_ARTICULO}(?:{objeto}){_CORTESIA}", t):
                # "abre la agenda" -> el calendario (la vista principal de la agenda)
                if orden == "abrir_tablero" and t.endswith("agenda"):
                    return "abrir_calendario"
                return orden
    return None

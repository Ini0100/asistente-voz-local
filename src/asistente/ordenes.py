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


# "Crea una tarea para preparar la presentación" -> crear_tarea("Preparar la presentación").
# Medido en el ensayo de la demo: con "presentación", el modelo PREGUNTABA "¿para cuándo?"
# en vez de crearla (0/4), igual que preguntaba la ciudad del tiempo. Frase predecible -> regla.
_CREAR_TAREA = re.compile(
    r"(?:crea|crear|creame|anade|anadir|apunta|apuntame|pon|ponme|nueva|agrega)"
    r" (?:una |la |otra )?(?:nueva )?tarea(?: nueva)?(?: para| de| que sea|:)? (?P<titulo>.+)"
)


# "Marca la tarea de la presentación como hecha" -> mover_tarea("la presentación", "hecha").
# Mismo motivo: en el ensayo, con "presentación", el modelo no usaba la herramienta.
_MOVER_TAREA = re.compile(
    r"(?:marca|marcar|pon|poner|pasa|pasar|mueve|mover) (?:la )?(?:tarea )?(?:de la |del |de )?"
    r"(?P<tarea>.+?) (?:como|a|en) (?:la columna )?"
    r"(?P<estado>hecha|hecho|terminada|completada|acabada|en curso|empezada|pendiente|por hacer)"
)
_ESTADO_DE = {
    "hecha": "hecha", "hecho": "hecha", "terminada": "hecha", "completada": "hecha",
    "acabada": "hecha", "en curso": "en_curso", "empezada": "en_curso",
    "pendiente": "pendiente", "por hacer": "pendiente",
}  # fmt: skip


def interpretar_atajo(texto: str) -> tuple[str, dict] | None:
    """Órdenes que ejecutan una herramienta directamente: (herramienta, argumentos) o None."""
    limpio = texto.strip(" .,;:!¡?¿")
    # quitar_tildes no cambia la longitud del texto: las posiciones del texto
    # normalizado valen para el original, así el título conserva sus tildes
    normalizado = quitar_tildes(limpio).lower()
    # Primero la regla MÁS ESPECÍFICA: "Pon la tarea X como pendiente" también encaja
    # con la de crear ("pon la tarea X"), pero solo la de mover exige "como + estado".
    if m := _MOVER_TAREA.fullmatch(normalizado):
        tarea = limpio[m.start("tarea") : m.end("tarea")]
        return "mover_tarea", {"tarea": tarea, "estado": _ESTADO_DE[m["estado"]]}
    if m := _CREAR_TAREA.fullmatch(normalizado):
        titulo = limpio[m.start("titulo") :].strip()
        return "crear_tarea", {"titulo": titulo[:1].upper() + titulo[1:]}
    return None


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

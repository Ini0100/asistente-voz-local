"""Reconocer comandos del usuario, escritos o hablados.

Queremos que "/conversacion", "conversación", "Conversación." (como lo
transcribe Whisper) y "  CONVERSACION!  " signifiquen lo mismo. Para eso
NORMALIZAMOS el texto: lo llevamos a una forma única antes de compararlo.
"""

import unicodedata

COMANDOS = {"salir", "reset", "historial", "voz", "conversacion", "reposo"}

# Caracteres que sobran alrededor de un comando: barra, signos y espacios
_SOBRANTES = "/.,;:!¡?¿ \t\n"


def quitar_tildes(texto: str) -> str:
    """'conversación' -> 'conversacion'.

    NFD separa cada letra de su tilde: "ó" se convierte en "o" + "´".
    Después descartamos las tildes sueltas (categoría Unicode "Mn").
    """
    descompuesto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def interpretar_comando(texto: str) -> str | None:
    """Devuelve el nombre del comando, o None si el texto no es un comando."""
    normalizado = quitar_tildes(texto).lower().strip(_SOBRANTES)
    return normalizado if normalizado in COMANDOS else None

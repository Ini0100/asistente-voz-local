"""Reconocer comandos del usuario, escritos o hablados.

Queremos que "/conversacion", "conversación", "Conversación." (como lo
transcribe Whisper) y "  CONVERSACION!  " signifiquen lo mismo. Para eso
NORMALIZAMOS el texto: lo llevamos a una forma única antes de compararlo.

Algunos comandos llevan un argumento: "/olvidar 3" u "/olvidar todo".
"""

import unicodedata
from dataclasses import dataclass

COMANDOS_SIN_ARGUMENTO = {
    "salir", "reset", "historial", "voz", "conversacion", "reposo", "memoria",
}  # fmt: skip
COMANDOS_CON_ARGUMENTO = {"olvidar"}

# Caracteres que sobran alrededor de un comando: barra, signos y espacios
_SOBRANTES = "/.,;:!¡?¿ \t\n"


@dataclass(frozen=True)
class Comando:
    nombre: str
    argumento: str = ""


def quitar_tildes(texto: str) -> str:
    """'conversación' -> 'conversacion'.

    NFD separa cada letra de su tilde: "ó" se convierte en "o" + "´".
    Después descartamos las tildes sueltas (categoría Unicode "Mn").
    """
    descompuesto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def interpretar_comando(texto: str) -> Comando | None:
    """Devuelve el comando (con su argumento, si lo lleva), o None si no lo es."""
    normalizado = quitar_tildes(texto).lower().strip(_SOBRANTES)
    partes = normalizado.split(maxsplit=1)  # "olvidar 3" -> ["olvidar", "3"]
    if not partes:
        return None
    nombre = partes[0]
    argumento = partes[1].strip(_SOBRANTES) if len(partes) == 2 else ""

    if nombre in COMANDOS_SIN_ARGUMENTO and not argumento:
        return Comando(nombre)
    if nombre in COMANDOS_CON_ARGUMENTO and argumento:
        return Comando(nombre, argumento)
    # "quiero salir a cenar": empieza por un comando, pero no ES un comando
    return None

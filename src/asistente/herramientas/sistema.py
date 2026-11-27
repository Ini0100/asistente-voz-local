"""Herramientas que actúan sobre el ordenador: abrir aplicaciones y volumen.

SEGURIDAD: estas herramientas tocan el sistema, así que el modelo NUNCA decide
qué se ejecuta. Solo elige un NOMBRE de una lista cerrada (la de settings.toml)
y nosotros traducimos ese nombre al programa. Aunque el modelo se equivoque o
alguien intente engañarlo, lo peor que puede pasar es que abra la calculadora.
"""

import os
from collections.abc import Callable

from asistente.herramientas.registro import REGISTRO, Parametro, RegistroHerramientas

PASO_VOLUMEN = 10  # cuánto sube o baja el volumen cada vez (en %)


# ------------------------------------------------------------------ Aplicaciones
def configurar_aplicaciones(
    registro: RegistroHerramientas,
    aplicaciones: dict[str, str],
    abrir: Callable[[str], None] = os.startfile,
) -> None:
    """Registra la herramienta abrir_aplicacion con la lista de settings.toml.

    `abrir` es os.startfile (abre un programa o una web como si hicieras doble
    clic). Se puede sustituir en los tests para no abrir nada de verdad.
    """
    if not aplicaciones:
        return

    def abrir_aplicacion(aplicacion: str) -> str:
        # El registro ya ha comprobado que `aplicacion` está entre las opciones,
        # pero lo verificamos otra vez: en seguridad, mejor dos comprobaciones que una.
        if aplicacion not in aplicaciones:
            return f"Error: '{aplicacion}' no está en la lista de aplicaciones permitidas."
        abrir(aplicaciones[aplicacion])
        return f"He abierto {aplicacion}."

    registro.registrar(
        "abrir_aplicacion",
        "Abre una aplicación o página web del ordenador. Úsala cuando el usuario pida "
        "abrir, lanzar o poner un programa.",
        abrir_aplicacion,
        # opciones -> "enum" en el esquema: el modelo solo puede elegir de esta lista
        aplicacion=Parametro("string", "La aplicación a abrir", opciones=tuple(aplicaciones)),
    )


# ------------------------------------------------------------------ Volumen
def _control_volumen():
    """El control de volumen de Windows (los tests lo sustituyen por uno falso)."""
    from pycaw.pycaw import AudioUtilities

    return AudioUtilities.GetSpeakers().EndpointVolume


@REGISTRO.herramienta(
    "Cambia el volumen del ordenador: subirlo, bajarlo, silenciarlo, quitar el silencio "
    "o ponerlo en un porcentaje concreto.",
    accion=Parametro(
        "string",
        "Qué hacer con el volumen",
        opciones=("subir", "bajar", "silenciar", "activar", "fijar"),
    ),
    porcentaje=Parametro("integer", "Solo para 'fijar': el volumen de 0 a 100", requerido=False),
)
def ajustar_volumen(accion: str, porcentaje: int | None = None) -> str:
    control = _control_volumen()
    actual = round(control.GetMasterVolumeLevelScalar() * 100)

    if accion == "silenciar":
        control.SetMute(1, None)
        return "Sonido silenciado."
    if accion == "activar":
        control.SetMute(0, None)
        return f"Sonido activado, volumen al {actual} %."

    if accion == "subir":
        nuevo = actual + PASO_VOLUMEN
    elif accion == "bajar":
        nuevo = actual - PASO_VOLUMEN
    else:  # fijar
        if porcentaje is None:
            return "Error: para fijar el volumen hace falta un porcentaje."
        nuevo = porcentaje

    nuevo = max(0, min(100, nuevo))  # "clamp": obligar a que esté entre 0 y 100
    control.SetMasterVolumeLevelScalar(nuevo / 100, None)  # Windows usa 0.0 - 1.0
    return f"Volumen al {nuevo} % (antes estaba al {actual} %)."

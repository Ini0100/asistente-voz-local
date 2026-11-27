"""Información "del mundo real" que le damos al modelo en cada mensaje.

El LLM no tiene reloj ni acceso al ordenador: solo sabe lo que hay en el texto
que le enviamos. Si necesita un dato (como la hora), se lo tenemos que dar,
o se lo inventará (alucinación).
"""

from datetime import datetime

# Escribimos los nombres a mano en lugar de usar strftime("%A"), porque este
# depende del idioma configurado en Windows y podría salir "Wednesday".
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]  # fmt: skip


def describir_momento(momento: datetime) -> str:
    """Convierte una fecha en texto legible: 'miércoles 25 de noviembre de 2026, 17:42'."""
    dia_semana = DIAS[momento.weekday()]  # weekday(): lunes=0 ... domingo=6
    mes = MESES[momento.month - 1]  # month va de 1 a 12, las listas empiezan en 0
    return f"{dia_semana} {momento.day} de {mes} de {momento.year}, {momento:%H:%M}"


def saludo(momento: datetime) -> str:
    """Saludo adecuado a la hora del día (horario español)."""
    if 6 <= momento.hour < 14:
        return "Buenos días"
    if 14 <= momento.hour < 21:
        return "Buenas tardes"
    return "Buenas noches"  # de 21:00 a 5:59


def contexto_actual(
    momento: datetime,
    ciudad: str | None = None,
    recuerdos: list[str] | None = None,
    acciones: list[str] | None = None,
) -> str:
    """Bloque de texto que se añade al prompt de sistema en cada petición.

    `acciones`: None si no hay herramientas; [] si las hay pero no se ha usado
    ninguna en este turno; o los nombres de las usadas.
    """
    lineas = [
        "Información actual (fiable, úsala si la necesitas):",
        f"- Fecha y hora local: {describir_momento(momento)}",
    ]
    if ciudad:
        lineas.append(f"- El usuario está en {ciudad} (úsala si no menciona otro lugar)")
    if acciones is not None:
        # Un HECHO concreto sobre este turno funciona mejor que una regla general
        # (medido: una regla "no finjas acciones" empeoraba de 7/12 a 12/12
        # respuestas que fingían; este hecho lo bajó a 4/12).
        if acciones:
            lineas.append(f"- Acciones ejecutadas en este turno: {', '.join(acciones)}.")
        else:
            lineas.append(
                "- Acciones ejecutadas en este turno: NINGUNA. No has guardado, borrado, "
                "abierto ni programado nada; si te lo piden, dile que no lo has podido hacer."
            )
    if recuerdos:
        # Esto es RAG: los recuerdos que la búsqueda considera relacionados con la
        # pregunta. "Solo si vienen al caso": la búsqueda no es perfecta.
        lineas.append("\nCosas que recuerdas del usuario (menciónalas solo si vienen al caso):")
        lineas.extend(f"- {recuerdo}" for recuerdo in recuerdos)
    return "\n".join(lineas)

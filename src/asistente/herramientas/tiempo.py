"""Herramienta: previsión del tiempo con Open-Meteo (gratis, sin registro ni clave).

Usa dos APIs HTTP que devuelven JSON:
    1. Geocodificación: "Madrid" -> latitud y longitud.
    2. Previsión: latitud y longitud -> temperatura, cielo, lluvia...

Una API HTTP es una URL a la que le pides datos (con parámetros, como
?name=Madrid) y te responde con texto estructurado (JSON), que Python
convierte en diccionarios y listas.
"""

import requests

from asistente.herramientas.registro import REGISTRO, Parametro

URL_GEOCODIFICACION = "https://geocoding-api.open-meteo.com/v1/search"
URL_PREVISION = "https://api.open-meteo.com/v1/forecast"
TIEMPO_ESPERA = 5  # segundos: sin esto, una red caída colgaría el asistente

# Códigos meteorológicos de la OMM (estándar internacional) que usa Open-Meteo
CODIGOS_CIELO = {
    0: "despejado", 1: "casi despejado", 2: "parcialmente nublado", 3: "nublado",
    45: "niebla", 48: "niebla con escarcha",
    51: "llovizna débil", 53: "llovizna", 55: "llovizna intensa",
    61: "lluvia débil", 63: "lluvia", 65: "lluvia fuerte",
    66: "lluvia helada", 67: "lluvia helada fuerte",
    71: "nevada débil", 73: "nevada", 75: "nevada fuerte", 77: "granizo fino",
    80: "chubascos débiles", 81: "chubascos", 82: "chubascos violentos",
    85: "chubascos de nieve", 86: "chubascos de nieve fuertes",
    95: "tormenta", 96: "tormenta con granizo", 99: "tormenta con granizo fuerte",
}  # fmt: skip
NOMBRES_DIA = ["Hoy", "Mañana", "Pasado mañana"]


def _pedir_json(url: str, parametros: dict) -> dict:
    """Hace la petición HTTP y devuelve el JSON. Los tests sustituyen esta función."""
    respuesta = requests.get(url, params=parametros, timeout=TIEMPO_ESPERA)
    respuesta.raise_for_status()  # si el servidor responde con error (404, 500...), excepción
    return respuesta.json()


def describir_prevision(lugar: str, datos: dict) -> str:
    """Convierte el JSON de Open-Meteo en un texto corto que el modelo entienda.

    Separado de la petición HTTP para poder testearlo sin internet.
    """
    actual = datos["current"]
    cielo_actual = CODIGOS_CIELO.get(actual["weather_code"], "desconocido")
    lineas = [
        f"Tiempo en {lugar}.",
        f"Ahora: {actual['temperature_2m']:.0f} °C, {cielo_actual}, "
        f"viento {actual['wind_speed_10m']:.0f} km/h.",
    ]
    diario = datos["daily"]
    for i, nombre_dia in enumerate(NOMBRES_DIA[: len(diario["time"])]):
        cielo = CODIGOS_CIELO.get(diario["weather_code"][i], "desconocido")
        lineas.append(
            f"{nombre_dia}: {cielo}, entre {diario['temperature_2m_min'][i]:.0f} y "
            f"{diario['temperature_2m_max'][i]:.0f} °C, "
            f"probabilidad de lluvia {diario['precipitation_probability_max'][i]} %."
        )
    return "\n".join(lineas)


# Ciudad del usuario (settings.toml), para cuando no dice ninguna. La fija configurar().
_ciudad_por_defecto: str | None = None


DESCRIPCION = (
    "Consulta el tiempo actual y la previsión para hoy, mañana y pasado mañana. Úsala "
    "para cualquier pregunta sobre el tiempo, temperatura, lluvia o frío, aunque el "
    "usuario no diga ninguna ciudad."
)


def _parametro_ciudad(ciudad_por_defecto: str | None) -> Parametro:
    descripcion = "Ciudad, p. ej. 'Sevilla'."
    if ciudad_por_defecto:
        # Medido: decir QUÉ pasará si no la pone (0/12 -> 4/12 llamadas sin ciudad)
        descripcion += (
            f" Si el usuario no dice ninguna, NO la pongas: se usará "
            f"{ciudad_por_defecto} automáticamente."
        )
    return Parametro("string", descripcion, requerido=False)


def configurar(ciudad: str | None) -> None:
    """Fija la ciudad por defecto y actualiza la descripción que ve el modelo."""
    global _ciudad_por_defecto  # global: modificamos la variable del módulo, no una local
    _ciudad_por_defecto = ciudad
    REGISTRO.registrar(
        "obtener_tiempo", DESCRIPCION, obtener_tiempo, ciudad=_parametro_ciudad(ciudad)
    )


@REGISTRO.herramienta(DESCRIPCION, ciudad=_parametro_ciudad(None))
def obtener_tiempo(ciudad: str | None = None) -> str:
    # Ciudad opcional: si el modelo no la pone, el código usa la del usuario.
    # Limitación conocida (medida con evaluacion/banco_herramientas.py): ante
    # "¿qué tiempo hace?" sin ciudad, gemma4:e2b a menudo PREGUNTA la ciudad en
    # lugar de llamar a la herramienta. Es benigno: el usuario contesta y funciona.
    ciudad = ciudad or _ciudad_por_defecto
    if not ciudad:
        return "Error: no sé de qué ciudad quieres el tiempo."
    resultado = _consultar(ciudad)
    if resultado is None:
        return f"No he encontrado ninguna ciudad llamada '{ciudad}'."
    sitio, datos = resultado
    return describir_prevision(f"{sitio['name']} ({sitio.get('country', '')})", datos)


def _consultar(ciudad: str) -> tuple[dict, dict] | None:
    """Geocodifica la ciudad y pide su previsión. None si no existe la ciudad."""
    geo = _pedir_json(URL_GEOCODIFICACION, {"name": ciudad, "count": 1, "language": "es"})
    if not geo.get("results"):
        return None
    sitio = geo["results"][0]
    datos = _pedir_json(
        URL_PREVISION,
        {
            "latitude": sitio["latitude"],
            "longitude": sitio["longitude"],
            "current": "temperature_2m,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
            "precipitation_probability_max",
            "timezone": "auto",
            "forecast_days": 3,
        },
    )
    return sitio, datos


def prevision_resumida(ciudad: str | None = None) -> dict | None:
    """Los datos de hoy como diccionario (para el panel del HUD, no para el modelo)."""
    ciudad = ciudad or _ciudad_por_defecto
    resultado = _consultar(ciudad) if ciudad else None
    if resultado is None:
        return None
    sitio, datos = resultado
    actual, diario = datos["current"], datos["daily"]
    return {
        "lugar": sitio["name"],
        "temperatura": round(actual["temperature_2m"]),
        "cielo": CODIGOS_CIELO.get(actual["weather_code"], "desconocido"),
        "viento": round(actual["wind_speed_10m"]),
        "minima": round(diario["temperature_2m_min"][0]),
        "maxima": round(diario["temperature_2m_max"][0]),
        "lluvia": diario["precipitation_probability_max"][0],
    }

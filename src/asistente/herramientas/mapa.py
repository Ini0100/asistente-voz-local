"""Herramienta: mostrar un lugar del mundo en el mapa del HUD.

Para convertir un nombre ("Tokio") en coordenadas (35.69, 139.69) usamos dos
servicios gratuitos y sin registro, cada uno para lo que hace mejor:

    1. Nominatim (OpenStreetMap): mejores resultados ("Andalucía" -> España, y
       encuentra monumentos como la Torre Eiffel). Pero su servidor público a
       veces es lento, y su política de uso pide: identificarse con un nombre de
       programa y no hacer más de 1 petición por segundo.
    2. Open-Meteo (plan B): rápido y fiable, pero solo conoce ciudades, regiones
       y países (y a veces prioriza mal: "Andalucía" -> un pueblo de Colombia).

Medido en la Fase 7.5: las "cajas" (bounding box) de Nominatim no sirven para
encuadrar ("Francia" incluye sus territorios de ultramar por medio mundo), así
que el zoom lo decidimos por el TIPO de lugar.
"""

import threading
import time
from collections.abc import Callable

import requests

from asistente.herramientas.registro import REGISTRO, Parametro

URL_NOMINATIM = "https://nominatim.openstreetmap.org/search"
URL_OPEN_METEO = "https://geocoding-api.open-meteo.com/v1/search"
CABECERAS = {"User-Agent": "AsistenteVozLocal/0.1 (proyecto personal de aprendizaje)"}
TIEMPO_ESPERA_NOMINATIM = 4  # corto: si tarda, pasamos al plan B
INTERVALO_MINIMO_NOMINATIM = 1.1  # política de uso: como mucho 1 petición por segundo

# Lo fija el núcleo al arrancar: la función que manda el lugar al HUD
al_mostrar: Callable[[dict], None] | None = None

_ultima_peticion = 0.0
_cerrojo = threading.Lock()


def _pedir_json(url: str, parametros: dict, tiempo_espera: float = 5) -> object:
    respuesta = requests.get(url, params=parametros, headers=CABECERAS, timeout=tiempo_espera)
    respuesta.raise_for_status()
    return respuesta.json()


# Zoom según el tipo de lugar ("addresstype" de Nominatim). Medido: el "place_rank"
# a secas ponía Tokio (una "province" para OpenStreetMap) a zoom 5,5, demasiado lejos.
ZOOM_POR_TIPO = {
    "country": 4.0,
    "state": 5.5, "region": 5.5,
    "province": 7.5, "county": 7.5, "state_district": 7.5,
    "city": 10.5, "municipality": 10.5,
    "town": 11.5,
    "village": 13.0, "suburb": 13.0, "hamlet": 13.0,
    "peak": 11.0, "volcano": 11.0, "mountain_range": 7.0,
}  # fmt: skip


def zoom_por_rango(rango: int) -> float:
    """Nominatim clasifica cada lugar con un "place_rank": 4 = país ... 30 = edificio."""
    if rango <= 4:
        return 4.0  # país
    if rango <= 8:
        return 5.5  # región / comunidad autónoma
    if rango <= 12:
        return 7.0  # provincia
    if rango <= 16:
        return 10.0  # ciudad
    if rango <= 20:
        return 12.5  # barrio, pueblo
    return 15.5  # calle, monumento, edificio


def zoom_por_codigo(codigo: str | None) -> float:
    """Open-Meteo usa los códigos de GeoNames: PCLI = país, ADM1 = región, PPL = ciudad..."""
    codigo = codigo or ""
    if codigo.startswith("PCL"):
        return 4.0
    if codigo == "ADM1":
        return 5.5
    if codigo.startswith("ADM"):
        return 7.0
    if codigo in ("MT", "PK", "VLC"):  # montaña, pico, volcán
        return 9.0
    return 10.0  # ciudades y pueblos


def _buscar_nominatim(lugar: str) -> dict | None:
    global _ultima_peticion
    with _cerrojo:  # respetar 1 petición/segundo aunque se llame desde varios hilos
        espera = INTERVALO_MINIMO_NOMINATIM - (time.monotonic() - _ultima_peticion)
        if espera > 0:
            time.sleep(espera)
        _ultima_peticion = time.monotonic()
    resultados = _pedir_json(
        URL_NOMINATIM,
        {"q": lugar, "format": "jsonv2", "limit": 1, "accept-language": "es", "addressdetails": 1},
        TIEMPO_ESPERA_NOMINATIM,
    )
    if not resultados:
        return None
    r = resultados[0]
    nombre = r.get("name") or r["display_name"].split(", ")[0]
    direccion = r.get("address", {})
    # Detalle: ciudad y país (antes usábamos el texto completo y salían cosas como
    # la dirección postal de la Torre Eiffel o nombres en escritura nepalí)
    ciudad = direccion.get("city") or direccion.get("town") or direccion.get("village")
    detalle = [d for d in (ciudad, direccion.get("country")) if d and d != nombre]
    tipo = r.get("addresstype", "")
    zoom = ZOOM_POR_TIPO.get(tipo) or zoom_por_rango(int(r.get("place_rank", 16)))
    return {
        "lugar": nombre,
        "detalle": ", ".join(detalle),
        "lat": float(r["lat"]),
        "lon": float(r["lon"]),
        "zoom": zoom,
    }


def _buscar_open_meteo(lugar: str) -> dict | None:
    datos = _pedir_json(URL_OPEN_METEO, {"name": lugar, "count": 1, "language": "es"})
    if not datos.get("results"):
        return None
    r = datos["results"][0]
    return {
        "lugar": r["name"],
        "detalle": r.get("country", ""),
        "lat": r["latitude"],
        "lon": r["longitude"],
        "zoom": zoom_por_codigo(r.get("feature_code")),
    }


def geolocalizar(lugar: str) -> dict | None:
    """Nombre -> {lugar, detalle, lat, lon, zoom}. Nominatim primero; Open-Meteo de plan B."""
    try:
        encontrado = _buscar_nominatim(lugar)
        if encontrado:
            return encontrado
    except requests.RequestException:  # lento, caído o sin red: probamos el plan B
        pass
    return _buscar_open_meteo(lugar)


def _coordenadas(lat: float, lon: float) -> str:
    return f"{abs(lat):.2f}° {'N' if lat >= 0 else 'S'}, {abs(lon):.2f}° {'E' if lon >= 0 else 'O'}"


@REGISTRO.herramienta(
    "Muestra un lugar del mundo en el mapa de la pantalla: países, ciudades, regiones, "
    "montañas o monumentos. Úsala cuando el usuario pida ver, enseñar, mostrar, localizar "
    "o saber dónde está un lugar.",
    lugar=Parametro("string", "El lugar, p. ej. 'Tokio', 'Francia' o 'Torre Eiffel'"),
)
def mostrar_en_mapa(lugar: str) -> str:
    sitio = geolocalizar(lugar)
    if sitio is None:
        return f"No he encontrado ningún lugar llamado '{lugar}'."
    if al_mostrar is not None:
        al_mostrar(sitio)
    detalle = f" ({sitio['detalle']})" if sitio["detalle"] else ""
    # Sin coordenadas: medido que el modelo las leía en voz alta ("35 punto 68
    # norte...") y suena fatal. Ya se ven en la ficha del mapa; al modelo le
    # basta con saber QUÉ se está mostrando para comentarlo.
    return (
        f"El mapa de la pantalla ya está mostrando {sitio['lugar']}{detalle}. "
        "Comenta brevemente algo interesante del lugar; no leas coordenadas."
    )

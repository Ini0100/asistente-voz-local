"""Tests de la herramienta del tiempo, SIN internet.

Usamos `monkeypatch` (de pytest) para sustituir temporalmente la función que
hace la petición HTTP por una falsa que devuelve datos preparados. Al acabar
el test, pytest restaura la función original automáticamente.
"""

from asistente.herramientas import REGISTRO, tiempo

# Copia reducida de una respuesta real de Open-Meteo
PREVISION = {
    "current": {"temperature_2m": 8.2, "weather_code": 2, "wind_speed_10m": 3.1},
    "daily": {
        "time": ["2026-11-26", "2026-11-27", "2026-11-28"],
        "weather_code": [2, 61, 45],
        "temperature_2m_max": [11.3, 12.3, 10.6],
        "temperature_2m_min": [2.9, 1.9, 4.3],
        "precipitation_probability_max": [0, 80, 10],
    },
}
GEO_MADRID = {
    "results": [{"name": "Madrid", "country": "España", "latitude": 40.4, "longitude": -3.7}]
}


def test_describir_prevision():
    texto = tiempo.describir_prevision("Madrid", PREVISION)

    assert "Ahora: 8 °C, parcialmente nublado" in texto
    assert "Mañana: lluvia débil, entre 2 y 12 °C, probabilidad de lluvia 80 %" in texto
    assert "Pasado mañana: niebla" in texto


def test_obtener_tiempo_completo(monkeypatch):
    peticiones = []

    def pedir_json_falso(url, parametros):
        peticiones.append(url)
        return GEO_MADRID if url == tiempo.URL_GEOCODIFICACION else PREVISION

    monkeypatch.setattr(tiempo, "_pedir_json", pedir_json_falso)

    texto = REGISTRO.ejecutar("obtener_tiempo", {"ciudad": "Madrid"})

    assert texto.startswith("Tiempo en Madrid (España).")
    assert peticiones == [tiempo.URL_GEOCODIFICACION, tiempo.URL_PREVISION]


def test_prevision_resumida_para_el_hud(monkeypatch):
    monkeypatch.setattr(
        tiempo,
        "_pedir_json",
        lambda url, parametros: GEO_MADRID if url == tiempo.URL_GEOCODIFICACION else PREVISION,
    )

    datos = tiempo.prevision_resumida("Madrid")

    assert datos == {
        "lugar": "Madrid",
        "temperatura": 8,
        "cielo": "parcialmente nublado",
        "viento": 3,
        "minima": 3,
        "maxima": 11,
        "lluvia": 0,
    }


def test_ciudad_inexistente(monkeypatch):
    monkeypatch.setattr(tiempo, "_pedir_json", lambda url, parametros: {})

    assert "No he encontrado" in REGISTRO.ejecutar("obtener_tiempo", {"ciudad": "Xyzzy"})


def test_sin_ciudad_usa_la_configurada(monkeypatch):
    ciudades = []

    def falso(url, parametros):
        if url == tiempo.URL_GEOCODIFICACION:
            ciudades.append(parametros["name"])
            return GEO_MADRID
        return PREVISION

    monkeypatch.setattr(tiempo, "_pedir_json", falso)
    monkeypatch.setattr(tiempo, "_ciudad_por_defecto", "Zaragoza")

    REGISTRO.ejecutar("obtener_tiempo", {})

    assert ciudades == ["Zaragoza"]


def test_configurar_pone_la_ciudad_en_la_descripcion(monkeypatch):
    monkeypatch.setattr(tiempo, "_ciudad_por_defecto", None)  # se restaura al acabar
    tiempo.configurar("Zaragoza")
    try:
        esquema = next(e for e in REGISTRO.esquemas() if e["function"]["name"] == "obtener_tiempo")
        descripcion = esquema["function"]["parameters"]["properties"]["ciudad"]["description"]
        assert "se usará Zaragoza automáticamente" in descripcion
    finally:
        tiempo.configurar(None)  # dejamos el registro global como estaba


def test_sin_internet_devuelve_error_y_no_se_cuelga(monkeypatch):
    def sin_conexion(url, parametros):
        raise ConnectionError("sin red")

    monkeypatch.setattr(tiempo, "_pedir_json", sin_conexion)

    resultado = REGISTRO.ejecutar("obtener_tiempo", {"ciudad": "Madrid"})

    assert resultado.startswith("Error al ejecutar obtener_tiempo")

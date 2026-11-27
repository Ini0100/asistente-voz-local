"""Tests de la herramienta del mapa, sin internet (con monkeypatch)."""

import pytest
import requests

from asistente.herramientas import REGISTRO, mapa

# Copias reducidas de respuestas reales
NOMINATIM_TOKIO = [
    {
        "name": "Tokio",
        "display_name": "Tokio, Japón",
        "lat": "35.68",
        "lon": "139.76",
        "addresstype": "province",
        "place_rank": 8,
        "address": {"country": "Japón"},
    }
]
OPEN_METEO_TOKIO = {
    "results": [
        {
            "name": "Tokio",
            "country": "Japón",
            "latitude": 35.69,
            "longitude": 139.69,
            "feature_code": "PPLC",
        }
    ]
}


@pytest.fixture(autouse=True)
def sin_esperas(monkeypatch):
    """autouse: se aplica a TODOS los tests de este archivo sin pedirlo.

    Quitamos la pausa de 1 s entre peticiones a Nominatim (aquí no hay servidor).
    """
    monkeypatch.setattr(mapa, "INTERVALO_MINIMO_NOMINATIM", 0)


@pytest.fixture
def mostrados(monkeypatch):
    lista = []
    monkeypatch.setattr(mapa, "al_mostrar", lista.append)
    return lista


def test_muestra_el_lugar_con_nominatim(monkeypatch, mostrados):
    monkeypatch.setattr(mapa, "_pedir_json", lambda url, parametros, espera=5: NOMINATIM_TOKIO)

    resultado = REGISTRO.ejecutar("mostrar_en_mapa", {"lugar": "Tokio"})

    assert resultado.startswith("El mapa de la pantalla ya está mostrando Tokio (Japón).")
    assert "35.68" not in resultado  # las coordenadas no se leen en voz alta
    assert mostrados == [
        {"lugar": "Tokio", "detalle": "Japón", "lat": 35.68, "lon": 139.76, "zoom": 7.5}
    ]


def test_si_nominatim_falla_usa_open_meteo(monkeypatch, mostrados):
    def falso(url, parametros, espera=5):
        if url == mapa.URL_NOMINATIM:
            raise requests.Timeout("servidor lento")  # lo que pasó en las pruebas reales
        return OPEN_METEO_TOKIO

    monkeypatch.setattr(mapa, "_pedir_json", falso)

    REGISTRO.ejecutar("mostrar_en_mapa", {"lugar": "Tokio"})

    assert mostrados[0]["lat"] == 35.69  # el dato de Open-Meteo
    assert mostrados[0]["zoom"] == 10.0  # PPLC = ciudad


def test_lugar_inexistente(monkeypatch, mostrados):
    monkeypatch.setattr(
        mapa, "_pedir_json", lambda url, parametros, espera=5: [] if "nominatim" in url else {}
    )

    assert REGISTRO.ejecutar("mostrar_en_mapa", {"lugar": "Xyzzy"}).startswith("No he encontrado")
    assert mostrados == []


@pytest.mark.parametrize(
    ("lat", "lon", "esperado"),
    [(35.68, 139.76, "35.68° N, 139.76° E"), (-33.87, -70.65, "33.87° S, 70.65° O")],
)
def test_coordenadas_con_hemisferios(lat, lon, esperado):
    assert mapa._coordenadas(lat, lon) == esperado


@pytest.mark.parametrize(
    ("codigo", "zoom"), [("PCLI", 4.0), ("ADM1", 5.5), ("ADM2", 7.0), ("MT", 9.0), ("PPL", 10.0)]
)
def test_zoom_por_codigo(codigo, zoom):
    assert mapa.zoom_por_codigo(codigo) == zoom


def test_respeta_un_segundo_entre_peticiones(monkeypatch):
    """La política de uso de Nominatim: como mucho 1 petición por segundo."""
    monkeypatch.setattr(mapa, "INTERVALO_MINIMO_NOMINATIM", 0.3)
    monkeypatch.setattr(mapa, "_pedir_json", lambda url, parametros, espera=5: NOMINATIM_TOKIO)
    instantes = []
    monkeypatch.setattr(mapa.time, "sleep", lambda s: instantes.append(round(s, 1)))

    mapa._buscar_nominatim("Tokio")
    mapa._buscar_nominatim("Tokio")  # inmediatamente después: debe esperar

    assert instantes and instantes[-1] > 0

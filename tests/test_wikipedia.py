"""Tests de la búsqueda en Wikipedia, sin internet (con monkeypatch)."""

from asistente.herramientas import REGISTRO, wikipedia

BUSQUEDA = {"query": {"search": [{"title": "Lockheed SR-71"}, {"title": "Avión"}]}}
RESUMEN = {"extract": "El Lockheed SR-71 es un avión de reconocimiento. Voló a Mach 3."}


def test_busca_y_resume(monkeypatch):
    urls = []

    def falso(url, parametros=None):
        urls.append(url)
        return BUSQUEDA if url == wikipedia.URL_API else RESUMEN

    monkeypatch.setattr(wikipedia, "_pedir_json", falso)

    texto = REGISTRO.ejecutar("buscar_wikipedia", {"consulta": "SR-71"})

    assert "«Lockheed SR-71»: El Lockheed SR-71 es un avión" in texto
    assert "Otros artículos relacionados: Avión." in texto
    assert urls[1].endswith("Lockheed_SR-71")  # los espacios se convierten en _


def test_sin_resultados(monkeypatch):
    monkeypatch.setattr(wikipedia, "_pedir_json", lambda url, parametros=None: {})

    assert "No he encontrado" in REGISTRO.ejecutar("buscar_wikipedia", {"consulta": "xyzzy"})


def test_recortar_no_parte_frases():
    texto = "Primera frase. Segunda frase. Tercera frase muy larga que no cabe."

    assert wikipedia.recortar(texto, maximo=32) == "Primera frase. Segunda frase."


def test_recortar_texto_corto_no_cambia():
    assert wikipedia.recortar("Corto.", maximo=100) == "Corto."

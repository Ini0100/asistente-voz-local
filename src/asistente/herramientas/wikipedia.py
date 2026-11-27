"""Herramienta: buscar en Wikipedia (gratis, sin clave).

Dos llamadas a la API de Wikipedia en español:
    1. Búsqueda: texto -> títulos de artículos que coinciden.
    2. Resumen: título -> el primer párrafo del artículo.

Wikipedia pide que los programas se identifiquen con un "User-Agent" (un
nombre de cliente) en cada petición. Usamos uno genérico, sin datos personales.
"""

import requests

from asistente.herramientas.registro import REGISTRO, Parametro

URL_API = "https://es.wikipedia.org/w/api.php"
URL_RESUMEN = "https://es.wikipedia.org/api/rest_v1/page/summary/"
CABECERAS = {"User-Agent": "AsistenteVozLocal/0.1 (proyecto personal de aprendizaje)"}
TIEMPO_ESPERA = 5
MAX_CARACTERES = 900  # resúmenes cortos: el modelo pequeño se pierde con textos largos


def _pedir_json(url: str, parametros: dict | None = None) -> dict:
    respuesta = requests.get(url, params=parametros, headers=CABECERAS, timeout=TIEMPO_ESPERA)
    respuesta.raise_for_status()
    return respuesta.json()


def recortar(texto: str, maximo: int = MAX_CARACTERES) -> str:
    """Recorta un texto largo sin partir la última frase por la mitad."""
    if len(texto) <= maximo:
        return texto
    corte = texto[:maximo]
    ultimo_punto = corte.rfind(". ")  # rfind: busca desde el final
    return corte[: ultimo_punto + 1] if ultimo_punto > 0 else corte + "..."


@REGISTRO.herramienta(
    "Busca en Wikipedia información enciclopédica: personas, lugares, historia, ciencia, "
    "récords, películas... Úsala para preguntas de datos concretos que no sepas con "
    "seguridad. La consulta debe ser un término concreto, no una pregunta.",
    consulta=Parametro("string", "Término a buscar, p. ej. 'Lockheed SR-71' o 'Torre Eiffel'"),
)
def buscar_wikipedia(consulta: str) -> str:
    busqueda = _pedir_json(
        URL_API,
        {"action": "query", "list": "search", "srsearch": consulta, "srlimit": 3, "format": "json"},
    )
    resultados = busqueda.get("query", {}).get("search", [])
    if not resultados:
        return f"No he encontrado nada en Wikipedia sobre '{consulta}'."

    titulo = resultados[0]["title"]
    resumen = _pedir_json(URL_RESUMEN + titulo.replace(" ", "_")).get("extract", "")
    texto = f"Wikipedia, artículo «{titulo}»: {recortar(resumen)}"

    otros = [r["title"] for r in resultados[1:]]
    if otros:
        texto += f"\nOtros artículos relacionados: {', '.join(otros)}."
    return texto

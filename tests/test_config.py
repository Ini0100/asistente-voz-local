"""Tests de la carga de configuración.

pytest busca automáticamente archivos test_*.py y funciones test_*.
"""

from pathlib import Path

from asistente.config import (
    Config,
    HerramientasConfig,
    LLMConfig,
    MemoriaConfig,
    STTConfig,
    TTSConfig,
    VADConfig,
    WakeWordConfig,
    cargar_config,
    cargar_personalidad,
)

TOML_PRUEBA = """
[asistente]
nombre = "Prueba"
idioma = "en"

[wake_word]
activada = false
palabra = "hola prueba"
modelo = "modelo_falso_v1"
umbral = 0.7

[llm]
modelo = "modelo-falso"
temperatura = 0.5
max_mensajes_historial = 4
pensar = false
mantener_cargado = "5m"

[herramientas]
activadas = true
ciudad = "Sevilla"

[memoria]
activada = false
ruta = "data/prueba.db"
modelo_embeddings = "falso"
max_recuerdos = 5
umbral = 0.4

[stt]
modelo = "tiny"
dispositivo = "cpu"
tipo_computo = "int8"
microfono = 3

[vad]
umbral = 0.6
silencio_fin_ms = 500
espera_max_s = 3.0
duracion_max_s = 10.0

[tts]
activada = false
voz = "voz-falsa"
velocidad = 1.1
volumen = 0.5
"""


def test_carga_config_real():
    """El settings.toml del proyecto se carga sin errores."""
    config = cargar_config()
    assert isinstance(config, Config)
    assert config.nombre  # no está vacío
    assert config.llm.modelo


def test_carga_config_personalizada(tmp_path: Path):
    """tmp_path es una carpeta temporal que pytest crea (y borra) para el test."""
    archivo = tmp_path / "settings.toml"
    archivo.write_text(TOML_PRUEBA, encoding="utf-8")

    config = cargar_config(archivo)

    assert config == Config(
        nombre="Prueba",
        idioma="en",
        wake_word=WakeWordConfig(
            activada=False, palabra="hola prueba", modelo="modelo_falso_v1", umbral=0.7
        ),
        llm=LLMConfig(
            modelo="modelo-falso",
            temperatura=0.5,
            max_mensajes_historial=4,
            pensar=False,
            mantener_cargado="5m",
        ),
        herramientas=HerramientasConfig(activadas=True, ciudad="Sevilla"),
        memoria=MemoriaConfig(
            activada=False,
            ruta="data/prueba.db",
            modelo_embeddings="falso",
            max_recuerdos=5,
            umbral=0.4,
        ),
        stt=STTConfig(modelo="tiny", dispositivo="cpu", tipo_computo="int8", microfono=3),
        vad=VADConfig(umbral=0.6, silencio_fin_ms=500, espera_max_s=3.0, duracion_max_s=10.0),
        tts=TTSConfig(activada=False, voz="voz-falsa", velocidad=1.1, volumen=0.5),
    )


def test_personalidad_sustituye_nombre(tmp_path: Path):
    archivo = tmp_path / "personalidad.txt"
    archivo.write_text("Eres {nombre}, un asistente.\n", encoding="utf-8")

    assert cargar_personalidad("Atlas", archivo) == "Eres Atlas, un asistente."

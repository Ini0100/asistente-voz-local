"""Palabra de activación ("Hey Jarvis") con openWakeWord.

Funciona igual que el VAD (vad.py), pero en lugar de "¿hay voz?" responde a
"¿ha dicho la palabra?". Por dentro, openWakeWord encadena tres modelos:
    1. melspectrogram: convierte el audio en un "mapa" de frecuencias (lo que
       ve el oído humano, más o menos).
    2. embedding: resume ese mapa en una lista de números que describen el sonido.
    3. hey_jarvis: un clasificador pequeño entrenado SOLO para reconocer esa frase.
Los dos primeros son genéricos; para otra palabra solo cambia el tercero.
"""

import logging
from collections.abc import Iterable

import numpy as np

from asistente.config import CARPETA_MODELOS, WakeWordConfig

log = logging.getLogger(__name__)

MUESTRAS_BLOQUE_PALABRA = 1280  # openWakeWord analiza bloques de 80 ms a 16 kHz
CARPETA_PALABRAS = CARPETA_MODELOS / "openwakeword"


class DetectorPalabra:
    """Puntúa cada bloque de audio: 0 = no es la palabra, 1 = seguro que sí."""

    def __init__(self, config: WakeWordConfig, modelo=None):
        self.config = config
        self.modelo = modelo if modelo is not None else _cargar_openwakeword(config.modelo)

    def reiniciar(self) -> None:
        """Borra la memoria del modelo.

        openWakeWord recuerda los últimos segundos de audio. Si no lo
        reiniciamos tras una activación, la próxima vez que escuchemos
        volvería a "oír" el Hey Jarvis anterior y se activaría solo.
        """
        self.modelo.reset()

    def puntuacion(self, bloque: np.ndarray) -> float:
        """Puntuación (0-1) de que se haya dicho la palabra hasta este bloque."""
        resultado = self.modelo.predict(bloque)  # {"hey_jarvis_v0.1": 0.93}
        return max(resultado.values())


def esperar_activacion(bloques: Iterable[np.ndarray], detector, umbral: float) -> bool:
    """Consume bloques de audio hasta que se dice la palabra de activación.

    Devuelve True al detectarla, o False si los bloques se acaban antes.
    Con el micrófono los bloques no se acaban nunca: espera indefinidamente.
    """
    detector.reiniciar()
    for bloque in bloques:
        if detector.puntuacion(bloque) >= umbral:
            detector.reiniciar()  # importante: ver el docstring de reiniciar()
            return True
    return False


def _cargar_openwakeword(nombre_modelo: str):
    """Carga openWakeWord desde models/openwakeword; descarga los modelos si faltan."""
    from openwakeword.model import Model
    from openwakeword.utils import download_models

    ruta_modelo = CARPETA_PALABRAS / f"{nombre_modelo}.onnx"
    if not ruta_modelo.exists():
        log.info("Descargando el modelo de activación %s (solo la primera vez)...", nombre_modelo)
        # El nombre corto ("hey_jarvis") es lo que entiende download_models
        nombre_corto = nombre_modelo.split("_v")[0]
        download_models([nombre_corto], target_directory=str(CARPETA_PALABRAS))

    return Model(
        wakeword_models=[str(ruta_modelo)],
        inference_framework="onnx",  # ONNX, como Whisper, Piper y Silero
        melspec_model_path=str(CARPETA_PALABRAS / "melspectrogram.onnx"),
        embedding_model_path=str(CARPETA_PALABRAS / "embedding_model.onnx"),
    )

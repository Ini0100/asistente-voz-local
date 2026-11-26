"""Tests del Transcriptor con un modelo Whisper FALSO.

La Grabadora no se testea aquí: depende de un micrófono físico. Es normal que
el código que toca hardware se pruebe a mano, y por eso lo mantenemos mínimo
y separado de la lógica.
"""

from types import SimpleNamespace

import numpy as np

from asistente.config import STTConfig
from asistente.oido import FRECUENCIA, Transcriptor

CONFIG = STTConfig(modelo="falso", dispositivo="cpu", tipo_computo="int8", microfono=-1)


class WhisperFalso:
    """Imita a WhisperModel.transcribe(): devuelve (segmentos, info)."""

    def __init__(self, textos=(" Hola,", " ¿qué hora es? ")):
        self.textos = textos
        self.llamadas = []

    def transcribe(self, audio, **kwargs):
        self.llamadas.append(kwargs)
        # SimpleNamespace crea un objeto rápido con atributos: s.text
        segmentos = (SimpleNamespace(text=t) for t in self.textos)
        return segmentos, None


def segundos_de_silencio(segundos: float) -> np.ndarray:
    return np.zeros(int(FRECUENCIA * segundos), dtype=np.float32)


def test_une_los_segmentos_y_limpia_espacios():
    transcriptor = Transcriptor(CONFIG, idioma="es", modelo=WhisperFalso())

    texto = transcriptor.transcribir(segundos_de_silencio(2))

    assert texto == "Hola, ¿qué hora es?"


def test_pasa_el_idioma_configurado():
    modelo = WhisperFalso()
    transcriptor = Transcriptor(CONFIG, idioma="es", modelo=modelo)

    transcriptor.transcribir(segundos_de_silencio(2))

    assert modelo.llamadas[0]["language"] == "es"


def test_audio_demasiado_corto_no_llama_al_modelo():
    modelo = WhisperFalso()
    transcriptor = Transcriptor(CONFIG, idioma="es", modelo=modelo)

    texto = transcriptor.transcribir(segundos_de_silencio(0.1))

    assert texto == ""
    assert modelo.llamadas == []  # ni siquiera se ha intentado transcribir


def test_sin_segmentos_devuelve_vacio():
    transcriptor = Transcriptor(CONFIG, idioma="es", modelo=WhisperFalso(textos=()))

    assert transcriptor.transcribir(segundos_de_silencio(2)) == ""

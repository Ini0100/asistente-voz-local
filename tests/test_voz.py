"""Tests de la voz: limpieza de texto y síntesis con un motor Piper FALSO.

La reproducción por los altavoces (sd.play) no se testea: es hardware.
"""

from types import SimpleNamespace

import numpy as np
import pytest

from asistente.config import TTSConfig
from asistente.voz import Voz, limpiar_para_voz

CONFIG = TTSConfig(activada=True, voz="falsa", velocidad=1.2, volumen=0.8)


class PiperFalso:
    """Imita a PiperVoice.synthesize(): un trozo de audio por frase."""

    def __init__(self, frases=2):
        self.frases = frases
        self.llamadas = []

    def synthesize(self, texto, syn_config=None):
        self.llamadas.append({"texto": texto, "ajustes": syn_config})
        for _ in range(self.frases):
            yield SimpleNamespace(
                audio_int16_array=np.ones(100, dtype=np.int16), sample_rate=22_050
            )


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("Hola, señor.", "Hola, señor."),  # el texto normal no se toca
        ("**Hola**, señor.", "Hola, señor."),  # negrita de markdown
        ("# Título\n\n- uno", "Título - uno"),  # almohadilla y saltos de línea
        ("Hecho 😀👍", "Hecho"),  # emojis
        ("¿Qué tal? ¡Bien!", "¿Qué tal? ¡Bien!"),  # los signos españoles se mantienen
        ("   ", ""),
    ],
)
def test_limpiar_para_voz(entrada, esperado):
    assert limpiar_para_voz(entrada) == esperado


def test_sintetizar_une_las_frases():
    voz = Voz(CONFIG, motor=PiperFalso(frases=3))

    audio, frecuencia = voz.sintetizar("Una. Dos. Tres.")

    assert audio.size == 300  # 3 frases x 100 muestras
    assert frecuencia == 22_050


def test_sintetizar_aplica_velocidad_y_volumen():
    motor = PiperFalso()
    voz = Voz(CONFIG, motor=motor)

    voz.sintetizar("Hola.")

    ajustes = motor.llamadas[0]["ajustes"]
    assert ajustes.length_scale == 1.2
    assert ajustes.volume == 0.8


def test_sintetizar_sin_audio_devuelve_vacio():
    voz = Voz(CONFIG, motor=PiperFalso(frases=0))

    audio, _ = voz.sintetizar("")

    assert audio.size == 0

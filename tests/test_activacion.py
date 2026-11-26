"""Tests de la palabra de activación."""

import numpy as np
import pytest

from asistente.activacion import (
    CARPETA_PALABRAS,
    MUESTRAS_BLOQUE_PALABRA,
    DetectorPalabra,
    esperar_activacion,
)
from asistente.config import WakeWordConfig

CONFIG = WakeWordConfig(activada=True, palabra="Hey Jarvis", modelo="hey_jarvis_v0.1", umbral=0.5)


class DetectorFalso:
    def __init__(self, puntuaciones):
        self.puntuaciones = iter(puntuaciones)
        self.leidos = 0
        self.reinicios = 0

    def reiniciar(self):
        self.reinicios += 1

    def puntuacion(self, bloque):
        self.leidos += 1
        return next(self.puntuaciones)


def bloques(n: int):
    return [np.zeros(MUESTRAS_BLOQUE_PALABRA, dtype=np.int16)] * n


def test_se_activa_al_superar_el_umbral_y_deja_de_leer():
    detector = DetectorFalso([0.0, 0.1, 0.3, 0.8, 0.9, 0.9])

    activado = esperar_activacion(bloques(6), detector, umbral=0.5)

    assert activado
    assert detector.leidos == 4  # paró en el primer bloque que superó 0.5


def test_reinicia_antes_y_despues_de_activarse():
    """Si no reiniciara después, la siguiente escucha se activaría sola."""
    detector = DetectorFalso([0.9])

    esperar_activacion(bloques(1), detector, umbral=0.5)

    assert detector.reinicios == 2


def test_sin_palabra_no_se_activa():
    detector = DetectorFalso([0.1, 0.2, 0.49])

    assert not esperar_activacion(bloques(3), detector, umbral=0.5)


# skipif: este test usa el modelo REAL, que está en models/ (ignorado por Git).
# En un ordenador recién clonado no existe, así que se salta en vez de fallar.
@pytest.mark.skipif(
    not (CARPETA_PALABRAS / "hey_jarvis_v0.1.onnx").exists(),
    reason="modelo de openWakeWord no descargado",
)
def test_modelo_real_no_se_activa_con_silencio():
    detector = DetectorPalabra(CONFIG)
    detector.reiniciar()

    puntuaciones = [detector.puntuacion(b) for b in bloques(40)]  # 3,2 s de silencio

    assert max(puntuaciones) < 0.5

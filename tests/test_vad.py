"""Tests del VAD.

La máquina de estados (FinDeFrase) se prueba con listas de probabilidades
inventadas: no hace falta audio. Para detectar_frase usamos un detector
falso. Y un test usa el modelo Silero REAL (viene con faster-whisper).
"""

import numpy as np

from asistente.config import VADConfig
from asistente.vad import (
    MUESTRAS_BLOQUE,
    DetectorVoz,
    Estado,
    FinDeFrase,
    detectar_frase,
)

# Valores pequeños para que los tests sean cortos y fáciles de razonar:
#   silencio_fin_ms=96  -> 3 bloques de silencio (3 x 32 ms) cierran la frase
#   espera_max_s=0.32   -> 10 bloques sin voz y se rinde
#   duracion_max_s=0.64 -> 20 bloques como máximo
CONFIG = VADConfig(umbral=0.5, silencio_fin_ms=96, espera_max_s=0.32, duracion_max_s=0.64)

VOZ, SILENCIO = 0.9, 0.1


def procesar_todo(probabilidades: list[float]) -> list[Estado]:
    fin = FinDeFrase(CONFIG)
    return [fin.procesar(p) for p in probabilidades]


def test_habla_y_se_calla_termina():
    estados = procesar_todo([SILENCIO, VOZ, VOZ, VOZ, VOZ, SILENCIO, SILENCIO, SILENCIO])

    assert estados[3] is Estado.HABLANDO  # 3 bloques de voz seguidos: empieza
    assert estados[-1] is Estado.TERMINADO


def test_pausa_corta_no_termina_la_frase():
    """Como la coma de "Hola, ¿qué hora es?": 2 bloques de silencio no bastan."""
    estados = procesar_todo([VOZ] * 4 + [SILENCIO] * 2 + [VOZ] * 2)

    assert estados[-1] is Estado.HABLANDO


def test_un_ruido_suelto_no_cuenta_como_voz():
    estados = procesar_todo([VOZ, SILENCIO, VOZ, SILENCIO, VOZ, SILENCIO])

    assert Estado.HABLANDO not in estados


def test_nadie_habla_se_rinde():
    estados = procesar_todo([SILENCIO] * 10)

    assert estados[-1] is Estado.SIN_VOZ


def test_hablar_sin_parar_tiene_limite():
    estados = procesar_todo([VOZ] * 20)

    assert estados[-1] is Estado.TERMINADO


class DetectorFalso:
    """Devuelve las probabilidades de una lista, una por bloque."""

    def __init__(self, probabilidades):
        self.probabilidades = iter(probabilidades)
        self.reinicios = 0

    def reiniciar(self):
        self.reinicios += 1

    def probabilidad(self, bloque):
        return next(self.probabilidades)


def bloques(n: int):
    return [np.full(MUESTRAS_BLOQUE, i, dtype=np.float32) for i in range(n)]


def test_detectar_frase_devuelve_el_audio_y_para_al_terminar():
    probs = [VOZ] * 4 + [SILENCIO] * 3 + [VOZ] * 5  # los últimos 5 no deben leerse
    detector = DetectorFalso(probs)

    audio = detectar_frase(bloques(12), detector, CONFIG)

    assert audio.size == 7 * MUESTRAS_BLOQUE  # paró justo al terminar la frase
    assert detector.reinicios == 1


def test_detectar_frase_sin_voz_devuelve_vacio():
    audio = detectar_frase(bloques(10), DetectorFalso([SILENCIO] * 10), CONFIG)

    assert audio.size == 0


def test_silero_real_no_detecta_voz_en_el_silencio():
    detector = DetectorVoz()
    silencio = np.zeros(MUESTRAS_BLOQUE, dtype=np.float32)

    probabilidades = [detector.probabilidad(silencio) for _ in range(10)]

    assert max(probabilidades) < 0.5

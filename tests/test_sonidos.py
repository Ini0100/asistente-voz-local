"""Tests de los sonidos generados (sin reproducirlos)."""

import numpy as np

from asistente.sonidos import FRECUENCIA_MUESTREO, sonido_activacion, tono


def test_tono_dura_lo_pedido():
    assert tono(440, 0.5).size == FRECUENCIA_MUESTREO // 2


def test_tono_respeta_el_volumen():
    assert np.abs(tono(440, 0.2, volumen=0.3)).max() <= 0.3


def test_tono_empieza_y_acaba_en_silencio():
    """El fundido evita el "clic": el primer y el último valor deben ser 0."""
    sonido = tono(440, 0.2)

    assert sonido[0] == 0
    assert abs(sonido[-1]) < 1e-6


def test_tono_tiene_la_frecuencia_pedida():
    """La transformada de Fourier (FFT) dice qué frecuencias contiene un sonido."""
    sonido = tono(440, 1.0)

    espectro = np.abs(np.fft.rfft(sonido))
    frecuencias = np.fft.rfftfreq(sonido.size, 1 / FRECUENCIA_MUESTREO)

    assert frecuencias[espectro.argmax()] == 440


def test_sonido_activacion_no_esta_vacio():
    assert sonido_activacion().size > 0

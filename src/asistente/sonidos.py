"""Sonidos cortos de aviso, generados con matemáticas (sin archivos de audio).

Un tono puro es una onda seno: sin(2π · frecuencia · tiempo).
    - La frecuencia (Hz) decide si suena grave o agudo: 440 Hz es el "la" musical.
    - Si el sonido empieza o acaba de golpe, se oye un "clic" molesto. Por eso
      aplicamos un "fundido" (fade): el volumen sube y baja suavemente.
"""

import numpy as np
import sounddevice as sd

FRECUENCIA_MUESTREO = 22_050


def tono(frecuencia: float, duracion: float, volumen: float = 0.3) -> np.ndarray:
    """Genera un tono puro con fundido de entrada y salida."""
    n = int(FRECUENCIA_MUESTREO * duracion)
    t = np.arange(n) / FRECUENCIA_MUESTREO  # el instante (en segundos) de cada muestra
    onda = np.sin(2 * np.pi * frecuencia * t)

    fundido = min(n // 4, int(FRECUENCIA_MUESTREO * 0.01))  # 10 ms (o menos si es corto)
    envolvente = np.ones(n)
    envolvente[:fundido] = np.linspace(0, 1, fundido)  # sube de 0 a 1
    envolvente[n - fundido :] = np.linspace(1, 0, fundido)  # baja de 1 a 0
    return (onda * envolvente * volumen).astype(np.float32)


def sonido_activacion() -> np.ndarray:
    """Dos notas ascendentes (suena a "te escucho").

    660 Hz (mi) y 990 Hz (si): 990 / 660 = 1,5, lo que en música se llama una
    "quinta justa", un intervalo que al oído le suena limpio y agradable.
    """
    return np.concatenate([tono(660, 0.08), tono(990, 0.12)])


def sonido_reposo() -> np.ndarray:
    """Dos notas descendentes (suena a "me retiro")."""
    return np.concatenate([tono(990, 0.08), tono(660, 0.12)])


def reproducir(sonido: np.ndarray) -> None:
    """Reproduce un sonido y espera a que termine."""
    sd.play(sonido, FRECUENCIA_MUESTREO)
    sd.wait()

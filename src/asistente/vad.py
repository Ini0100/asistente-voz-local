"""Detección de actividad de voz (VAD): ¿está hablando el usuario ahora mismo?

Dos piezas separadas a propósito:
    - DetectorVoz: el modelo Silero VAD. Recibe 32 ms de audio y devuelve la
      probabilidad (0 a 1) de que haya voz.
    - FinDeFrase: la LÓGICA de decisión. Recibe esas probabilidades una a una
      y decide cuándo el usuario ha terminado. No sabe nada de audio ni de
      modelos: solo números. Por eso es muy fácil de testear.
"""

from collections.abc import Iterable
from enum import Enum

import numpy as np

from asistente.config import VADConfig

MUESTRAS_BLOQUE = 512  # Silero analiza bloques de 512 muestras = 32 ms a 16 kHz
MS_BLOQUE = 32
_CONTEXTO = 64  # muestras del bloque anterior que el modelo necesita ver


class DetectorVoz:
    """Silero VAD analizando el audio en directo, bloque a bloque.

    Es un modelo con MEMORIA (una red recurrente): los valores h y c guardan
    lo que ha "oído" en los bloques anteriores, y se los devolvemos en cada
    llamada. Por eso hay que reiniciarlo al empezar una grabación nueva.
    """

    def __init__(self, sesion=None):
        self.sesion = sesion if sesion is not None else _cargar_silero()
        self.reiniciar()

    def reiniciar(self) -> None:
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._contexto = np.zeros(_CONTEXTO, dtype=np.float32)

    def probabilidad(self, bloque: np.ndarray) -> float:
        """Probabilidad de que este bloque de 512 muestras contenga voz."""
        entrada = np.concatenate([self._contexto, bloque])[np.newaxis, :]
        salida, self._h, self._c = self.sesion.run(
            None, {"input": entrada, "h": self._h, "c": self._c}
        )
        self._contexto = bloque[-_CONTEXTO:]
        return float(np.squeeze(salida))


class Estado(Enum):
    """Los estados posibles mientras escuchamos.

    Un Enum es un conjunto cerrado de valores con nombre. Mejor que usar
    textos sueltos ("esperando"), porque un error de escritura daría un
    fallo inmediato en lugar de un bug silencioso.
    """

    ESPERANDO = "esperando"  # aún no ha empezado a hablar
    HABLANDO = "hablando"  # está hablando (o en una pausa corta)
    TERMINADO = "terminado"  # ha hablado y se ha callado lo suficiente
    SIN_VOZ = "sin_voz"  # pasó el tiempo máximo y nadie habló


class FinDeFrase:
    """Máquina de estados que decide cuándo ha terminado de hablar el usuario.

    ESPERANDO --(voz)--> HABLANDO --(silencio largo)--> TERMINADO
        |                    |
        +--(nadie habla)--> SIN_VOZ    +--(demasiado largo)--> TERMINADO
    """

    BLOQUES_PARA_EMPEZAR = 3  # ~100 ms de voz seguidos: evita que un clic lo active

    def __init__(self, config: VADConfig):
        self.config = config
        self.estado = Estado.ESPERANDO
        self._bloques = 0  # bloques procesados en total
        self._voz_seguida = 0  # bloques de voz consecutivos
        self._silencio_seguido = 0  # bloques de silencio consecutivos

    def procesar(self, probabilidad: float) -> Estado:
        """Actualiza el estado con un bloque nuevo y lo devuelve."""
        self._bloques += 1
        es_voz = probabilidad >= self.config.umbral
        self._voz_seguida = self._voz_seguida + 1 if es_voz else 0
        self._silencio_seguido = 0 if es_voz else self._silencio_seguido + 1
        transcurrido_ms = self._bloques * MS_BLOQUE

        if self.estado is Estado.ESPERANDO:
            if self._voz_seguida >= self.BLOQUES_PARA_EMPEZAR:
                self.estado = Estado.HABLANDO
            elif transcurrido_ms >= self.config.espera_max_s * 1000:
                self.estado = Estado.SIN_VOZ

        elif self.estado is Estado.HABLANDO:
            if self._silencio_seguido * MS_BLOQUE >= self.config.silencio_fin_ms:
                self.estado = Estado.TERMINADO
            elif transcurrido_ms >= self.config.duracion_max_s * 1000:
                self.estado = Estado.TERMINADO

        return self.estado

    @property
    def terminado(self) -> bool:
        """¿Hay que dejar de escuchar? (@property: se usa sin paréntesis)."""
        return self.estado in (Estado.TERMINADO, Estado.SIN_VOZ)


def detectar_frase(bloques: Iterable[np.ndarray], detector, config: VADConfig) -> np.ndarray:
    """Consume bloques de audio hasta que el usuario termina de hablar.

    Devuelve el audio de la frase, o un array vacío si nadie habló.
    No sabe de dónde vienen los bloques (micrófono, archivo, test...):
    solo necesita algo que se pueda recorrer con un for.
    """
    detector.reiniciar()  # cada frase empieza con la "memoria" del modelo limpia
    fin = FinDeFrase(config)
    guardados: list[np.ndarray] = []

    for bloque in bloques:
        guardados.append(bloque)
        fin.procesar(detector.probabilidad(bloque))
        if fin.terminado:
            break

    if fin.estado in (Estado.ESPERANDO, Estado.SIN_VOZ) or not guardados:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(guardados)


def _cargar_silero():
    """Carga el modelo Silero VAD que viene incluido con faster-whisper."""
    import os

    import onnxruntime
    from faster_whisper.utils import get_assets_path

    opciones = onnxruntime.SessionOptions()
    opciones.inter_op_num_threads = 1  # es diminuto: un solo hilo de CPU basta
    opciones.intra_op_num_threads = 1
    opciones.log_severity_level = 4  # sin mensajes de log
    ruta = os.path.join(get_assets_path(), "silero_vad_v6.onnx")
    return onnxruntime.InferenceSession(
        ruta, providers=["CPUExecutionProvider"], sess_options=opciones
    )

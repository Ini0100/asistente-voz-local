"""Los "oídos" del asistente: grabar el micrófono y convertir la voz en texto.

Cómo se representa el sonido en un ordenador:
    El micrófono mide la presión del aire miles de veces por segundo. Cada
    medida (una "muestra") es un número entre -1.0 y 1.0. Un segundo de audio
    a 16 000 Hz son 16 000 números seguidos: un array de numpy.
    Whisper está entrenado con audio a 16 kHz y en mono (un solo canal),
    así que grabamos directamente en ese formato.

Ejecuta `python -m asistente.oido` para ver la lista de micrófonos.
"""

import queue
from collections.abc import Iterator
from contextlib import contextmanager

import numpy as np
import sounddevice as sd

from asistente.activacion import MUESTRAS_BLOQUE_PALABRA, DetectorPalabra, esperar_activacion
from asistente.config import CARPETA_MODELOS, STTConfig, VADConfig
from asistente.vad import MUESTRAS_BLOQUE, DetectorVoz, detectar_frase

FRECUENCIA = 16_000  # muestras por segundo (Hz). El _ es solo para leerlo mejor
DURACION_MINIMA = 0.3  # segundos. Menos que esto es un clic, no una frase


class Grabadora:
    """Graba audio del micrófono."""

    def __init__(self, microfono: int = -1):
        # -1 en la config significa "el predeterminado"; sounddevice usa None para eso
        self.microfono = None if microfono < 0 else microfono

    def grabar_frase(self, detector: DetectorVoz, config: VADConfig) -> np.ndarray:
        """Graba hasta que el usuario termina de hablar (detectado con VAD)."""
        # Silero quiere bloques de 512 muestras en float32 (-1.0 a 1.0)
        with self._microfono(MUESTRAS_BLOQUE, "float32") as bloques:
            return detectar_frase(bloques, detector, config)

    def esperar_palabra(self, detector: DetectorPalabra, umbral: float) -> bool:
        """Escucha (sin límite de tiempo) hasta oír la palabra de activación."""
        # openWakeWord quiere bloques de 1280 muestras en int16 (-32768 a 32767)
        with self._microfono(MUESTRAS_BLOQUE_PALABRA, "int16") as bloques:
            return esperar_activacion(bloques, detector, umbral)

    @contextmanager
    def _microfono(self, tamano_bloque: int, tipo: str) -> Iterator[Iterator[np.ndarray]]:
        """Abre el micrófono y entrega un generador de bloques de audio.

        Es un "gestor de contexto" hecho por nosotros: se usa con `with`, igual
        que `with open(...)`. Todo lo que va antes del `yield` se ejecuta al
        entrar en el with (abrir el micrófono); lo de después, al salir (cerrarlo).

        sounddevice graba en SEGUNDO PLANO (otro hilo) y llama a nuestra función
        `al_recibir_audio` con cada bloque. Es productor-consumidor otra vez:
            - Productor: el callback (hilo de audio) mete cada bloque en una cola.
            - Consumidor: quien recorre el generador los va sacando.
        Así el callback nunca se retrasa (debe ser rapidísimo o se pierde audio).
        """
        cola: queue.Queue[np.ndarray] = queue.Queue()

        def al_recibir_audio(datos, n_muestras, tiempo, estado):
            # Esto es un "callback": no lo llamamos nosotros, lo llama sounddevice.
            # Copiamos los datos porque sounddevice reutiliza ese espacio de memoria.
            # datos tiene forma (N, 1): [:, 0] lo deja en (N,), un canal plano.
            cola.put(datos[:, 0].copy())

        def bloques_del_microfono() -> Iterator[np.ndarray]:
            """Generador infinito: entrega los bloques según llegan."""
            while True:
                try:
                    # timeout: así Ctrl+C puede interrumpir la espera en Windows
                    yield cola.get(timeout=0.1)
                except queue.Empty:
                    continue

        with sd.InputStream(
            samplerate=FRECUENCIA,
            channels=1,
            dtype=tipo,
            blocksize=tamano_bloque,
            device=self.microfono,
            callback=al_recibir_audio,
        ):
            yield bloques_del_microfono()


class Transcriptor:
    """Convierte audio en texto con faster-whisper."""

    def __init__(self, config: STTConfig, idioma: str, modelo=None):
        self.idioma = idioma
        self.modelo = modelo if modelo is not None else _cargar_whisper(config)

    def transcribir(self, audio: np.ndarray) -> str:
        """Devuelve el texto dicho en el audio ("" si no hay nada útil)."""
        if audio.size < FRECUENCIA * DURACION_MINIMA:
            return ""

        segmentos, _info = self.modelo.transcribe(
            audio,
            language=self.idioma,  # decirle el idioma evita que lo adivine (y se equivoque)
            beam_size=5,  # explora 5 transcripciones posibles y elige la mejor
            # vad_filter: quita los silencios antes de transcribir. Sin esto, Whisper
            # tiende a "inventar" frases en el silencio (alucinaciones).
            vad_filter=True,
        )
        # ¡Ojo! `segmentos` es un GENERADOR (como en cerebro.py): la transcripción
        # real ocurre aquí, al recorrerlo, no en la línea de arriba.
        return " ".join(s.text.strip() for s in segmentos).strip()


def _cargar_whisper(config: STTConfig):
    """Carga el modelo Whisper, priorizando los archivos ya descargados.

    1º intenta cargarlo SIN internet (local_files_only=True).
    2º si no está descargado, lo descarga de Hugging Face (solo la primera vez).
    Así el asistente arranca aunque no haya conexión y no contacta con nadie
    en cada arranque.

    El _ inicial del nombre indica que es una función "interna" del módulo.
    """
    # Importamos aquí dentro porque cargar estas librerías tarda: así los tests
    # (que pasan un modelo falso) no pagan ese coste.
    from faster_whisper import WhisperModel
    from huggingface_hub.errors import LocalEntryNotFoundError

    opciones = {
        "device": config.dispositivo,
        "compute_type": config.tipo_computo,
        "download_root": str(CARPETA_MODELOS / "whisper"),
    }
    try:
        return WhisperModel(config.modelo, local_files_only=True, **opciones)
    except LocalEntryNotFoundError:
        print(f"Descargando el modelo whisper-{config.modelo} (solo la primera vez)...")
        return WhisperModel(config.modelo, **opciones)


def listar_microfonos() -> None:
    """Muestra los dispositivos de entrada disponibles."""
    print("Micrófonos disponibles (usa el número en config/settings.toml):\n")
    for i, dispositivo in enumerate(sd.query_devices()):
        if dispositivo["max_input_channels"] > 0:
            print(f"  {i:>2}  {dispositivo['name']}")
    print(f"\nPredeterminado: {sd.default.device[0]}")


if __name__ == "__main__":
    listar_microfonos()

"""Los "oídos" del asistente: grabar el micrófono y convertir la voz en texto.

Cómo se representa el sonido en un ordenador:
    El micrófono mide la presión del aire miles de veces por segundo. Cada
    medida (una "muestra") es un número entre -1.0 y 1.0. Un segundo de audio
    a 16 000 Hz son 16 000 números seguidos: un array de numpy.
    Whisper está entrenado con audio a 16 kHz y en mono (un solo canal),
    así que grabamos directamente en ese formato.

Ejecuta `python -m asistente.oido` para ver la lista de micrófonos.
"""

import numpy as np
import sounddevice as sd

from asistente.config import CARPETA_MODELOS, STTConfig

FRECUENCIA = 16_000  # muestras por segundo (Hz). El _ es solo para leerlo mejor
DURACION_MINIMA = 0.3  # segundos. Menos que esto es un clic, no una frase


class Grabadora:
    """Graba audio del micrófono."""

    def __init__(self, microfono: int = -1):
        # -1 en la config significa "el predeterminado"; sounddevice usa None para eso
        self.microfono = None if microfono < 0 else microfono

    def grabar_hasta_enter(self) -> np.ndarray:
        """Graba desde ahora hasta que el usuario pulse Enter.

        sounddevice graba en SEGUNDO PLANO (otro hilo) y cada pocos milisegundos
        llama a nuestra función `al_recibir_audio` con un bloque de muestras.
        Mientras, el hilo principal se queda parado en input() esperando el Enter.
        """
        bloques: list[np.ndarray] = []

        def al_recibir_audio(datos, n_muestras, tiempo, estado):
            # Esto es un "callback": no lo llamamos nosotros, lo llama sounddevice.
            # Copiamos los datos porque sounddevice reutiliza ese espacio de memoria.
            bloques.append(datos.copy())

        with sd.InputStream(
            samplerate=FRECUENCIA,
            channels=1,
            dtype="float32",
            device=self.microfono,
            callback=al_recibir_audio,
        ):
            input()  # el micrófono graba mientras esperamos aquí

        if not bloques:
            return np.zeros(0, dtype=np.float32)
        # Unimos todos los bloques y pasamos de forma (N, 1) a (N,): un canal plano
        return np.concatenate(bloques)[:, 0]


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

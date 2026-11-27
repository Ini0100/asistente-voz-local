"""La "voz" del asistente: convierte texto en audio con Piper y lo reproduce.

Cómo funciona Piper (simplificado):
    1. Texto -> fonemas: "hola" -> /ˈola/ (los sonidos que hay que pronunciar).
       Lo hace espeak-ng, que viene incluido con Piper.
    2. Fonemas -> audio: una red neuronal pequeña (el archivo .onnx) genera
       las muestras de sonido, igual que las que grababa el micrófono en oido.py,
       pero ahora en la dirección contraria.
"""

import logging
import re

import numpy as np
import sounddevice as sd

from asistente.config import CARPETA_MODELOS, TTSConfig

log = logging.getLogger(__name__)

CARPETA_VOCES = CARPETA_MODELOS / "piper"

# Expresión regular (regex) que reconoce emojis y símbolos gráficos por su
# rango de códigos Unicode. Una regex es un "patrón" para buscar texto.
_EMOJIS = re.compile("[\U0001f000-\U0001faff☀-➿️]")
# Símbolos de markdown que no deben leerse en voz alta: * _ # ` ~ > |
_MARKDOWN = re.compile(r"[*_#`~>|]")
_ESPACIOS = re.compile(r"\s+")


def limpiar_para_voz(texto: str) -> str:
    """Quita lo que suena mal leído en voz alta (emojis, markdown...).

    Aunque el prompt pide "sin markdown ni emojis", el modelo no siempre
    obedece: mejor asegurarlo también en el código.
    """
    texto = _EMOJIS.sub("", texto)
    texto = _MARKDOWN.sub("", texto)
    return _ESPACIOS.sub(" ", texto).strip()  # varios espacios/saltos -> uno


class Voz:
    """Sintetiza y reproduce voz."""

    def __init__(self, config: TTSConfig, motor=None):
        self.config = config
        self.motor = motor if motor is not None else _cargar_piper(config.voz)

    def sintetizar(self, texto: str) -> tuple[np.ndarray, int]:
        """Convierte texto en audio. Devuelve (muestras, frecuencia de muestreo)."""
        from piper import SynthesisConfig

        ajustes = SynthesisConfig(
            length_scale=self.config.velocidad,  # >1 alarga los sonidos = más lento
            volume=self.config.volumen,
        )
        # synthesize() devuelve un trozo de audio por cada frase (¡un generador!)
        trozos = list(self.motor.synthesize(texto, syn_config=ajustes))
        if not trozos:
            return np.zeros(0, dtype=np.int16), 22_050
        audio = np.concatenate([t.audio_int16_array for t in trozos])
        return audio, trozos[0].sample_rate

    def decir(self, texto: str) -> None:
        """Lee el texto en voz alta y espera a que termine."""
        texto = limpiar_para_voz(texto)
        if not texto:
            return
        audio, frecuencia = self.sintetizar(texto)
        sd.play(audio, frecuencia)
        try:
            sd.wait()  # bloquea hasta que termina de sonar
        except KeyboardInterrupt:
            sd.stop()  # Ctrl+C corta la voz en seco
            raise

    def parar(self) -> None:
        """Corta en seco el audio que esté sonando (se puede llamar desde otro hilo)."""
        sd.stop()

    def precalentar(self) -> None:
        """La primera síntesis es lenta (se inicializa el motor): la hacemos ya."""
        self.sintetizar("Hola.")


def _cargar_piper(nombre_voz: str):
    """Carga la voz de Piper; si no está en models/piper, la descarga (solo una vez)."""
    from piper import PiperVoice
    from piper.download_voices import download_voice

    ruta = CARPETA_VOCES / f"{nombre_voz}.onnx"
    if not ruta.exists():
        log.info("Descargando la voz %s (solo la primera vez)...", nombre_voz)
        CARPETA_VOCES.mkdir(parents=True, exist_ok=True)
        download_voice(nombre_voz, CARPETA_VOCES)
    return PiperVoice.load(ruta)

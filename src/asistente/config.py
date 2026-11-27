"""Carga de la configuración del asistente desde la carpeta config/."""

import tomllib  # incluido en Python 3.11+, no hay que instalar nada
from dataclasses import dataclass, field
from pathlib import Path

# Ruta a la raíz del proyecto, calculada a partir de la ubicación de ESTE archivo:
# src/asistente/config.py -> parents[0]=asistente, [1]=src, [2]=raíz del proyecto
RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
CARPETA_CONFIG = RAIZ_PROYECTO / "config"
RUTA_CONFIG = CARPETA_CONFIG / "settings.toml"
RUTA_PERSONALIDAD = CARPETA_CONFIG / "personalidad.txt"
# Los modelos descargados se guardan DENTRO del proyecto (ignorado por Git).
CARPETA_MODELOS = RAIZ_PROYECTO / "models"


@dataclass(frozen=True)
class WakeWordConfig:
    """Configuración de la palabra de activación."""

    activada: bool
    palabra: str
    modelo: str
    umbral: float


@dataclass(frozen=True)
class LLMConfig:
    """Configuración del modelo de lenguaje (el "cerebro")."""

    modelo: str
    temperatura: float
    max_mensajes_historial: int
    pensar: bool
    mantener_cargado: str


@dataclass(frozen=True)
class HerramientasConfig:
    """Configuración de las herramientas (lo que el asistente puede HACER)."""

    activadas: bool
    ciudad: str
    # dict = un diccionario {nombre: programa}. field(default_factory=dict) da un
    # diccionario vacío por defecto (nunca pongas "= {}" en una dataclass: se
    # compartiría el MISMO diccionario entre todos los objetos).
    aplicaciones: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class MemoriaConfig:
    """Configuración de la memoria a largo plazo."""

    activada: bool
    ruta: str
    modelo_embeddings: str
    max_recuerdos: int
    umbral: float

    @property
    def ruta_absoluta(self) -> Path:
        """La ruta del archivo, resuelta desde la carpeta del proyecto."""
        return RAIZ_PROYECTO / self.ruta


@dataclass(frozen=True)
class STTConfig:
    """Configuración del reconocimiento de voz (los "oídos")."""

    modelo: str
    dispositivo: str
    tipo_computo: str
    microfono: int


@dataclass(frozen=True)
class VADConfig:
    """Configuración de la detección de voz (saber cuándo terminas de hablar)."""

    umbral: float
    silencio_fin_ms: int
    espera_max_s: float
    duracion_max_s: float


@dataclass(frozen=True)
class TTSConfig:
    """Configuración de la síntesis de voz (la "boca")."""

    activada: bool
    voz: str
    velocidad: float
    volumen: float


@dataclass(frozen=True)
class Config:
    """Configuración del asistente.

    Una dataclass genera automáticamente __init__, __repr__, etc.
    frozen=True la hace inmutable: nadie puede cambiarla por accidente.
    """

    nombre: str
    idioma: str
    wake_word: WakeWordConfig
    llm: LLMConfig  # una dataclass dentro de otra: agrupa lo relacionado
    herramientas: HerramientasConfig
    memoria: MemoriaConfig
    stt: STTConfig
    vad: VADConfig
    tts: TTSConfig


def cargar_config(ruta: Path = RUTA_CONFIG) -> Config:
    """Lee el archivo TOML y devuelve un objeto Config."""
    with ruta.open("rb") as f:  # tomllib exige abrir en modo binario ("rb")
        datos = tomllib.load(f)

    return Config(
        nombre=datos["asistente"]["nombre"],
        idioma=datos["asistente"]["idioma"],
        # ** "desempaqueta" el diccionario: {"modelo": "x", ...} -> modelo="x", ...
        wake_word=WakeWordConfig(**datos["wake_word"]),
        llm=LLMConfig(**datos["llm"]),
        herramientas=HerramientasConfig(**datos["herramientas"]),
        memoria=MemoriaConfig(**datos["memoria"]),
        stt=STTConfig(**datos["stt"]),
        vad=VADConfig(**datos["vad"]),
        tts=TTSConfig(**datos["tts"]),
    )


def cargar_personalidad(nombre: str, ruta: Path = RUTA_PERSONALIDAD) -> str:
    """Lee el prompt de sistema y sustituye {nombre} por el nombre del asistente."""
    texto = ruta.read_text(encoding="utf-8")
    return texto.replace("{nombre}", nombre).strip()

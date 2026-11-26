"""Carga de la configuración del asistente desde config/settings.toml."""

import tomllib  # incluido en Python 3.11+, no hay que instalar nada
from dataclasses import dataclass
from pathlib import Path

# Ruta a la raíz del proyecto, calculada a partir de la ubicación de ESTE archivo:
# src/asistente/config.py -> parents[0]=asistente, [1]=src, [2]=raíz del proyecto
RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
RUTA_CONFIG = RAIZ_PROYECTO / "config" / "settings.toml"


@dataclass(frozen=True)
class Config:
    """Configuración del asistente.

    Una dataclass genera automáticamente __init__, __repr__, etc.
    frozen=True la hace inmutable: nadie puede cambiarla por accidente.
    """

    nombre: str
    idioma: str
    wake_word: str


def cargar_config(ruta: Path = RUTA_CONFIG) -> Config:
    """Lee el archivo TOML y devuelve un objeto Config."""
    with ruta.open("rb") as f:  # tomllib exige abrir en modo binario ("rb")
        datos = tomllib.load(f)

    return Config(
        nombre=datos["asistente"]["nombre"],
        idioma=datos["asistente"]["idioma"],
        wake_word=datos["wake_word"]["palabra"],
    )

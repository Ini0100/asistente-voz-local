"""Tests de la carga de configuración.

pytest busca automáticamente archivos test_*.py y funciones test_*.
"""

from pathlib import Path

from asistente.config import Config, cargar_config


def test_carga_config_real():
    """El settings.toml del proyecto se carga sin errores."""
    config = cargar_config()
    assert isinstance(config, Config)
    assert config.nombre  # no está vacío


def test_carga_config_personalizada(tmp_path: Path):
    """tmp_path es una carpeta temporal que pytest crea (y borra) para el test."""
    archivo = tmp_path / "settings.toml"
    archivo.write_text(
        '[asistente]\nnombre = "Prueba"\nidioma = "en"\n[wake_word]\npalabra = "hola prueba"\n',
        encoding="utf-8",
    )

    config = cargar_config(archivo)

    assert config == Config(nombre="Prueba", idioma="en", wake_word="hola prueba")

"""Punto de entrada del asistente.

Se puede ejecutar de dos formas:
    python -m asistente
    asistente            (comando creado por pyproject.toml)
"""

from asistente import __version__
from asistente.config import cargar_config


def main() -> None:
    config = cargar_config()
    print(f"{config.nombre} v{__version__} en línea.")
    print(f"Idioma: {config.idioma} | Palabra de activación: '{config.wake_word}'")


# Este bloque solo se ejecuta si lanzas el archivo directamente,
# no cuando otro módulo lo importa.
if __name__ == "__main__":
    main()

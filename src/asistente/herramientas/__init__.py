"""Herramientas que el asistente puede usar.

Para añadir una herramienta nueva:
    1. Crea un módulo en esta carpeta (o usa uno existente).
    2. Escribe la función con el decorador @REGISTRO.herramienta(...).
    3. Impórtalo abajo para que se registre al arrancar.
"""

# Importar cada módulo ejecuta sus decoradores, que apuntan las herramientas en
# REGISTRO. Por eso estos imports "no se usan" pero son necesarios (noqa: F401).
from asistente.config import HerramientasConfig
from asistente.herramientas import (  # noqa: F401
    interfaz,
    mapa,
    sistema,
    temporizadores,
    tiempo,
    wikipedia,
)
from asistente.herramientas.registro import REGISTRO, Parametro, RegistroHerramientas
from asistente.herramientas.temporizadores import GESTOR as TEMPORIZADORES


def configurar_herramientas(config: HerramientasConfig) -> None:
    """Aplica la parte de settings.toml que necesitan algunas herramientas."""
    sistema.configurar_aplicaciones(REGISTRO, config.aplicaciones)
    tiempo.configurar(config.ciudad)


__all__ = [
    "REGISTRO",
    "TEMPORIZADORES",
    "Parametro",
    "RegistroHerramientas",
    "configurar_herramientas",
]

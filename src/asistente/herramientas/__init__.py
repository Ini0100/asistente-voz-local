"""Herramientas que el asistente puede usar.

Para añadir una herramienta nueva:
    1. Crea un módulo en esta carpeta (o usa uno existente).
    2. Escribe la función con el decorador @REGISTRO.herramienta(...).
    3. Impórtalo abajo para que se registre al arrancar.
"""

# Importar cada módulo ejecuta sus decoradores, que apuntan las herramientas en
# REGISTRO. Por eso estos imports "no se usan" pero son necesarios (noqa: F401).
from asistente.herramientas import tiempo  # noqa: F401
from asistente.herramientas.registro import REGISTRO, Parametro, RegistroHerramientas

__all__ = ["REGISTRO", "Parametro", "RegistroHerramientas"]

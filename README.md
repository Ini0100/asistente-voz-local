# Asistente virtual por voz local

Asistente de voz inspirado en los asistentes de ciencia ficción, que funciona **100 % en local**:
sin APIs de pago y sin enviar tus datos a internet.

> 🚧 En desarrollo. Ver el [roadmap](docs/ROADMAP.md).

## Stack

Python 3.11 · Ollama · faster-whisper · Piper TTS · openWakeWord · SQLite

## Instalación

```bash
# 1. Crear y activar el entorno virtual (Windows / PowerShell)
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Instalar el proyecto en modo editable con las herramientas de desarrollo
pip install -e ".[dev]"
```

## Uso

```bash
asistente
```

## Desarrollo

```bash
pytest          # ejecutar tests
ruff check .    # revisar estilo y errores
ruff format .   # formatear el código
```

## Estructura

```
├── config/settings.toml   # configuración (nombre, wake word...)
├── docs/                  # documentación y roadmap
├── src/asistente/         # código fuente
└── tests/                 # tests automáticos
```

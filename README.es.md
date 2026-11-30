# Asistente virtual por voz local

> 🇬🇧 [English version](README.md)

Asistente de voz inspirado en los asistentes de ciencia ficción, que funciona **100 % en local**:
sin APIs de pago y sin enviar tu voz ni tus datos a ningún servidor. Tiene una interfaz HUD
holográfica de diseño propio, palabra de activación, herramientas y memoria a largo plazo.

> **Versión 1.0.0** · [Registro de cambios](CHANGELOG.md) · [Guía para demostraciones](docs/DEMO.md)
> · [Roadmap y decisiones](docs/ROADMAP.md)

![HUD: núcleo animado, paneles de sistema, clima, temporizadores y chat](docs/img/hud.png)

| Mapa holográfico 3D | Tablero de tareas por sprints |
|---|---|
| ![Mapa 3D con relieve](docs/img/mapa.png) | ![Tablero de tareas](docs/img/tablero.png) |

## Qué hace

- **Habla y escucha**: se activa con su nombre, detecta cuándo terminas de hablar y responde
  con voz mientras todavía está pensando el resto de la respuesta.
- **Usa herramientas**: el tiempo, Wikipedia, abrir aplicaciones (lista blanca), volumen,
  temporizadores y recordatorios.
- **Recuerda**: memoria a largo plazo con búsqueda por significado (embeddings + RAG).
- **Interfaz HUD**: ventana de escritorio con el núcleo animado según su estado, datos del
  sistema, clima, temporizadores y registro de la conversación.
- **Agenda**: calendario de eventos y tablero de tareas por sprints (estilo Trello, con
  arrastrar y soltar). Por voz: "apunta el dentista el viernes a las cinco", "crea una tarea
  para…", "marca la tarea X como hecha". Todo en local (`data/agenda.db`).
- **Pantalla por voz**: "cierra el chat", "quita el relieve", "abre el tablero"…
- **Mapa holográfico**: "Enséñame dónde está Tokio" y el HUD vuela hasta allí sobre un mapa
  del mundo con estilo propio: globo 3D al alejarse, relieve del terreno y edificios en 3D.

## Stack

Python 3.11 · Ollama (gemma4) · faster-whisper · Silero VAD · Piper TTS · openWakeWord ·
SQLite + embeddinggemma · pywebview (HTML/CSS/JS) · MapLibre GL JS + OpenFreeMap

## Licencia

El código de este repositorio se publica con la [licencia MIT](LICENSE). Los modelos y
datos de terceros (que se descargan, no vienen incluidos) tienen sus propias licencias: el
modelo de activación `hey_jarvis` de openWakeWord es **CC BY-NC-SA 4.0 (solo uso no
comercial)**, Piper (`piper-tts`) es GPL-3.0 y Gemma tiene sus propios términos de uso.
Detalles en el [README en inglés](README.md#license).

## Créditos y licencias de terceros

- Datos del mapa © [colaboradores de OpenStreetMap](https://www.openstreetmap.org/copyright)
  (ODbL), servidos por [OpenFreeMap](https://openfreemap.org) (gratuito, sin registro).
- [MapLibre GL JS](https://maplibre.org) 5.24.1, licencia BSD-3-Clause
  (`src/asistente/hud/web/vendor/maplibre/LICENSE.txt`).
- Relieve del terreno: [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) (Mapzen),
  conjunto de datos públicos de AWS Open Data (gratuito, sin cuenta).
- Búsqueda de lugares: [Nominatim](https://nominatim.org) (OpenStreetMap) y
  [Open-Meteo](https://open-meteo.com), ambos gratuitos y sin clave.

## Instalación

```bash
# 1. Crear y activar el entorno virtual (Windows / PowerShell)
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Instalar el proyecto con las herramientas de desarrollo
pip install -e ".[dev]"

# 3. (Opcional) Crear el icono y los accesos directos del escritorio y el menú Inicio
python scripts/instalar_acceso_directo.py
```

Requiere [Ollama](https://ollama.com) con los modelos `gemma4:e2b` y `embeddinggemma`.

## Uso

- **Aplicación (HUD)**: doble clic en el acceso directo, o búscalo por su nombre en el menú
  Inicio. También con el comando `asistente-hud`.
- **Terminal**: `asistente`.

Los registros (avisos y errores) se guardan en `data/asistente.log`.

## Arquitectura

```
             ┌──────────────┐   órdenes (cola)    ┌───────────────────────────────┐
 Terminal ──>│              │ ──────────────────> │ Núcleo (nucleo.py)            │
             │  Interfaces  │                     │  modos · comandos · eventos   │
 HUD ───────>│              │ <────────────────── │                               │
             └──────────────┘      eventos        └──┬──────┬──────┬──────┬───────┘
                                                     │      │      │      │
                       oído (Whisper + VAD) ─────────┘      │      │      └── voz (Piper, hilo Locutor)
                       palabra de activación ───────────────┘      │
                                cerebro (Ollama): enrutador de herramientas + redactor
                                                    └── memoria (SQLite + embeddings)
```

El núcleo no sabe nada de pantallas: recibe órdenes por una cola y emite eventos. La
terminal y el HUD son dos clientes del mismo núcleo.

## Desarrollo

```bash
pytest                                   # tests automáticos
ruff check . ; ruff format .             # estilo y formato
python evaluacion/banco_herramientas.py  # ¿elige bien las herramientas el modelo?
python evaluacion/banco_memoria.py       # ¿encuentra la memoria los recuerdos correctos?
```

Para ver el HUD en un navegador sin Python (modo demostración):
`python -m http.server 8765 --directory src/asistente/hud/web` y abre http://localhost:8765.

## Estructura

```
├── config/                # settings.toml (configuración) y personalidad.txt (prompt)
├── docs/ROADMAP.md        # fases del proyecto y decisiones medidas
├── ejemplos/              # ejemplos didácticos aislados (hilos, tool calling, embeddings)
├── evaluacion/            # bancos de pruebas con el modelo real
├── scripts/               # utilidades (icono y accesos directos)
├── src/asistente/
│   ├── nucleo.py          # la lógica del asistente (modos, comandos, eventos)
│   ├── __main__.py        # interfaz de terminal
│   ├── hud/               # interfaz gráfica: app.py (Python) + web/ (HTML, CSS, JS)
│   ├── cerebro.py         # LLM: enrutador de herramientas + redactor con personalidad
│   ├── oido.py · vad.py · activacion.py    # micrófono, fin de frase, "Hey Jarvis"
│   ├── voz.py · locutor.py                 # síntesis de voz y hilo que habla
│   ├── memoria.py         # memoria a largo plazo (SQLite + embeddings)
│   └── herramientas/      # tiempo, Wikipedia, sistema, temporizadores, recuerdos
└── tests/                 # tests automáticos (sin micrófono, altavoces ni Ollama)
```

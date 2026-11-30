# Local Voice Assistant

> 🇪🇸 [Versión en español](README.es.md)

A sci-fi inspired voice assistant that runs **100% on your own computer**: no paid APIs, no
cloud, no accounts. Your voice and your data never leave your machine. It has a holographic
HUD of its own design, a wake word, tools, a 3D map, an agenda and long-term memory.

The assistant speaks and understands **Spanish** (the code and comments are in Spanish too:
this is a learning project and they explain every step).

> **Version 1.0.0** · [Changelog](CHANGELOG.md) · [Demo guide](docs/DEMO.md) ·
> [Roadmap and measured decisions](docs/ROADMAP.md) (Spanish)

![HUD: animated core, system panels, weather, timers and chat](docs/img/hud.png)

| Holographic 3D map | Sprint task board |
|---|---|
| ![3D map with terrain](docs/img/mapa.png) | ![Task board with sprints](docs/img/tablero.png) |

## Features

- **Voice from start to finish**: say *"Hey Jarvis"*, talk, and it detects when you stop
  speaking (VAD). It starts answering out loud while the model is still writing the rest.
- **Tools**: weather, Wikipedia, opening apps (allow-list only), system volume, timers and
  reminders.
- **Long-term memory**: "remember that my favourite colour is blue". Retrieval by meaning
  (embeddings + RAG) in a local SQLite database.
- **Holographic map**: "show me where Tokyo is" and the HUD flies there. Globe view, 3D
  terrain and 3D buildings, which can be toggled by voice or with a button.
- **Agenda**: calendar and a Trello-style task board with sprints (drag & drop). By voice:
  "the dentist on Friday at five", "create a task to…", "mark task X as done".
- **Screen control by voice**: "close the chat", "remove the terrain", "open the board"…
- **Robust for live demos**: clear startup errors with a *Retry* button, a single warning
  when there is no microphone, single instance, and a button to clear the conversation.

## How it works

```
             ┌──────────────┐   commands (queue)  ┌───────────────────────────────┐
 Terminal ──>│              │ ──────────────────> │ Core (nucleo.py)              │
             │  Interfaces  │                     │  modes · commands · events    │
 HUD ───────>│              │ <────────────────── │                               │
             └──────────────┘       events        └──┬──────┬──────┬──────┬───────┘
                                                     │      │      │      │
                         ears (Whisper + VAD) ───────┘      │      │      └── voice (Piper, speaker thread)
                         wake word ─────────────────────────┘      │
                              brain (Ollama): tool router + writer with personality
                                                    └── memory (SQLite + embeddings)
```

- The **core knows nothing about screens**: it receives commands through a queue and emits
  events. The terminal and the HUD are two clients of the same core.
- **The LLM is split in two roles**: a *router* with a minimal prompt decides which tool to
  use, and a *writer* with the personality answers. A small model chooses tools much more
  reliably this way.
- **Rules where the model is not reliable**: predictable commands ("close the chat", "create
  a task to…") and spoken dates and times are handled by deterministic code. The model
  handles everything else.
- **Decisions are measured, not guessed**: there are benchmarks with the real model for tool
  selection and memory retrieval (`evaluacion/`). The results are in the
  [roadmap](docs/ROADMAP.md).

## Stack

| Role | Tool |
|---|---|
| LLM | [Ollama](https://ollama.com) + `gemma4:e2b` (runs on a 4 GB laptop GPU) |
| Speech to text | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (`small`, int8, CPU) |
| End of speech | [Silero VAD](https://github.com/snakers4/silero-vad) |
| Wake word | [openWakeWord](https://github.com/dscripka/openWakeWord) (`hey_jarvis`) |
| Text to speech | [Piper](https://github.com/OHF-Voice/piper1-gpl) (`es_ES-davefx-medium`) |
| Memory | SQLite + `embeddinggemma` embeddings |
| Interface | [pywebview](https://pywebview.flowrl.com) (HTML/CSS/JS) + [MapLibre GL JS](https://maplibre.org) |
| Quality | pytest (300+ tests), ruff |

## Requirements

- **Windows 10/11** (volume control and the desktop shortcut use Windows APIs).
- **Python 3.11**.
- **[Ollama](https://ollama.com)**, free.
- A microphone and speakers. Without a microphone it works in keyboard mode.
- Recommended: 16 GB of RAM and an NVIDIA GPU with 4 GB or more. It also runs on CPU only,
  but more slowly.

## Installation

```powershell
# 1. Download the models used by Ollama
ollama pull gemma4:e2b
ollama pull embeddinggemma

# 2. Clone the repository and create a virtual environment
git clone https://github.com/Ini0100/asistente-voz-local.git
cd asistente-voz-local
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1

# 3. Install the project (with the development tools)
pip install -e ".[dev]"

# 4. (Optional) Create the icon and the desktop / Start menu shortcuts
python scripts/instalar_acceso_directo.py
```

The first time it starts, it downloads the voice, Whisper and wake word models by itself
(about 530 MB, into `models/`).

## Usage

- **App (HUD)**: double-click the desktop shortcut, or run `asistente-hud`.
- **Terminal**: `asistente`.
- Say **"Hey Jarvis"** (it was trained on English voices, so pronounce it in English) or type
  in the chat.

Settings (city for the weather, allowed apps, voice, models…) are in
[`config/settings.toml`](config/settings.toml). Logs are saved to `data/asistente.log`.

## Development

```powershell
pytest                                   # automated tests (no microphone, speakers or Ollama needed)
ruff check . ; ruff format .             # linting and formatting
python evaluacion/banco_herramientas.py  # does the model choose the right tools?
python evaluacion/banco_memoria.py       # does memory find the right facts?
```

To see the HUD in a browser without Python (demo mode with fake data):
`python -m http.server 8765 --directory src/asistente/hud/web`, then open
http://localhost:8765.

## Project structure

```
├── config/                # settings.toml (configuration) and personalidad.txt (prompt)
├── docs/                  # roadmap with measured decisions and demo guide
├── ejemplos/              # small standalone learning examples (threads, tool calling, embeddings)
├── evaluacion/            # benchmarks with the real model
├── scripts/               # utilities (icon and shortcuts)
├── src/asistente/
│   ├── nucleo.py          # assistant logic (modes, commands, events)
│   ├── __main__.py        # terminal interface
│   ├── hud/               # graphical interface: app.py (Python) + web/ (HTML, CSS, JS)
│   ├── cerebro.py         # LLM: tool router + writer with personality
│   ├── ordenes.py         # rule-based commands (screen, tasks)
│   ├── fechas.py          # spoken dates and times, parsed by code
│   ├── oido.py · vad.py · activacion.py    # microphone, end of speech, wake word
│   ├── voz.py · locutor.py                 # speech synthesis and the speaking thread
│   ├── memoria.py · agenda.py              # local SQLite databases
│   └── herramientas/      # weather, Wikipedia, map, system, timers, memory, agenda, screen
└── tests/                 # automated tests
```

## License

The code in this repository is released under the [MIT License](LICENSE).

Third-party models and data have their own licenses. They are **downloaded, not included**
in this repository:

- **Wake word model** `hey_jarvis` (openWakeWord): the openWakeWord code is Apache 2.0, but
  its pre-trained models are
  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) (**non-commercial
  use only**).
- **Voice** `es_ES-davefx-medium` (Piper): MIT, trained on a CC0 dataset.
- **Piper** (`piper-tts`, installed by pip) is GPL-3.0. MIT is compatible with it, but if
  you distribute a build that bundles Piper, that combined program falls under the GPL.
- **Gemma** models: subject to the [Gemma Terms of Use](https://ai.google.dev/gemma/terms).
- **Whisper** and **Silero VAD**: MIT.
- [MapLibre GL JS](https://maplibre.org) 5.24.1 is included in the repository under the
  BSD-3-Clause license (`src/asistente/hud/web/vendor/maplibre/LICENSE.txt`).
- Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) (ODbL),
  served by [OpenFreeMap](https://openfreemap.org).
- Terrain: [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) (Mapzen) on AWS
  Open Data.
- Place search and weather: [Nominatim](https://nominatim.org) and
  [Open-Meteo](https://open-meteo.com).

"Jarvis" is only the name of the pre-trained wake word model. This is an independent
learning project, not affiliated with any company or franchise.

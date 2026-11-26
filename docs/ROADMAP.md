# Roadmap

Asistente virtual por voz 100 % local y gratuito. Cada fase termina con algo que funciona.

## Hardware de referencia

| Componente | Modelo | Implicación |
|---|---|---|
| GPU | RTX 3050 Laptop, 4 GB VRAM | LLM de 3-4B parámetros cuantizado |
| CPU | i7-12700H (14 núcleos) | STT y TTS en CPU, GPU reservada al LLM |
| RAM | 16 GB | Suficiente |

## Stack

| Función | Herramienta |
|---|---|
| LLM | Ollama + modelo pequeño (Qwen / Llama / Gemma, 3-4B) |
| Voz → texto | faster-whisper |
| Detección de voz | Silero VAD |
| Palabra de activación | openWakeWord |
| Texto → voz | Piper TTS |
| Audio | sounddevice + numpy |
| Memoria | SQLite + embeddings (Ollama) |
| Calidad | pytest, ruff, Git |

## Fases

- [x] **Fase 0 – Preparar el proyecto.** venv, estructura `src/`, pyproject.toml, Git, tests y linter.
- [x] **Fase 1 – Cerebro.** Chat por consola con Ollama, streaming, personalidad, historial, precarga del modelo.
- [ ] **Fase 2 – Oídos.** Grabar micrófono y transcribir con faster-whisper.
- [ ] **Fase 3 – Voz.** Síntesis con Piper, voz en español.
- [ ] **Fase 4 – Conversación completa.** Bucle voz→LLM→voz, VAD, TTS por frases, hilos y colas.
- [ ] **Fase 5 – Palabra de activación.** Escucha en segundo plano con openWakeWord; modelo propio.
- [ ] **Fase 6 – Herramientas.** Function calling: hora, apps, volumen, tiempo (Open-Meteo), recordatorios. Lista blanca de acciones.
- [ ] **Fase 7 – Memoria.** SQLite + embeddings, recuperación de recuerdos relevantes (RAG).
- [ ] **Fase 8 – Pulido.** Interrupciones, logs, tests, manejo de errores, GUI opcional, demo.

## Expectativas realistas

- Latencia de respuesta: ~1,5–4 s.
- Un modelo de 4B conversa bien pero falla en razonamiento complejo y a veces al elegir herramientas.

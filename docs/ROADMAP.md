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
- [x] **Fase 2 – Oídos.** Grabar micrófono y transcribir con faster-whisper (funciona sin conexión). Fecha y hora inyectadas en el contexto.
- [x] **Fase 3 – Voz.** Síntesis con Piper (es_ES-davefx-medium), limpieza de texto para voz, comando /voz.
- [x] **Fase 4 – Conversación completa.** Habla por frases en un hilo (Locutor + cola), VAD con Silero (fin de frase automático), modo conversación continua. Latencia hasta la primera palabra: ~2,3 s → ~0,9 s.
- [x] **Fase 5 – Palabra de activación.** "Hey Jarvis" con openWakeWord (modelo preentrenado), modos teclado/reposo/conversación, pitidos generados con numpy. *Pendiente para Fase 8: entrenar un modelo propio con el nombre definitivo.*
- [x] **Fase 6 – Herramientas.** Registro con decorador y lista blanca, enrutador separado del redactor, tiempo (Open-Meteo), Wikipedia, aplicaciones, volumen, temporizadores y recordatorios, banco de pruebas (`evaluacion/banco_herramientas.py`): gemma4:e2b 88 %, 0 falsos positivos. Se mantiene gemma4:e2b. Limitación conocida: ante "¿qué tiempo hace?" sin ciudad, a menudo pregunta la ciudad. *Plan original:* Function calling: apps, volumen, tiempo (Open-Meteo), recordatorios, **búsqueda en internet** (servicios gratuitos sin clave: Wikipedia, DuckDuckGo...). Lista blanca de acciones. Comparar gemma4:e2b vs qwen3.5:2b en fiabilidad de herramientas.
- [x] **Fase 7 – Memoria.** SQLite + embeddings (embeddinggemma), RAG con umbral elegido por banco de pruebas (0,20: 12/13 aciertos, 0 ruido), herramientas recordar/olvidar/consultar, comandos /memoria y /olvidar. Enrutador con ventana del último intercambio (16/16). Defensa en 3 capas contra acciones fingidas.
- [x] **Fase 7.5 – Interfaz HUD.** Núcleo separado de las interfaces (cola de órdenes + eventos), HUD con pywebview (HTML/CSS/JS, diseño original), modo demo en navegador, registro en archivo, memoria segura entre hilos, acceso directo con icono propio.
- [x] **Fase 7.6 – Mapa holográfico.** MapLibre GL JS 5.24.1 (BSD, guardada en el proyecto y verificada con SHA-512; la v6 solo trae módulos ES, que no cargan desde `file://`) + datos de OpenFreeMap (sin registro ni claves). Estilo propio en cian con globo 3D. Herramienta `mostrar_en_mapa`: Nominatim con Open-Meteo de respaldo (Nominatim a veces tarda), zoom por tipo de lugar. Banco: 9/9, sin regresiones. Después: edificios 3D (`fill-extrusion` con las alturas de OpenStreetMap), relieve con Terrain Tiles de AWS Open Data (sin cuenta) y sombreado, cámara inclinada según el zoom y centrado del marcador midiendo su posición en pantalla (con relieve, la cumbre del Everest quedaba pegada al borde).
- [x] **Fase 7.7 – Agenda y control de pantalla.** Calendario y tablero por sprints (SQLite local, claves foráneas, CHECK). Fechas y horas habladas interpretadas por código (`fechas.py`), no por el modelo. Chat plegable y relieve on/off por botón y por voz. Órdenes de pantalla por REGLAS (`ordenes.py`): el modelo fallaba "Activa el relieve" tras "Quita el relieve" (se inventó una herramienta). Ventana del enrutador re-medida contando la lista EXACTA de herramientas: "solo pregunta anterior" repetía acciones (descartada); se mantiene "último intercambio". Banco: 117/123 (95 %).
- [x] **Fase 8 – Versión 1.0 para demostraciones.** Borrar la conversación (botón y voz). RAM medida por componente: el historial NO era el causante; el mapa 3D sí (+920 MB) → se libera tras 30 s cerrado (−806 MB). Pantalla de error de arranque con Reintentar, aviso único sin micrófono, una sola instancia. CHANGELOG y guía de demostración (`docs/DEMO.md`). Ensayo general del guion en el HUD real: 16/20 → 20/20 (relieve que se ignoraba durante la carga; crear y mover tareas por reglas).
- [ ] **Más adelante** (ideas pendientes del usuario; publicar el repositorio, licencia, CI…). *Plan original de la Fase 8:* Interrupciones, logs, tests, manejo de errores, GUI opcional, demo.

## Principio: local primero

El cerebro, los oídos y la voz funcionan sin internet y sin APIs de pago. Internet
es una **herramienta opcional** (Fase 6) que el asistente usa solo cuando la necesita.

## Expectativas realistas

- Latencia de respuesta: ~1,5–4 s.
- Un modelo de 4B conversa bien pero falla en razonamiento complejo y a veces al elegir herramientas.

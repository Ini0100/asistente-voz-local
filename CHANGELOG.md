# Registro de cambios

Formato inspirado en [Keep a Changelog](https://keepachangelog.com/es-ES/). Versiones con
[versionado semántico](https://semver.org/lang/es/): MAYOR.MENOR.PARCHE.

## [1.0.0] – 2026-11-27

Primera versión completa, lista para demostraciones en directo.

### Funciones
- **Voz de principio a fin**: palabra de activación ("Hey Jarvis"), detección automática del
  fin de frase (VAD), transcripción con Whisper y respuesta hablada con Piper que empieza
  mientras el modelo aún está pensando.
- **Cerebro local** con Ollama (gemma4:e2b): enrutador de herramientas separado del redactor
  con personalidad.
- **Herramientas**: tiempo, Wikipedia, mapa, aplicaciones (lista blanca), volumen,
  temporizadores, recordatorios, memoria, agenda y control de la pantalla.
- **Memoria a largo plazo** con SQLite y embeddings (RAG).
- **HUD** holográfico: núcleo animado según el estado, paneles de sistema, clima y
  temporizadores, chat plegable.
- **Mapa** holográfico con globo, relieve del terreno y edificios en 3D (activable).
- **Agenda**: calendario y tablero de tareas por sprints (arrastrar y soltar), por voz y a mano.

### Cambios de esta versión (Fase 8: preparación para demostraciones)
- **Borrar la conversación** con un botón en el chat o por voz ("borra la conversación",
  "empecemos de nuevo"). Borra el historial y el registro del chat; no toca la memoria.
- **RAM**: el mapa se libera por completo tras 30 s cerrado. Medido: la ventana del HUD
  volvía de 1585 MB a 779 MB. (El historial de conversación estaba limitado a 20 mensajes
  y no era el causante.)
- **Errores de arranque explicados**: si Ollama está cerrado o falta un modelo, el HUD lo
  dice con la solución y un botón **Reintentar** (sin cerrar la aplicación).
- **Sin micrófono**: un solo aviso y modo teclado (antes, 6 errores cada 3 segundos).
- **Una sola instancia**: abrir Jarvis dos veces ya no crea dos asistentes hablando a la vez.
- **Ensayo general del guion de la demo** (20 pasos en el HUD real): de 16/20 a **20/20**.
  - "Quita el relieve" se ignoraba si el mapa aún estaba descargando (corregido).
  - "Crea una tarea para…" y "Marca la tarea… como hecha" ahora van por reglas: con
    "presentación", el modelo preguntaba "¿para cuándo?" en vez de actuar.
  - El panel de temporizadores se actualiza al instante al poner uno.

### Limitaciones conocidas
- "¿Qué tiempo hace?" sin ciudad: el modelo a menudo pregunta la ciudad en vez de usar la
  configurada (basta con responderle).
- Algunas preguntas de datos ("¿cuál es el avión más rápido?") no siempre consultan Wikipedia.
- La palabra de activación está entrenada con voces inglesas: pronunciar "jei YÁR-vis".
- Con el mapa 3D abierto, la ventana del HUD puede usar ~1,5 GB de RAM.

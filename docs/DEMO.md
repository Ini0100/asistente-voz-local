# Guía para una demostración en directo

## Antes de empezar (5 minutos antes)

- [ ] **Ollama abierto**: su icono (una llama) debe estar junto al reloj de Windows.
- [ ] **Internet**: lo necesitan el mapa, el tiempo y Wikipedia (lo demás funciona sin él).
- [ ] **Micrófono** conectado y elegido como predeterminado en Windows. Altavoces con volumen.
- [ ] **Cerrar programas pesados**: Jarvis usa unos 8–9 GB de RAM en total (el modelo de
      lenguaje ocupa ~6,8 GB).
- [ ] **Abrir Jarvis 1–2 minutos antes** (doble clic en el acceso directo): cargar los modelos
      tarda un poco. Está listo cuando dice "… en línea" y muestra **EN REPOSO**.
- [ ] **Prueba rápida**: di "Hey Jarvis" y pregúntale la hora.
- [ ] **Empezar limpio**: botón **Borrar** del chat (o di "borra la conversación").
- [ ] (Opcional) Prepara un sprint con un par de tareas en el **tablero** para que no esté vacío.

## Guion sugerido (~5 minutos)

Cada bloque luce una función. Entre bloques no hace falta repetir "Hey Jarvis" mientras
la conversación siga activa (si te callas unos segundos, vuelve al reposo).

| # | Qué decir | Qué se ve |
|---|---|---|
| 1 | "**Hey Jarvis**" (espera el pitido) · "Preséntate" | El núcleo reacciona a tu voz; responde hablando |
| 2 | "¿Qué tiempo hace en Madrid?" | Usa una herramienta (etiqueta en el chat) |
| 3 | "Enséñame dónde está Tokio" | El mapa vuela hasta Tokio |
| 4 | "Muéstrame el monte Everest" | Relieve 3D de las montañas |
| 5 | "Muéstrame la Torre Eiffel" | Edificios en 3D |
| 6 | "Quita el relieve" · "Vuelve a poner el relieve" | Vista plana / 3D al instante |
| 7 | "¿Quién fue Nikola Tesla?" | Consulta Wikipedia |
| 8 | "Avísame en 30 segundos" | Temporizador en el panel; avisa hablando |
| 9 | "Apunta que el viernes tengo dentista a las cinco" · "Abre el calendario" | El evento en el calendario |
| 10 | "Crea una tarea para preparar la presentación" · "Abre el tablero" · "Marca la tarea de la presentación como hecha" | La tarjeta cambia de columna |
| 11 | "Recuerda que mi color favorito es el azul" · (más tarde) "¿Qué sabes de mí?" | Memoria a largo plazo |
| 12 | "Cierra el chat" · "Abre el chat" | La pantalla obedece a la voz |
| 13 | Pídele algo largo y pulsa **Parar** (o Esc) | Se calla al instante |

**Para explicar mientras tanto:** todo funciona en el propio ordenador (sin pagar APIs ni
enviar la voz a ningún servidor); el modelo de lenguaje es pequeño (~2B parámetros) y por eso
el sistema separa "decidir qué herramienta usar" de "redactar la respuesta".

## Si algo falla durante la demo

| Problema | Solución rápida |
|---|---|
| No reacciona a "Hey Jarvis" | Pronuncia "jei **YÁR**-vis", más cerca del micro. O pulsa **Escuchar** / barra espaciadora |
| Pantalla roja "No se ha podido iniciar" | Lee el mensaje (normalmente: abrir Ollama) y pulsa **Reintentar** |
| "No puedo usar el micrófono" | Revisa el micrófono; mientras tanto, **escribe** en el chat |
| Responde algo raro o se lía | "Borra la conversación" y vuelve a preguntar |
| Habla demasiado | Botón **Parar** o tecla **Esc** |
| El mapa no carga | Falta internet (el resto sigue funcionando) |
| Va lento | Cierra el mapa: a los 30 s libera ~800 MB |
| Se queda colgado | Cierra la ventana y vuelve a abrir Jarvis. El registro está en `data/asistente.log` |

## Preguntas que suelen hacer

- **¿Necesita internet?** No para conversar, oír y hablar. Sí para el mapa, el tiempo y Wikipedia.
- **¿Cuánto cuesta?** Nada: todo es software libre o servicios gratuitos sin registro.
- **¿Se guarda lo que digo?** Solo en este ordenador (`data/`), y se puede borrar desde la
  propia interfaz (memoria, conversación, agenda).
- **¿Qué tarjeta gráfica hace falta?** Funciona con una RTX 3050 de 4 GB; el modelo se reparte
  entre la gráfica y la RAM.

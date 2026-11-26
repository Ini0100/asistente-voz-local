"""Punto de entrada del asistente.

Se puede ejecutar de dos formas:
    python -m asistente
    asistente            (comando creado por pyproject.toml)
"""

import time

import ollama

from asistente import __version__
from asistente.cerebro import Cerebro
from asistente.config import cargar_config, cargar_personalidad
from asistente.oido import Grabadora, Transcriptor

AYUDA = (
    "Escribe tu mensaje, o pulsa Enter sin escribir nada para HABLAR.\n"
    "Comandos: /reset (olvidar conversación) · /historial (ver nº de mensajes) · /salir (terminar)"
)


def escuchar(grabadora: Grabadora, transcriptor: Transcriptor) -> str:
    """Graba hasta que el usuario pulse Enter y devuelve lo que ha dicho."""
    print("🎙  Grabando... (pulsa Enter para terminar)")
    audio = grabadora.grabar_hasta_enter()

    inicio = time.perf_counter()
    texto = transcriptor.transcribir(audio)
    duracion = time.perf_counter() - inicio

    if texto:
        print(f"Tú (voz): {texto}   [{duracion:.1f}s]")
    else:
        print("(No he entendido nada)")
    return texto


def main() -> None:
    config = cargar_config()
    cerebro = Cerebro(config.llm, cargar_personalidad(config.nombre))

    print(f"Iniciando {config.nombre} v{__version__} · cargando {config.llm.modelo}...")
    try:
        cerebro.precalentar()
    except ConnectionError:
        print("[Error] No puedo conectar con Ollama. Ábrelo y vuelve a intentarlo.")
        return
    except ollama.ResponseError as e:
        print(f"[Error de Ollama] {e.error}")
        return

    print(f"Cargando reconocimiento de voz (whisper-{config.stt.modelo})...")
    grabadora = Grabadora(config.stt.microfono)
    transcriptor = Transcriptor(config.stt, idioma=config.idioma)

    print(f"{config.nombre} en línea.")
    print(AYUDA)

    while True:
        try:
            texto = input("\nTú: ").strip()
        except (EOFError, KeyboardInterrupt):  # Ctrl+Z / Ctrl+C
            break

        if not texto:  # Enter sin texto -> modo voz
            texto = escuchar(grabadora, transcriptor)
            if not texto:
                continue
        if texto.lower() in ("/salir", "salir"):
            break
        if texto.lower() == "/reset":
            cerebro.reiniciar()
            print("(Conversación olvidada)")
            continue
        if texto.lower() == "/historial":
            print(f"(Recuerdo {len(cerebro.historial)} mensajes)")
            continue

        print(f"{config.nombre}: ", end="", flush=True)
        try:
            # Imprimimos cada trozo según llega. flush=True fuerza a mostrarlo ya,
            # sin esperar a que haya un salto de línea.
            for trozo in cerebro.responder(texto):
                print(trozo, end="", flush=True)
            print()
        except ConnectionError:
            print("\n[Error] No puedo conectar con Ollama. ¿Está abierto?")
        except ollama.ResponseError as e:
            print(f"\n[Error de Ollama] {e.error}")
        except KeyboardInterrupt:
            print("\n(Respuesta interrumpida)")

    print(f"\n{config.nombre} desconectado. Hasta pronto.")


# Este bloque solo se ejecuta si lanzas el archivo directamente,
# no cuando otro módulo lo importa.
if __name__ == "__main__":
    main()

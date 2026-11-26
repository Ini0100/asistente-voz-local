"""Punto de entrada del asistente.

Se puede ejecutar de dos formas:
    python -m asistente
    asistente            (comando creado por pyproject.toml)
"""

import time
from datetime import datetime

import ollama

from asistente import __version__
from asistente.cerebro import Cerebro
from asistente.config import cargar_config, cargar_personalidad
from asistente.contexto import saludo
from asistente.oido import Grabadora, Transcriptor
from asistente.voz import Voz

AYUDA = (
    "Escribe tu mensaje, o pulsa Enter sin escribir nada para HABLAR.\n"
    "Comandos: /reset (olvidar conversación) · /historial (ver nº de mensajes)\n"
    "          /voz (activar/desactivar voz) · /salir (terminar)"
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


def responder(cerebro: Cerebro, texto: str, nombre: str) -> str:
    """Muestra la respuesta según llega y la devuelve completa ("" si falla)."""
    print(f"{nombre}: ", end="", flush=True)
    trozos: list[str] = []
    try:
        # Imprimimos cada trozo según llega. flush=True fuerza a mostrarlo ya,
        # sin esperar a que haya un salto de línea.
        for trozo in cerebro.responder(texto):
            print(trozo, end="", flush=True)
            trozos.append(trozo)
        print()
    except ConnectionError:
        print("\n[Error] No puedo conectar con Ollama. ¿Está abierto?")
        return ""
    except ollama.ResponseError as e:
        print(f"\n[Error de Ollama] {e.error}")
        return ""
    except KeyboardInterrupt:
        print("\n(Respuesta interrumpida)")
        return ""
    return "".join(trozos)


def anunciar(texto: str, voz: Voz, voz_activada: bool) -> None:
    """Muestra un mensaje del asistente y, si la voz está activada, lo dice."""
    print(texto)
    if voz_activada:
        try:
            voz.decir(texto)
        except KeyboardInterrupt:
            pass  # si el usuario corta el saludo o la despedida, no pasa nada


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

    print(f"Cargando voz ({config.tts.voz})...")
    voz = Voz(config.tts)
    voz.precalentar()
    # Copiamos el valor de la config a una variable porque la config es
    # inmutable (frozen) y queremos poder cambiarlo en vivo con /voz.
    voz_activada = config.tts.activada

    print(AYUDA)
    anunciar(f"{saludo(datetime.now())}. {config.nombre} en línea.", voz, voz_activada)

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
        if texto.lower() == "/voz":
            voz_activada = not voz_activada  # not invierte: True <-> False
            print(f"(Voz {'activada' if voz_activada else 'desactivada'})")
            continue

        respuesta = responder(cerebro, texto, config.nombre)
        if respuesta and voz_activada:
            try:
                voz.decir(respuesta)
            except KeyboardInterrupt:
                print("(Voz interrumpida)")

    print()
    anunciar(f"{config.nombre} desconectado. Hasta pronto.", voz, voz_activada)


# Este bloque solo se ejecuta si lanzas el archivo directamente,
# no cuando otro módulo lo importa.
if __name__ == "__main__":
    main()

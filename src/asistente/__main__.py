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
from asistente.frases import DivisorFrases
from asistente.locutor import Locutor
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


def responder(cerebro: Cerebro, texto: str, nombre: str, locutor: Locutor | None) -> None:
    """Muestra la respuesta según llega y, si hay locutor, la dice frase a frase.

    locutor=None significa "voz desactivada": solo texto.
    """
    print(f"{nombre}: ", end="", flush=True)
    divisor = DivisorFrases()
    try:
        for trozo in cerebro.responder(texto):
            # Imprimimos cada trozo según llega. flush=True fuerza a mostrarlo ya.
            print(trozo, end="", flush=True)
            if locutor:
                # En cuanto se completa una frase, va a la cola del Locutor, que
                # empieza a decirla MIENTRAS el LLM sigue generando la siguiente.
                for frase in divisor.alimentar(trozo):
                    locutor.decir(frase)
        print()
        if locutor:
            resto = divisor.vaciar()  # la última frase puede no acabar en punto
            if resto:
                locutor.decir(resto)
            locutor.esperar()  # no volvemos a escuchar hasta que termine de hablar
    except ConnectionError:
        print("\n[Error] No puedo conectar con Ollama. ¿Está abierto?")
    except ollama.ResponseError as e:
        print(f"\n[Error de Ollama] {e.error}")
    except KeyboardInterrupt:
        if locutor:
            locutor.callar()
        print("\n(Respuesta interrumpida)")


def anunciar(texto: str, locutor: Locutor | None) -> None:
    """Muestra un mensaje del asistente y, si la voz está activada, lo dice."""
    print(texto)
    if locutor:
        locutor.decir(texto)
        try:
            locutor.esperar()
        except KeyboardInterrupt:
            locutor.callar()  # si el usuario corta el saludo o la despedida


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
    locutor = Locutor(voz)  # arranca el hilo que hablará en segundo plano
    # Copiamos el valor de la config a una variable porque la config es
    # inmutable (frozen) y queremos poder cambiarlo en vivo con /voz.
    voz_activada = config.tts.activada

    def locutor_activo() -> Locutor | None:
        """El locutor si la voz está activada; None si no."""
        return locutor if voz_activada else None

    print(AYUDA)
    anunciar(f"{saludo(datetime.now())}. {config.nombre} en línea.", locutor_activo())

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

        responder(cerebro, texto, config.nombre, locutor_activo())

    print()
    anunciar(f"{config.nombre} desconectado. Hasta pronto.", locutor_activo())
    locutor.cerrar()


# Este bloque solo se ejecuta si lanzas el archivo directamente,
# no cuando otro módulo lo importa.
if __name__ == "__main__":
    main()

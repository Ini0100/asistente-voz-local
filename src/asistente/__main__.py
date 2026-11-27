"""Punto de entrada del asistente.

Se puede ejecutar de dos formas:
    python -m asistente
    asistente            (comando creado por pyproject.toml)
"""

import time
from datetime import datetime
from enum import Enum

import ollama

from asistente import __version__
from asistente.activacion import DetectorPalabra
from asistente.cerebro import Cerebro
from asistente.comandos import Comando, interpretar_comando
from asistente.config import VADConfig, cargar_config, cargar_personalidad
from asistente.contexto import saludo
from asistente.frases import DivisorFrases
from asistente.herramientas import REGISTRO, TEMPORIZADORES, configurar_herramientas
from asistente.herramientas.recuerdos import configurar_recuerdos
from asistente.locutor import Locutor
from asistente.memoria import Embebedor, Memoria
from asistente.oido import Grabadora, Transcriptor
from asistente.sonidos import reproducir, sonido_activacion, sonido_reposo
from asistente.vad import DetectorVoz
from asistente.voz import Voz

AYUDA = (
    "Escribe tu mensaje, o pulsa Enter sin escribir nada para HABLAR.\n"
    "Los comandos se pueden escribir (con o sin /) o decir en voz alta.\n"
    "Comandos: /reposo (esperar la palabra de activación) · /conversacion (hablar sin pulsar)\n"
    "          /reset (olvidar conversación) · /historial (ver nº de mensajes)\n"
    "          /memoria (ver recuerdos) · /olvidar <nº | todo> (borrar recuerdos)\n"
    "          /voz (activar/desactivar voz) · /salir (terminar)"
)


class Modo(Enum):
    """Los modos del asistente (otra máquina de estados, como FinDeFrase).

    TECLADO --(/reposo)--> REPOSO --("Hey Jarvis")--> CONVERSACION
       ^                    ^  |                          |
       |                    |  +--(Ctrl+C)--> TECLADO     |
       +--(silencio, si se  +----(silencio)---------------+
           entró desde el teclado)
    """

    TECLADO = "teclado"  # espera a que escribas (o pulses Enter para hablar)
    REPOSO = "reposo"  # escucha en segundo plano esperando la palabra de activación
    CONVERSACION = "conversacion"  # te escucha sin pulsar nada, frase tras frase


def escuchar(
    grabadora: Grabadora,
    detector: DetectorVoz,
    transcriptor: Transcriptor,
    config_vad: VADConfig,
) -> str:
    """Escucha hasta que el usuario termina de hablar y devuelve lo que ha dicho."""
    print("🎙  Te escucho...")
    try:
        audio = grabadora.grabar_frase(detector, config_vad)
    except KeyboardInterrupt:
        print("(Escucha cancelada)")
        return ""

    if audio.size == 0:
        print("(No te he oído)")
        return ""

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


def mostrar_herramienta(nombre: str, argumentos: dict) -> None:
    """Muestra en pantalla qué herramienta ha pedido el modelo (transparencia)."""
    args = ", ".join(f"{k}={v!r}" for k, v in argumentos.items())
    print(f"[🔧 {nombre}({args})] ", end="", flush=True)


def mostrar_recuerdos(recuerdos: list[str]) -> None:
    """Muestra cuántos recuerdos se han usado para la pregunta (transparencia)."""
    print(f"[🧠 {len(recuerdos)} recuerdo{'s' if len(recuerdos) > 1 else ''}] ", end="")


def mostrar_memoria(memoria: Memoria | None) -> None:
    if memoria is None:
        print("(La memoria está desactivada en settings.toml)")
        return
    recuerdos = memoria.listar()
    if not recuerdos:
        print("(La memoria está vacía)")
        return
    print(f"Recuerdos guardados ({len(recuerdos)}):")
    for r in recuerdos:
        print(f"  [{r.id}] {r.texto}   ({r.creado:%d/%m/%Y})")
    print("Para borrar uno: /olvidar <número> · Para borrarlos todos: /olvidar todo")


def olvidar(memoria: Memoria | None, argumento: str, desde_teclado: bool) -> None:
    """El comando /olvidar: borra un recuerdo por su número, o todos."""
    if memoria is None:
        print("(La memoria está desactivada en settings.toml)")
        return
    if argumento == "todo":
        # Borrar TODO no se puede deshacer: pedimos confirmación. Por voz no
        # se permite (un error de transcripción no debe poder borrarlo todo).
        if not desde_teclado:
            print("(Por seguridad, «olvidar todo» solo se puede hacer escribiéndolo)")
            return
        if input("¿Seguro que quieres borrar TODOS los recuerdos? (s/n): ").strip().lower() != "s":
            print("(Cancelado)")
            return
        print(f"(Borrados {memoria.borrar_todo()} recuerdos)")
    elif argumento.isdigit():  # isdigit: ¿son todo cifras?
        borrado = memoria.borrar(int(argumento))
        print(f"(Recuerdo {argumento} borrado)" if borrado else f"(No existe el {argumento})")
    else:
        print("(Uso: /olvidar <número> o /olvidar todo. Mira los números con /memoria)")


def main() -> None:
    config = cargar_config()
    usar_herramientas = config.herramientas.activadas
    configurar_herramientas(config.herramientas)

    memoria: Memoria | None = None
    if config.memoria.activada:
        embebedor = Embebedor(config.memoria.modelo_embeddings)
        memoria = Memoria(config.memoria.ruta_absoluta, embebedor.documentos, embebedor.consulta)
        configurar_recuerdos(REGISTRO, memoria)

    cerebro = Cerebro(
        config.llm,
        cargar_personalidad(config.nombre),
        herramientas=REGISTRO if usar_herramientas else None,
        ciudad=config.herramientas.ciudad,
        al_usar_herramienta=mostrar_herramienta,
        memoria=memoria,
        max_recuerdos=config.memoria.max_recuerdos,
        umbral_recuerdos=config.memoria.umbral,
        al_usar_recuerdos=mostrar_recuerdos,
    )
    if usar_herramientas:
        print(f"Herramientas disponibles: {', '.join(REGISTRO.nombres())}")

    print(f"Iniciando {config.nombre} v{__version__} · cargando {config.llm.modelo}...")
    try:
        cerebro.precalentar()
        if memoria is not None:
            print(f"Cargando memoria ({len(memoria.listar())} recuerdos)...")
            memoria.buscar("hola")  # la primera búsqueda carga el modelo de embeddings
    except ConnectionError:
        print("[Error] No puedo conectar con Ollama. Ábrelo y vuelve a intentarlo.")
        return
    except ollama.ResponseError as e:
        print(f"[Error de Ollama] {e.error}")
        return

    print(f"Cargando reconocimiento de voz (whisper-{config.stt.modelo})...")
    grabadora = Grabadora(config.stt.microfono)
    detector = DetectorVoz()
    transcriptor = Transcriptor(config.stt, idioma=config.idioma)

    def oir() -> str:
        """Atajo para no repetir los 4 argumentos de escuchar() cada vez."""
        return escuchar(grabadora, detector, transcriptor, config.vad)

    print(f"Cargando palabra de activación ({config.wake_word.palabra})...")
    detector_palabra = DetectorPalabra(config.wake_word)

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

    def avisar_temporizador(aviso: str) -> None:
        """Se ejecuta en el HILO del temporizador cuando suena.

        Con voz, lo metemos en la cola del Locutor (es seguro entre hilos y,
        si estaba hablando, espera su turno en vez de cortarle). Sin voz,
        un pitido para llamar la atención.
        """
        print(f"\n⏰ {aviso}")
        if voz_activada:
            locutor.decir(aviso)
        else:
            reproducir(sonido_activacion())

    TEMPORIZADORES.al_sonar = avisar_temporizador

    print(AYUDA)
    anunciar(f"{saludo(datetime.now())}. {config.nombre} en línea.", locutor_activo())

    modo = Modo.REPOSO if config.wake_word.activada else Modo.TECLADO
    # A dónde volver cuando una conversación termina por silencio:
    # al reposo si nos despertaron con la palabra, al teclado si no.
    modo_base = modo
    avisado_reposo = False  # para no repetir el mensaje de reposo en cada vuelta

    while True:
        # ------------------------------------------------ 1. Conseguir el texto
        if modo is Modo.REPOSO:
            if not avisado_reposo:
                print(
                    f"\n💤 En reposo. Di «{config.wake_word.palabra}» para activarme "
                    "(Ctrl+C para usar el teclado)."
                )
                avisado_reposo = True
            try:
                grabadora.esperar_palabra(detector_palabra, config.wake_word.umbral)
            except KeyboardInterrupt:
                print("\n(Modo teclado)")
                modo = modo_base = Modo.TECLADO
                avisado_reposo = False
                continue
            reproducir(sonido_activacion())  # "te escucho"
            modo, modo_base = Modo.CONVERSACION, Modo.REPOSO
            continue

        desde_teclado = False  # ¿lo ha escrito (True) o lo ha dicho (False)?
        if modo is Modo.CONVERSACION:
            print()
            texto = oir()
            if not texto:  # silencio prolongado o Ctrl+C -> volvemos al modo base
                modo = modo_base
                if modo is Modo.REPOSO:
                    reproducir(sonido_reposo())  # "me retiro"
                    avisado_reposo = False
                else:
                    print("(Fin del modo conversación)")
                continue
        else:  # Modo.TECLADO
            try:
                texto = input("\nTú: ").strip()
            except (EOFError, KeyboardInterrupt):  # Ctrl+Z / Ctrl+C
                break
            desde_teclado = bool(texto)
            if not texto:  # Enter sin texto -> escuchar una frase
                texto = oir()
                if not texto:
                    continue

        # ------------------------------------------------ 2. Comando o pregunta
        # match compara el valor con cada "case" y ejecuta el primero que encaja.
        # Comando(nombre="olvidar", argumento=arg) "encaja" con cualquier Comando
        # cuyo nombre sea "olvidar", y de paso guarda su argumento en `arg`.
        # case None: no era un comando -> se lo enviamos al LLM.
        match interpretar_comando(texto):
            case Comando(nombre="salir"):
                break
            case Comando(nombre="reposo"):
                modo = modo_base = Modo.REPOSO
                avisado_reposo = False
            case Comando(nombre="conversacion"):
                modo, modo_base = Modo.CONVERSACION, Modo.TECLADO
                print(
                    "(Modo conversación: te escucho sin pulsar nada. Para salir, quédate "
                    f"callado {config.vad.espera_max_s:.0f} s, pulsa Ctrl+C o di «salir»)"
                )
            case Comando(nombre="reset"):
                cerebro.reiniciar()
                print("(Conversación olvidada)")
            case Comando(nombre="historial"):
                print(f"(Recuerdo {len(cerebro.historial)} mensajes de esta conversación)")
            case Comando(nombre="voz"):
                voz_activada = not voz_activada  # not invierte: True <-> False
                print(f"(Voz {'activada' if voz_activada else 'desactivada'})")
            case Comando(nombre="memoria"):
                mostrar_memoria(memoria)
            case Comando(nombre="olvidar", argumento=arg):
                olvidar(memoria, arg, desde_teclado)
            case None:
                responder(cerebro, texto, config.nombre, locutor_activo())

    print()
    anunciar(f"{config.nombre} desconectado. Hasta pronto.", locutor_activo())
    locutor.cerrar()
    if memoria is not None:
        memoria.cerrar()


# Este bloque solo se ejecuta si lanzas el archivo directamente,
# no cuando otro módulo lo importa.
if __name__ == "__main__":
    main()

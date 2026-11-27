"""El núcleo del asistente: TODA la lógica, sin saber nada de pantallas.

Antes, la lógica vivía mezclada con la terminal (input, print...). Ahora:

    Interfaz (terminal o HUD)                     Núcleo (este archivo)
    ─────────────────────────                     ─────────────────────
    asistente.enviar_texto("hola")  ──cola──>     hilo del núcleo: lo procesa
    asistente.escuchar()            ──cola──>     ...
    asistente.interrumpir()         ──Event──>    deja lo que esté haciendo
                                    <─eventos──   al_evento("respuesta_trozo", {...})

Las interfaces solo ENVÍAN órdenes y DIBUJAN eventos. Así la misma lógica sirve
para la terminal, el HUD o lo que venga (una app de móvil, por ejemplo). Este
principio se llama "separación de responsabilidades".

Eventos que emite (tipo -> datos):
    carga             {texto}                     progreso del arranque
    estado            {estado, modo, voz}         qué está haciendo
    nivel             {nivel}                     volumen del micrófono (0-1)
    usuario           {texto, voz}                lo que ha dicho/escrito el usuario
    respuesta_inicio  {}                          empieza una respuesta
    respuesta_trozo   {texto}                     un trozo de respuesta (streaming)
    respuesta_fin     {}                          fin de la respuesta
    mensaje           {texto}                     frase suelta del asistente (saludo...)
    herramienta       {nombre, argumentos}        ha usado una herramienta
    recuerdos         {recuerdos}                 recuerdos usados para responder
    aviso             {texto}                     ha sonado un temporizador
    info              {texto}                     mensaje del sistema ("Voz activada")
    error             {texto}                     algo ha fallado
    memoria           {recuerdos: [{id, texto, fecha}]}
    mapa              {lugar, detalle, lat, lon, zoom}   mostrar un lugar en el mapa
    interfaz          {accion}                    orden de pantalla ("cerrar_chat"...)
    agenda            {}                          el calendario o el tablero han cambiado
    conversacion_borrada {}                       se ha olvidado la conversación actual
    salir             {}                          el asistente se ha apagado
"""

import logging
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any

import ollama

from asistente.comandos import Comando, interpretar_comando
from asistente.config import Config, cargar_personalidad
from asistente.contexto import saludo
from asistente.frases import DivisorFrases
from asistente.oido import ErrorMicrofono, hay_microfono
from asistente.ordenes import interpretar_atajo, interpretar_orden_pantalla

log = logging.getLogger(__name__)

AlEvento = Callable[[str, dict[str, Any]], None]
INTERVALO_NIVEL = 0.05  # como mucho, un evento de nivel de micrófono cada 50 ms


class Modo(Enum):
    """Cómo recibe órdenes el asistente."""

    MANUAL = "manual"  # espera a que escribas o pulses "escuchar"
    REPOSO = "reposo"  # escucha en segundo plano esperando la palabra de activación
    CONVERSACION = "conversacion"  # te escucha frase tras frase sin pulsar nada


class Estado(Enum):
    """Qué está haciendo ahora mismo (lo que el HUD dibuja en el núcleo)."""

    CARGANDO = "cargando"
    INACTIVO = "inactivo"
    REPOSO = "reposo"
    ESCUCHANDO = "escuchando"
    TRANSCRIBIENDO = "transcribiendo"
    PENSANDO = "pensando"
    HABLANDO = "hablando"


class ErrorArranque(Exception):
    """No se ha podido arrancar (p. ej. Ollama no está abierto)."""


def _explicar_error_ollama(mensaje: str, config: Config) -> str:
    """Traduce los errores de Ollama más típicos a algo que se pueda solucionar."""
    if "not found" in mensaje:  # p. ej.: model "gemma4:e2b" not found, try pulling it first
        for modelo in (config.llm.modelo, config.memoria.modelo_embeddings):
            if modelo in mensaje:
                return (
                    f"Falta el modelo «{modelo}». Descárgalo escribiendo en una terminal:  "
                    f"ollama pull {modelo}   y después pulsa Reintentar."
                )
    return f"Ollama ha respondido con un error: {mensaje}"


@dataclass
class Componentes:
    """Las piezas del asistente. En los tests se sustituyen por versiones falsas."""

    cerebro: Any
    grabadora: Any
    detector_voz: Any
    transcriptor: Any
    detector_palabra: Any
    locutor: Any
    memoria: Any = None
    agenda: Any = None
    sonar: Callable[[str], None] = lambda nombre: None  # "activacion" o "reposo"


class Asistente:
    def __init__(
        self,
        config: Config,
        al_evento: AlEvento,
        componentes: Componentes | None = None,
        con_pantalla: bool = False,
    ):
        """con_pantalla: True si la interfaz es el HUD (puede abrir chat, mapa, agenda...)."""
        self.config = config
        self.con_pantalla = con_pantalla
        self._al_evento = al_evento
        self.c = componentes  # se crean en iniciar() si no nos los dan
        self._entradas: queue.Queue[tuple[str, str]] = queue.Queue()
        self._parar = threading.Event()  # apagar el asistente
        self._cancelar = threading.Event()  # interrumpir lo que esté haciendo
        self._hilo: threading.Thread | None = None
        self._ultimo_nivel = 0.0
        self.voz_activada = config.tts.activada
        self.modo = Modo.MANUAL
        self._modo_base = Modo.MANUAL  # a dónde volver al terminar una conversación
        self.estado = Estado.CARGANDO

    # ======================================================== API pública
    # Todos estos métodos se pueden llamar desde CUALQUIER hilo: solo meten
    # cosas en la cola o activan Events, que son seguros entre hilos.

    def enviar_texto(self, texto: str) -> None:
        if texto.strip():
            self._entradas.put(("texto", texto.strip()))

    def escuchar(self) -> None:
        """Escuchar una frase ahora (como pulsar Enter vacío en la terminal)."""
        self._entradas.put(("escuchar", ""))

    def interrumpir(self) -> None:
        """Deja de hablar / escuchar / responder lo que esté haciendo."""
        self._cancelar.set()
        if self.c is not None:
            self.c.locutor.callar()

    def detener(self) -> None:
        """Pide que el asistente se apague (el bucle termina en cuanto puede)."""
        self._parar.set()
        self._cancelar.set()

    @property
    def agenda(self):
        """La agenda (calendario y tablero), o None si aún no ha arrancado.

        El HUD la usa directamente desde sus hilos: es segura entre hilos (cerrojo).
        """
        return self.c.agenda if self.c is not None else None

    @property
    def activo(self) -> bool:
        return not self._parar.is_set()

    def iniciar(self) -> None:
        """Carga todos los modelos (tarda unos segundos). Lanza ErrorArranque si falla."""
        if self.c is None:
            self.c = self._crear_componentes()
        from asistente.herramientas import TEMPORIZADORES, interfaz, mapa

        # Órdenes de pantalla ("cierra el chat"): solo si hay pantalla. En la terminal
        # queda en None y la herramienta responde que no puede (en vez de fingir).
        interfaz.al_ordenar = (
            (lambda accion: self._emitir("interfaz", accion=accion)) if self.con_pantalla else None
        )

        TEMPORIZADORES.al_sonar = self._al_sonar_temporizador
        # La herramienta del mapa no sabe que existe un HUD: solo avisa al núcleo,
        # y el núcleo lo convierte en un evento para la interfaz que haya
        mapa.al_mostrar = lambda sitio: self._emitir("mapa", **sitio)
        self.modo = self._modo_base = Modo.REPOSO if self.config.wake_word.activada else Modo.MANUAL
        texto = f"{saludo(datetime.now())}. {self.config.nombre} en línea."
        self._emitir("mensaje", texto=texto)
        self._decir_y_esperar(texto)
        # Si no hay micrófono, avisamos desde el principio (y no se intenta escuchar)
        if self.modo is Modo.REPOSO and not hay_microfono(self.config.stt.microfono):
            self._sin_microfono("no se detecta ningún micrófono al arrancar")

    def ejecutar(self) -> None:
        """Bucle principal, en el hilo que lo llama (la terminal lo usa así)."""
        self._emitir_estado()
        try:
            while not self._parar.is_set():
                try:
                    self._paso()
                except ErrorMicrofono as error:
                    # Medido: antes, sin micrófono, el reposo reintentaba cada 0,5 s y
                    # llenaba el chat de errores (6 en 3 segundos). Ahora: UN aviso claro
                    # y modo teclado, que sigue funcionando.
                    self._sin_microfono(str(error))
                except Exception as error:  # un fallo no debe tumbar el asistente
                    log.exception("Error en el bucle del núcleo")
                    self._emitir("error", texto=str(error))
                    time.sleep(0.5)
        finally:
            self._apagar()

    def arrancar_en_segundo_plano(self) -> None:
        """Ejecuta el bucle en su propio hilo (el HUD lo usa así)."""
        self._hilo = threading.Thread(target=self.ejecutar, daemon=True, name="nucleo")
        self._hilo.start()

    def esperar_fin(self, maximo: float = 10) -> None:
        if self._hilo is not None:
            self._hilo.join(timeout=maximo)

    # ======================================================== Bucle
    def _paso(self) -> None:
        """Una vuelta del bucle: atender una orden, o escuchar según el modo."""
        entrada = self._tomar_entrada(esperar=self.modo is Modo.MANUAL)
        if entrada is not None:
            tipo, texto = entrada
            self._cancelar.clear()
            match tipo:
                case "escuchar":
                    if texto := self._oir():
                        self._procesar(texto, por_voz=True)
                case "texto":
                    self._procesar(texto, por_voz=False)
                case "memoria":
                    self._emitir_memoria()
                case "borrar_recuerdo":
                    self._borrar_recuerdo(int(texto))
                case "borrar_todo":
                    self._borrar_toda_la_memoria()
            return

        if self.modo is Modo.REPOSO:
            self._cambiar_estado(Estado.REPOSO)
            activado = self.c.grabadora.esperar_palabra(
                self.c.detector_palabra,
                self.config.wake_word.umbral,
                debe_parar=self._debe_parar,
                al_nivel=self._emitir_nivel,
            )
            if activado:
                self.c.sonar("activacion")  # "te escucho"
                self.modo, self._modo_base = Modo.CONVERSACION, Modo.REPOSO
            elif self._parar.is_set():
                return  # nos estamos apagando: nada que anunciar
            elif self._cancelar.is_set():  # interrumpido en reposo -> modo manual
                self._cancelar.clear()
                self._cambiar_modo(Modo.MANUAL, Modo.MANUAL, "Modo manual")
            return

        if self.modo is Modo.CONVERSACION:
            texto = self._oir()
            if texto:
                self._procesar(texto, por_voz=True)
                return
            if not self._entradas.empty():
                return  # nos han escrito algo mientras escuchábamos: se atiende arriba
            self._cancelar.clear()
            if self._modo_base is Modo.REPOSO:
                self.c.sonar("reposo")  # "me retiro"
                self._cambiar_modo(Modo.REPOSO, Modo.REPOSO)
            else:
                self._cambiar_modo(Modo.MANUAL, Modo.MANUAL, "Fin del modo conversación")

    def _sin_microfono(self, detalle: str) -> None:
        log.warning("Micrófono no disponible: %s", detalle)
        self._emitir(
            "error",
            texto="No puedo usar el micrófono (¿desconectado o lo usa otro programa?). "
            "Sigo en modo teclado: escribe tus órdenes. Cuando lo arregles, pulsa Escuchar.",
        )
        self._cambiar_modo(Modo.MANUAL, Modo.MANUAL)

    def _tomar_entrada(self, esperar: bool) -> tuple[str, str] | None:
        if not esperar:
            try:
                return self._entradas.get_nowait()
            except queue.Empty:
                return None
        # Siempre avisamos (aunque ya estuviéramos inactivos): la terminal lo usa
        # para volver a mostrar "Tú: " después de cada orden
        self.estado = Estado.INACTIVO
        self._emitir_estado()
        while not self._parar.is_set():
            try:
                return self._entradas.get(timeout=0.2)  # timeout: para poder apagarnos
            except queue.Empty:
                continue
        return None

    def _debe_parar(self) -> bool:
        """¿Hay que dejar de escuchar? (apagado, interrupción u orden nueva)."""
        return self._parar.is_set() or self._cancelar.is_set() or not self._entradas.empty()

    # ======================================================== Oír
    def _oir(self) -> str:
        self._cambiar_estado(Estado.ESCUCHANDO)
        audio = self.c.grabadora.grabar_frase(
            self.c.detector_voz,
            self.config.vad,
            debe_parar=self._debe_parar,
            al_nivel=self._emitir_nivel,
        )
        self._emitir_nivel(0.0, forzar=True)
        if audio.size == 0:
            if not self._debe_parar():
                self._emitir("info", texto="No te he oído")
            return ""

        self._cambiar_estado(Estado.TRANSCRIBIENDO)
        inicio = time.perf_counter()
        texto = self.c.transcriptor.transcribir(audio)
        if texto:
            self._emitir(
                "usuario", texto=texto, voz=True, segundos=round(time.perf_counter() - inicio, 1)
            )
        else:
            self._emitir("info", texto="No he entendido nada")
        return texto

    # ======================================================== Procesar
    def _procesar(self, texto: str, por_voz: bool) -> None:
        if not por_voz:
            self._emitir("usuario", texto=texto, voz=False)

        match interpretar_comando(texto):
            case Comando(nombre="salir"):
                self._parar.set()
            case Comando(nombre="reposo"):
                self._cambiar_modo(Modo.REPOSO, Modo.REPOSO)
            case Comando(nombre="conversacion"):
                self._cambiar_modo(
                    Modo.CONVERSACION,
                    Modo.MANUAL,
                    f"Modo conversación: te escucho sin pulsar nada. Para salir, quédate "
                    f"callado {self.config.vad.espera_max_s:.0f} s o di «salir»",
                )
            case Comando(nombre="reset"):
                self.c.cerebro.reiniciar()
                # "conversacion_borrada": el HUD también vacía su registro del chat.
                # (Ojo: la memoria a largo plazo NO se borra; eso es "olvidar todo".)
                self._emitir("conversacion_borrada")
                self._emitir("info", texto="Conversación borrada. Empezamos de cero.")
            case Comando(nombre="historial"):
                n = len(self.c.cerebro.historial)
                self._emitir("info", texto=f"Recuerdo {n} mensajes de esta conversación")
            case Comando(nombre="voz"):
                self.voz_activada = not self.voz_activada
                if not self.voz_activada:
                    self.c.locutor.callar()
                estado_voz = "activada" if self.voz_activada else "desactivada"
                self._emitir("info", texto=f"Voz {estado_voz}")
                self._emitir_estado()
            case Comando(nombre="memoria"):
                self._emitir_memoria()
            case Comando(nombre="olvidar", argumento=arg):
                self._olvidar(arg)
            case None if self.con_pantalla and (orden := interpretar_orden_pantalla(texto)):
                # Orden de pantalla ("cierra el chat"): por REGLAS, sin pasar por el
                # modelo. Al instante y sin errores (ver ordenes.py).
                self._obedecer_orden_pantalla(orden)
            case None if (atajo := interpretar_atajo(texto)) and self._herramientas():
                self._ejecutar_atajo(*atajo)
            case None:
                self._responder(texto)

    def _responder(self, texto: str) -> None:
        self._cambiar_estado(Estado.PENSANDO)
        hablar = self.voz_activada
        divisor = DivisorFrases()
        respuesta = self.c.cerebro.responder(texto)
        self._emitir("respuesta_inicio")
        try:
            for trozo in respuesta:
                if self._cancelar.is_set():
                    break
                self._cambiar_estado(Estado.HABLANDO)
                self._emitir("respuesta_trozo", texto=trozo)
                if hablar:
                    for frase in divisor.alimentar(trozo):
                        self.c.locutor.decir(frase)
            else:  # el for terminó sin break: la respuesta está completa
                if hablar and (resto := divisor.vaciar()):  # := asigna y comprueba a la vez
                    self.c.locutor.decir(resto)
                self._esperar_locutor()
        except ConnectionError:
            self._emitir("error", texto="No puedo conectar con Ollama. ¿Está abierto?")
        except ollama.ResponseError as error:
            self._emitir("error", texto=f"Error de Ollama: {error.error}")
        finally:
            # close() detiene el generador: si se cortó a medias, el cerebro
            # limpia ese turno del historial (lo vimos en la Fase 1)
            respuesta.close()
            if self._cancelar.is_set():
                self.c.locutor.callar()
                self._cancelar.clear()
                self._emitir("info", texto="Interrumpido")
            self._emitir("respuesta_fin")

    def _obedecer_orden_pantalla(self, orden: str) -> None:
        from asistente.herramientas.interfaz import CONFIRMACIONES

        self._emitir("interfaz", accion=orden)
        self._emitir("mensaje", texto=CONFIRMACIONES[orden])
        self._decir_y_esperar(CONFIRMACIONES[orden])

    def _herramientas(self):
        """El registro de herramientas del cerebro (None si están desactivadas)."""
        return getattr(self.c.cerebro, "herramientas", None)

    def _ejecutar_atajo(self, nombre: str, argumentos: dict) -> None:
        """Ejecuta una herramienta reconocida por reglas (ordenes.py), sin el modelo.

        El resultado de la herramienta ya es una frase clara ("Tarea «X» creada...")
        y es la verdad de lo que ha pasado: lo decimos tal cual.
        """
        self._emitir("respuesta_inicio")
        self._emitir("herramienta", nombre=nombre, argumentos=argumentos)
        resultado = self._herramientas().ejecutar(nombre, argumentos)
        self._emitir("respuesta_trozo", texto=resultado)
        self._emitir("respuesta_fin")
        self._decir_y_esperar(resultado)

    def _esperar_locutor(self) -> None:
        while self.c.locutor.hablando() and not self._cancelar.is_set():
            time.sleep(0.05)

    def _decir_y_esperar(self, texto: str) -> None:
        if self.voz_activada:
            self._cambiar_estado(Estado.HABLANDO)
            self.c.locutor.decir(texto)
            self._esperar_locutor()

    # ======================================================== Memoria
    # SQLite no deja usar una conexión desde un hilo distinto del que la creó.
    # Por eso las interfaces no tocan la memoria: PIDEN por la cola, y es el
    # hilo del núcleo quien ejecuta las operaciones (_emitir_memoria, _borrar...).
    def pedir_memoria(self) -> None:
        self._entradas.put(("memoria", ""))

    def pedir_borrar_recuerdo(self, id_recuerdo: int) -> None:
        self._entradas.put(("borrar_recuerdo", str(id_recuerdo)))

    def pedir_borrar_toda_la_memoria(self) -> None:
        """Solo lo llaman las interfaces DESPUÉS de pedir confirmación al usuario."""
        self._entradas.put(("borrar_todo", ""))

    def _emitir_memoria(self) -> None:
        if self.c.memoria is None:
            self._emitir("info", texto="La memoria está desactivada en settings.toml")
            return
        recuerdos = [
            {"id": r.id, "texto": r.texto, "fecha": f"{r.creado:%d/%m/%Y}"}
            for r in self.c.memoria.listar()
        ]
        self._emitir("memoria", recuerdos=recuerdos)

    def _borrar_recuerdo(self, id_recuerdo: int) -> None:
        if self.c.memoria is not None and self.c.memoria.borrar(id_recuerdo):
            self._emitir("info", texto=f"Recuerdo {id_recuerdo} borrado")
        else:
            self._emitir("info", texto=f"No existe el recuerdo {id_recuerdo}")
        self._emitir_memoria()

    def _borrar_toda_la_memoria(self) -> None:
        if self.c.memoria is not None:
            self._emitir("info", texto=f"Borrados {self.c.memoria.borrar_todo()} recuerdos")
            self._emitir_memoria()

    def _olvidar(self, argumento: str) -> None:
        if argumento.isdigit():
            self._borrar_recuerdo(int(argumento))
        elif argumento == "todo":
            # Borrarlo todo no se puede deshacer: el núcleo nunca lo hace por una
            # orden suelta (podría ser un error de transcripción). Las interfaces
            # lo ofrecen con su propia confirmación.
            self._emitir(
                "info", texto="Para borrar todos los recuerdos usa la opción de la interfaz"
            )
        else:
            self._emitir("info", texto="Uso: olvidar <número>. Mira los números con «memoria»")

    # ======================================================== Eventos
    def _emitir(self, tipo: str, **datos: Any) -> None:
        try:
            self._al_evento(tipo, datos)
        except Exception:  # un fallo al DIBUJAR no debe romper el núcleo
            log.exception("Error en el manejador de eventos (%s)", tipo)

    def _cambiar_estado(self, nuevo: Estado) -> None:
        if nuevo is not self.estado:
            self.estado = nuevo
            self._emitir_estado()

    def _emitir_estado(self) -> None:
        self._emitir(
            "estado", estado=self.estado.value, modo=self.modo.value, voz=self.voz_activada
        )

    def _cambiar_modo(self, modo: Modo, base: Modo, aviso: str | None = None) -> None:
        self.modo, self._modo_base = modo, base
        if aviso:
            self._emitir("info", texto=aviso)
        self._emitir_estado()

    def _emitir_nivel(self, nivel: float, forzar: bool = False) -> None:
        """Nivel del micrófono, limitado a ~20 eventos por segundo."""
        ahora = time.perf_counter()
        if forzar or ahora - self._ultimo_nivel >= INTERVALO_NIVEL:
            self._ultimo_nivel = ahora
            self._emitir("nivel", nivel=round(min(1.0, nivel * 8), 3))  # *8: la voz es "baja"

    def _al_sonar_temporizador(self, aviso: str) -> None:
        """Se ejecuta en el hilo del temporizador (ver herramientas/temporizadores.py)."""
        self._emitir("aviso", texto=aviso)
        if self.voz_activada:
            self.c.locutor.decir(aviso)  # la cola del Locutor es segura entre hilos
        else:
            self.c.sonar("activacion")

    # ======================================================== Arranque y apagado
    def _crear_componentes(self) -> Componentes:
        """Crea las piezas reales. Los import van aquí para que los tests no los paguen."""
        from asistente.activacion import DetectorPalabra
        from asistente.agenda import Agenda
        from asistente.cerebro import Cerebro
        from asistente.herramientas import REGISTRO, configurar_herramientas
        from asistente.herramientas.agenda import configurar_agenda
        from asistente.herramientas.recuerdos import configurar_recuerdos
        from asistente.locutor import Locutor
        from asistente.memoria import Embebedor, Memoria
        from asistente.oido import Grabadora, Transcriptor
        from asistente.sonidos import reproducir, sonido_activacion, sonido_reposo
        from asistente.vad import DetectorVoz
        from asistente.voz import Voz

        cfg = self.config
        configurar_herramientas(cfg.herramientas)
        memoria = None
        if cfg.memoria.activada:
            embebedor = Embebedor(cfg.memoria.modelo_embeddings)
            memoria = Memoria(cfg.memoria.ruta_absoluta, embebedor.documentos, embebedor.consulta)
            configurar_recuerdos(REGISTRO, memoria)

        agenda = Agenda()  # data/agenda.db
        configurar_agenda(REGISTRO, agenda, al_cambiar=lambda: self._emitir("agenda"))

        cerebro = Cerebro(
            cfg.llm,
            cargar_personalidad(cfg.nombre),
            herramientas=REGISTRO if cfg.herramientas.activadas else None,
            ciudad=cfg.herramientas.ciudad,
            al_usar_herramienta=lambda n, a: self._emitir("herramienta", nombre=n, argumentos=a),
            memoria=memoria,
            max_recuerdos=cfg.memoria.max_recuerdos,
            umbral_recuerdos=cfg.memoria.umbral,
            al_usar_recuerdos=lambda r: self._emitir("recuerdos", recuerdos=r),
        )
        self._emitir("carga", texto=f"Cargando {cfg.llm.modelo}...")
        try:
            cerebro.precalentar()
            if memoria is not None:
                self._emitir("carga", texto=f"Cargando memoria ({len(memoria.listar())})...")
                memoria.buscar("hola")  # la primera búsqueda carga el modelo de embeddings
        except ConnectionError as error:
            raise ErrorArranque(
                "No puedo conectar con Ollama. Ábrelo (busca «Ollama» en el menú Inicio) "
                "y pulsa Reintentar."
            ) from error
        except ollama.ResponseError as error:
            raise ErrorArranque(_explicar_error_ollama(error.error, cfg)) from error

        self._emitir("carga", texto=f"Cargando reconocimiento de voz (whisper-{cfg.stt.modelo})...")
        transcriptor = Transcriptor(cfg.stt, idioma=cfg.idioma)
        self._emitir("carga", texto=f"Cargando palabra de activación ({cfg.wake_word.palabra})...")
        detector_palabra = DetectorPalabra(cfg.wake_word)
        self._emitir("carga", texto=f"Cargando voz ({cfg.tts.voz})...")
        voz = Voz(cfg.tts)
        voz.precalentar()

        sonidos = {"activacion": sonido_activacion, "reposo": sonido_reposo}
        return Componentes(
            cerebro=cerebro,
            grabadora=Grabadora(cfg.stt.microfono),
            detector_voz=DetectorVoz(),
            transcriptor=transcriptor,
            detector_palabra=detector_palabra,
            locutor=Locutor(voz),
            memoria=memoria,
            agenda=agenda,
            sonar=lambda nombre: reproducir(sonidos[nombre]()),
        )

    def _apagar(self) -> None:
        if self.c is None:
            return
        self._cancelar.clear()
        texto = f"{self.config.nombre} desconectado. Hasta pronto."
        self._emitir("mensaje", texto=texto)
        self._decir_y_esperar(texto)
        self.c.locutor.cerrar()
        if self.c.memoria is not None:
            self.c.memoria.cerrar()
        if self.c.agenda is not None:
            self.c.agenda.cerrar()
        self._emitir("salir")

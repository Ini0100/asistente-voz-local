"""El "cerebro" del asistente: conversa con un LLM local a través de Ollama.

Cómo funciona una conversación con un LLM:
    El modelo NO tiene memoria. En cada petición le enviamos la conversación
    entera como una lista de mensajes, cada uno con un "rol":
        - "system":    instrucciones de personalidad (el prompt de sistema)
        - "user":      lo que dice el usuario
        - "assistant": lo que respondió el modelo antes (o las herramientas que pidió)
        - "tool":      el resultado de una herramienta que el modelo pidió
    El modelo lee todo y genera el siguiente mensaje de "assistant".
"""

import logging
import re
from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Any

import ollama

from asistente.config import LLMConfig
from asistente.contexto import contexto_actual
from asistente.herramientas.registro import RegistroHerramientas
from asistente.memoria import Memoria

log = logging.getLogger(__name__)

# Rondas máximas de herramientas por pregunta. Evita bucles infinitos si el
# modelo se empeña en pedir herramientas una y otra vez.
MAX_RONDAS = 3

# Prompt del ENRUTADOR: deliberadamente corto y sin personalidad.
# Medimos que, con la personalidad completa, gemma4:e2b solo usaba la
# herramienta del tiempo 2 de cada 12 veces ("Permítame consultarlo..." sin
# consultarlo). Con este prompt mínimo: 30 de 30 decisiones correctas.
PROMPT_ENRUTADOR = (
    "Eres un asistente. Si la petición necesita datos reales que una herramienta "
    "puede dar, llama a la herramienta. Si no, responde normalmente."
)
TEMPERATURA_ENRUTADOR = 0.2  # decidir debe ser predecible, no creativo

# Última defensa contra "acciones fingidas": si no se ha ejecutado ninguna
# herramienta y la respuesta afirma haber hecho algo, se añade esta corrección.
AFIRMA_ACCION = re.compile(
    r"\bhe (olvidado|borrado|eliminado|abierto|puesto|programado|guardado|anotado|"
    r"apuntado|subido|bajado|silenciado|cancelado|ajustado)\b",
    re.IGNORECASE,
)
CORRECCION = " Corrección: en realidad no he podido realizar esa acción. ¿Puedes repetírmelo?"

AvisoHerramienta = Callable[[str, dict], None]


class Cerebro:
    """Mantiene el historial de la conversación y genera respuestas."""

    def __init__(
        self,
        config: LLMConfig,
        prompt_sistema: str,
        cliente=None,
        reloj: Callable[[], datetime] = datetime.now,
        herramientas: RegistroHerramientas | None = None,
        ciudad: str | None = None,
        al_usar_herramienta: AvisoHerramienta | None = None,
        memoria: Memoria | None = None,
        max_recuerdos: int = 3,
        umbral_recuerdos: float = 0.2,
        al_usar_recuerdos: Callable[[list[str]], None] | None = None,
    ):
        self.config = config
        self.prompt_sistema = prompt_sistema
        # "Inyección de dependencias": si no nos pasan un cliente, creamos el real.
        # En los tests le pasaremos uno falso para no necesitar Ollama.
        self.cliente = cliente if cliente is not None else ollama.Client()
        # Lo mismo con el reloj: guardamos la FUNCIÓN (sin paréntesis), no la hora.
        # En los tests pasaremos un reloj que siempre da la misma hora.
        self.reloj = reloj
        self.herramientas = herramientas
        self.ciudad = ciudad
        # Función opcional a la que avisamos cuando se usa una herramienta
        # (main la usa para mostrar "🔧 obtener_tiempo(...)" en pantalla)
        self.al_usar_herramienta = al_usar_herramienta
        self.memoria = memoria
        self.max_recuerdos = max_recuerdos
        self.umbral_recuerdos = umbral_recuerdos
        self.al_usar_recuerdos = al_usar_recuerdos
        self._recuerdos: list[str] = []  # los relevantes para la pregunta actual
        self._acciones: list[str] | None = None  # herramientas usadas en el turno actual
        self.historial: list[dict[str, Any]] = []

    def responder(self, texto: str) -> Iterator[str]:
        """Envía el texto al modelo y va devolviendo la respuesta a trozos.

        Es un *generador* (usa `yield`): en lugar de esperar a tener la respuesta
        completa, entrega cada trozo en cuanto llega.

        Con herramientas, cada pregunta pasa por DOS papeles del mismo modelo:
            1. ENRUTADOR (sin personalidad): ¿hace falta una herramienta?
               Si sí, la ejecutamos y volvemos a preguntarle (puede pedir otra).
            2. REDACTOR (con personalidad): escribe la respuesta final, ya con
               los resultados de las herramientas en el historial.
        Separar "decidir" de "redactar" es mucho más fiable con modelos pequeños.
        """
        inicio_turno = len(self.historial)
        self.historial.append({"role": "user", "content": texto})
        # RAG: buscamos UNA vez por pregunta los recuerdos relacionados con ella
        self._recuerdos = self._buscar_recuerdos(texto)
        # Herramientas ejecutadas en ESTE turno (None = el asistente no tiene herramientas)
        self._acciones = [] if self.herramientas is not None else None

        try:
            # ---- 1. Enrutador: ejecutar las herramientas que hagan falta
            if self.herramientas is not None:
                for _ in range(MAX_RONDAS - 1):
                    llamadas = self._decidir_herramientas(inicio_turno)
                    if not llamadas:
                        break
                    self.historial.append(
                        {"role": "assistant", "content": "", "tool_calls": llamadas}
                    )
                    for llamada in llamadas:
                        self.historial.append(self._ejecutar(llamada["function"]))
                        self._acciones.append(llamada["function"]["name"])

            # ---- 2. Redactor: la respuesta final, con personalidad y en streaming
            trozos: list[str] = []
            respuesta = self.cliente.chat(
                model=self.config.modelo,
                messages=self._mensajes(),
                tools=None,  # aquí ya no se piden herramientas: solo se habla
                stream=True,  # recibir la respuesta token a token
                think=self.config.pensar,
                options={"temperature": self.config.temperatura},
                keep_alive=self.config.mantener_cargado,
            )
            for parte in respuesta:
                trozo = parte["message"]["content"]
                if trozo:
                    trozos.append(trozo)
                    yield trozo

            # ---- 3. Verificación en el código (no depende del modelo)
            if self._acciones == [] and AFIRMA_ACCION.search("".join(trozos)):
                trozos.append(CORRECCION)
                yield CORRECCION
            self.historial.append({"role": "assistant", "content": "".join(trozos)})
        except BaseException:
            # Si algo falla (o el usuario interrumpe con Ctrl+C), borramos TODO lo
            # que se añadió en este turno (pregunta, peticiones, resultados), para
            # no dejar la conversación a medias. BaseException cubre también
            # GeneratorExit y KeyboardInterrupt. Luego relanzamos el error.
            del self.historial[inicio_turno:]
            raise

        self._recortar_historial()

    def precalentar(self) -> None:
        """Carga el modelo en memoria antes de la primera pregunta.

        Cargar el modelo tarda varios segundos. Enviando una petición sin
        mensajes, Ollama lo carga sin generar nada, y así la primera respuesta
        real es igual de rápida que las demás.
        """
        self.cliente.chat(
            model=self.config.modelo, messages=[], keep_alive=self.config.mantener_cargado
        )

    def reiniciar(self) -> None:
        """Olvida la conversación (el prompt de sistema se mantiene)."""
        self.historial.clear()

    def decidir_herramientas(self, texto: str) -> list[dict]:
        """Solo la decisión del enrutador para una pregunta suelta, SIN ejecutar nada.

        Sirve para evaluar el enrutador (evaluacion/banco_herramientas.py) sin
        abrir programas ni tocar el volumen de verdad.
        """
        guardado = self.historial
        self.historial = [{"role": "user", "content": texto}]
        try:
            return self._decidir_herramientas(inicio_turno=0)
        finally:
            self.historial = guardado  # finally: se restaura pase lo que pase

    def _ventana_enrutador(self, inicio_turno: int) -> list[dict[str, Any]]:
        """Lo que ve el enrutador: el último intercambio anterior + el turno actual.

        Medido en la Fase 7 (16 preguntas de seguimiento y de memoria):
            historial completo:     12/16  ("¿qué sabes de mí?" -> responde sin herramienta)
            último intercambio:     16/16
            sin historial:           8/16  ("¿y mañana?" -> no sabe de qué se hablaba)
        Medido después, contando la lista EXACTA de herramientas (24 casos):
            último intercambio:     19/24  <- el mejor
            solo pregunta anterior: 12/24  (¡REPITE la acción anterior! duplicaba tareas,
                                            y hasta "Gracias" ejecutaba herramientas)
            sin historial:          16/24
        Su punto débil ("Cierra el chat" -> "Abre el chat") lo resuelven las reglas de
        ordenes.py, que se aplican antes de llegar aquí.
        """
        anteriores = [
            m
            for m in self.historial[:inicio_turno]
            if m["role"] in ("user", "assistant") and m.get("content")  # sin peticiones ni "tool"
        ]
        # El turno actual va entero: la pregunta y, si ya ha usado alguna herramienta,
        # sus resultados (para que pueda encadenar otra si hace falta)
        return anteriores[-2:] + self.historial[inicio_turno:]

    def _decidir_herramientas(self, inicio_turno: int) -> list[dict]:
        """Pregunta al modelo (sin personalidad) si necesita herramientas.

        Truco de velocidad: las peticiones de herramienta llegan en el PRIMER
        trozo. Si en cambio empieza a escribir texto, es que no necesita
        ninguna: cortamos en ese instante y no esperamos a que termine.
        """
        mensajes = [
            {"role": "system", "content": f"{PROMPT_ENRUTADOR}\n\n{self._contexto()}"},
            *self._ventana_enrutador(inicio_turno),
        ]
        respuesta = self.cliente.chat(
            model=self.config.modelo,
            messages=mensajes,
            tools=self.herramientas.esquemas(),
            stream=True,
            think=False,
            options={"temperature": TEMPERATURA_ENRUTADOR},
            keep_alive=self.config.mantener_cargado,
        )
        llamadas: list[dict] = []
        try:
            for parte in respuesta:
                for llamada in parte["message"].get("tool_calls") or []:
                    llamadas.append(
                        {
                            "function": {
                                "name": llamada["function"]["name"],
                                "arguments": dict(llamada["function"]["arguments"] or {}),
                            }
                        }
                    )
                if llamadas or parte["message"]["content"]:
                    break  # ya sabemos la respuesta: herramientas, o texto (= ninguna)
        finally:
            # Cerrar el generador corta la conexión: Ollama deja de generar
            if hasattr(respuesta, "close"):
                respuesta.close()
        return llamadas

    def _ejecutar(self, funcion: dict) -> dict:
        """Ejecuta una herramienta pedida y devuelve el mensaje "tool" con el resultado."""
        nombre, argumentos = funcion["name"], funcion["arguments"]
        if self.al_usar_herramienta:
            self.al_usar_herramienta(nombre, argumentos)
        resultado = self.herramientas.ejecutar(nombre, argumentos)
        return {"role": "tool", "content": resultado, "tool_name": nombre}

    def _mensajes(self) -> list[dict[str, Any]]:
        """Construye la lista completa que se envía al modelo.

        El prompt de sistema se reconstruye en CADA petición para que la hora
        esté siempre actualizada.
        """
        # Solo el REDACTOR recibe los recuerdos: el enrutador sigue con su prompt
        # mínimo (medido en la Fase 6: añadirle cosas empeora sus decisiones).
        contexto = contexto_actual(
            self.reloj(),
            ciudad=self.ciudad,
            recuerdos=self._recuerdos,
            acciones=self._acciones,
        )
        sistema = f"{self.prompt_sistema}\n\n{contexto}"
        return [{"role": "system", "content": sistema}, *self.historial]

    def _contexto(self) -> str:
        return contexto_actual(self.reloj(), ciudad=self.ciudad)

    def _buscar_recuerdos(self, texto: str) -> list[str]:
        """Los recuerdos relevantes para esta pregunta ([] si no hay memoria o falla)."""
        if self.memoria is None:
            return []
        try:
            resultados = self.memoria.buscar(
                texto, maximo=self.max_recuerdos, umbral=self.umbral_recuerdos
            )
        except Exception as error:
            # Si falla la memoria (p. ej. el modelo de embeddings), el asistente
            # sigue funcionando sin recuerdos en lugar de romperse.
            log.warning("No he podido consultar la memoria: %s", error)
            return []
        recuerdos = [r.recuerdo.texto for r in resultados]
        if recuerdos and self.al_usar_recuerdos:
            self.al_usar_recuerdos(recuerdos)
        return recuerdos

    def _recortar_historial(self) -> None:
        """Borra los mensajes más antiguos si superamos el máximo.

        Los modelos tienen una "ventana de contexto" limitada (los tokens que
        pueden leer de golpe). Cuanto más larga la conversación, más lento y
        más memoria. Por eso solo guardamos los últimos N mensajes.

        Con herramientas, un turno ya no son siempre 2 mensajes (puede ser
        user, assistant+petición, tool, assistant). Por eso cortamos siempre
        justo antes de un mensaje "user": nunca dejamos un turno a medias.
        """
        while len(self.historial) > self.config.max_mensajes_historial:
            del self.historial[0]
            while self.historial and self.historial[0]["role"] != "user":
                del self.historial[0]

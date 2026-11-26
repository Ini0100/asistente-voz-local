"""El "cerebro" del asistente: conversa con un LLM local a través de Ollama.

Cómo funciona una conversación con un LLM:
    El modelo NO tiene memoria. En cada petición le enviamos la conversación
    entera como una lista de mensajes, cada uno con un "rol":
        - "system":    instrucciones de personalidad (el prompt de sistema)
        - "user":      lo que dice el usuario
        - "assistant": lo que respondió el modelo antes
    El modelo lee todo y genera el siguiente mensaje de "assistant".
"""

from collections.abc import Callable, Iterator
from datetime import datetime

import ollama

from asistente.config import LLMConfig
from asistente.contexto import contexto_actual


class Cerebro:
    """Mantiene el historial de la conversación y genera respuestas."""

    def __init__(
        self,
        config: LLMConfig,
        prompt_sistema: str,
        cliente=None,
        reloj: Callable[[], datetime] = datetime.now,
    ):
        self.config = config
        self.prompt_sistema = prompt_sistema
        # "Inyección de dependencias": si no nos pasan un cliente, creamos el real.
        # En los tests le pasaremos uno falso para no necesitar Ollama.
        self.cliente = cliente if cliente is not None else ollama.Client()
        # Lo mismo con el reloj: guardamos la FUNCIÓN (sin paréntesis), no la hora.
        # En los tests pasaremos un reloj que siempre da la misma hora.
        self.reloj = reloj
        self.historial: list[dict[str, str]] = []

    def responder(self, texto: str) -> Iterator[str]:
        """Envía el texto al modelo y va devolviendo la respuesta a trozos.

        Es un *generador* (usa `yield`): en lugar de esperar a tener la respuesta
        completa, entrega cada trozo en cuanto llega. Así el usuario empieza a leer
        (y en la Fase 4, a oír) la respuesta mucho antes.
        """
        self.historial.append({"role": "user", "content": texto})

        trozos: list[str] = []
        try:
            respuesta = self.cliente.chat(
                model=self.config.modelo,
                messages=self._mensajes(),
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
        except BaseException:
            # Si algo falla (o el usuario interrumpe con Ctrl+C), quitamos la
            # pregunta del historial para no dejar un mensaje "user" sin respuesta.
            # BaseException (y no Exception) para cubrir también GeneratorExit y
            # KeyboardInterrupt. Luego relanzamos el error con `raise`.
            self.historial.pop()
            raise

        self.historial.append({"role": "assistant", "content": "".join(trozos)})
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

    def _mensajes(self) -> list[dict[str, str]]:
        """Construye la lista completa que se envía al modelo.

        El prompt de sistema se reconstruye en CADA petición para que la hora
        esté siempre actualizada.
        """
        sistema = f"{self.prompt_sistema}\n\n{contexto_actual(self.reloj())}"
        return [{"role": "system", "content": sistema}, *self.historial]

    def _recortar_historial(self) -> None:
        """Borra los mensajes más antiguos si superamos el máximo.

        Los modelos tienen una "ventana de contexto" limitada (los tokens que
        pueden leer de golpe). Cuanto más larga la conversación, más lento y
        más memoria. Por eso solo guardamos los últimos N mensajes.
        """
        exceso = len(self.historial) - self.config.max_mensajes_historial
        if exceso > 0:
            exceso += exceso % 2  # borrar por parejas (pregunta + respuesta)
            del self.historial[:exceso]

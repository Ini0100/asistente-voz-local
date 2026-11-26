"""Tests del cerebro usando un cliente FALSO (un "mock").

Así los tests no necesitan Ollama, son instantáneos y siempre dan el mismo
resultado. Comprobamos NUESTRA lógica (historial, recorte, errores),
no la calidad del modelo.
"""

from datetime import datetime

import pytest

from asistente.cerebro import Cerebro
from asistente.config import LLMConfig

CONFIG = LLMConfig(
    modelo="falso",
    temperatura=0.0,
    max_mensajes_historial=4,
    pensar=False,
    mantener_cargado="5m",
)


class ClienteFalso:
    """Imita a ollama.Client: devuelve una respuesta fija partida en trozos."""

    def __init__(self, trozos=("Hola", ", ", "señor."), error=None):
        self.trozos = trozos
        self.error = error
        self.llamadas = []  # guardamos lo que nos envían para poder revisarlo

    def chat(self, **kwargs):
        self.llamadas.append(kwargs)
        if self.error:
            raise self.error
        # Imitamos el formato de Ollama: {"message": {"content": "..."}}
        return ({"message": {"content": t}} for t in self.trozos)


def test_responde_por_trozos_y_guarda_historial():
    cerebro = Cerebro(CONFIG, "Eres un test.", cliente=ClienteFalso())

    trozos = list(cerebro.responder("Hola"))

    assert trozos == ["Hola", ", ", "señor."]
    assert cerebro.historial == [
        {"role": "user", "content": "Hola"},
        {"role": "assistant", "content": "Hola, señor."},
    ]


def reloj_fijo() -> datetime:
    """Un reloj "congelado": siempre devuelve el mismo momento.

    Con el reloj real, el resultado cambiaría cada minuto y el test no podría
    comprobar el texto exacto. Esto es otro ejemplo de inyección de dependencias.
    """
    return datetime(2026, 11, 25, 17, 42)


def test_envia_prompt_de_sistema_primero():
    cliente = ClienteFalso()
    cerebro = Cerebro(CONFIG, "Eres un test.", cliente=cliente, reloj=reloj_fijo)

    list(cerebro.responder("Hola"))

    mensajes = cliente.llamadas[0]["messages"]
    assert mensajes[0]["role"] == "system"
    assert mensajes[0]["content"].startswith("Eres un test.")
    assert mensajes[-1] == {"role": "user", "content": "Hola"}


def test_prompt_de_sistema_incluye_fecha_y_hora():
    cliente = ClienteFalso()
    cerebro = Cerebro(CONFIG, "Eres un test.", cliente=cliente, reloj=reloj_fijo)

    list(cerebro.responder("¿Qué hora es?"))

    sistema = cliente.llamadas[0]["messages"][0]["content"]
    assert "miércoles 25 de noviembre de 2026, 17:42" in sistema


def test_recorta_historial_antiguo():
    cerebro = Cerebro(CONFIG, "Eres un test.", cliente=ClienteFalso())

    for i in range(5):  # 5 turnos = 10 mensajes, el máximo es 4
        list(cerebro.responder(f"pregunta {i}"))

    assert len(cerebro.historial) == 4
    assert cerebro.historial[0] == {"role": "user", "content": "pregunta 3"}


def test_error_no_deja_basura_en_historial():
    cerebro = Cerebro(CONFIG, "x", cliente=ClienteFalso(error=ConnectionError("sin Ollama")))

    with pytest.raises(ConnectionError):
        list(cerebro.responder("Hola"))

    assert cerebro.historial == []


def test_precalentar_no_toca_historial():
    cliente = ClienteFalso()
    cerebro = Cerebro(CONFIG, "x", cliente=cliente)

    cerebro.precalentar()

    assert cliente.llamadas[0]["messages"] == []
    assert cerebro.historial == []


def test_reiniciar_olvida_conversacion():
    cerebro = Cerebro(CONFIG, "x", cliente=ClienteFalso())
    list(cerebro.responder("Hola"))

    cerebro.reiniciar()

    assert cerebro.historial == []


def test_envia_la_temperatura_configurada():
    # PREPARAR
    cliente = ClienteFalso()
    cerebro = Cerebro(CONFIG, "x", cliente=cliente)

    # ACTUAR
    list(cerebro.responder("Temperatura"))

    # COMPROBAR
    opciones = cliente.llamadas[0]["options"]
    assert opciones["temperature"] == 0.0

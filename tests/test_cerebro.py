"""Tests del cerebro usando un cliente FALSO (un "mock").

Así los tests no necesitan Ollama, son instantáneos y siempre dan el mismo
resultado. Comprobamos NUESTRA lógica (historial, recorte, errores),
no la calidad del modelo.
"""

from datetime import datetime
from types import SimpleNamespace

import pytest

from asistente.cerebro import CORRECCION, MAX_RONDAS, PROMPT_ENRUTADOR, Cerebro
from asistente.config import LLMConfig
from asistente.herramientas.registro import Parametro, RegistroHerramientas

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


# ------------------------------------------------------------------ Memoria (RAG)
class MemoriaFalsa:
    """Imita a Memoria.buscar(): devuelve siempre los mismos recuerdos."""

    def __init__(self, textos=(), error=None):
        self.textos = textos
        self.error = error
        self.busquedas = []

    def buscar(self, consulta, maximo, umbral):
        self.busquedas.append((consulta, maximo, umbral))
        if self.error:
            raise self.error
        return [
            SimpleNamespace(recuerdo=SimpleNamespace(texto=t), similitud=0.5) for t in self.textos
        ]


def test_los_recuerdos_llegan_al_redactor():
    cliente = ClienteFalso()
    memoria = MemoriaFalsa(["El usuario es alérgico a los frutos secos"])
    avisos = []
    cerebro = Cerebro(
        CONFIG,
        "x",
        cliente=cliente,
        memoria=memoria,
        max_recuerdos=2,
        umbral_recuerdos=0.3,
        al_usar_recuerdos=avisos.append,
    )

    list(cerebro.responder("¿Qué ceno?"))

    sistema = cliente.llamadas[0]["messages"][0]["content"]
    assert "- El usuario es alérgico a los frutos secos" in sistema
    assert memoria.busquedas == [("¿Qué ceno?", 2, 0.3)]
    assert avisos == [["El usuario es alérgico a los frutos secos"]]


def test_el_enrutador_no_recibe_recuerdos():
    cliente = ClienteGuion(["texto"], ["Respuesta."])
    cerebro = Cerebro(
        CONFIG,
        "x",
        cliente=cliente,
        herramientas=registro_de_prueba(),
        memoria=MemoriaFalsa(["Un recuerdo secreto"]),
    )

    list(cerebro.responder("Hola"))

    assert "Un recuerdo secreto" not in cliente.llamadas[0]["messages"][0]["content"]
    assert "Un recuerdo secreto" in cliente.llamadas[1]["messages"][0]["content"]


def test_si_falla_la_memoria_responde_igualmente():
    cliente = ClienteFalso()
    cerebro = Cerebro(CONFIG, "x", cliente=cliente, memoria=MemoriaFalsa(error=OSError("roto")))

    assert "".join(cerebro.responder("Hola")) == "Hola, señor."


# ------------------------------------------------------------------ Herramientas
class ClienteGuion:
    """Cliente falso que sigue un guion: cada llamada a chat() usa el siguiente paso.

    Cada paso es una lista de trozos. Un trozo puede ser texto ("Hola") o una
    petición de herramienta (un diccionario con "tool": nombre y "args").
    """

    def __init__(self, *pasos):
        self.pasos = list(pasos)
        self.llamadas = []

    def chat(self, **kwargs):
        # Guardamos una COPIA de los mensajes: la lista original cambia después
        self.llamadas.append({**kwargs, "messages": list(kwargs["messages"])})
        paso = self.pasos.pop(0)
        for trozo in paso:
            if isinstance(trozo, str):
                yield {"message": {"content": trozo}}
            else:
                llamada = {"function": {"name": trozo["tool"], "arguments": trozo["args"]}}
                yield {"message": {"content": "", "tool_calls": [llamada]}}


def registro_de_prueba():
    registro = RegistroHerramientas()

    @registro.herramienta(
        "Suma dos números.", a=Parametro("integer", "a"), b=Parametro("integer", "b")
    )
    def sumar(a: int, b: int) -> str:
        return str(a + b)

    return registro


SUMAR = {"tool": "sumar", "args": {"a": 2, "b": 3}}


def test_usa_una_herramienta_y_responde_con_el_resultado():
    cliente = ClienteGuion(
        [SUMAR],  # 1ª llamada (enrutador): pide la herramienta
        ["Ya lo ", "sé"],  # 2ª llamada (enrutador): escribe texto = no pide más
        ["Son ", "cinco."],  # 3ª llamada (redactor): la respuesta final
    )
    avisos = []
    cerebro = Cerebro(
        CONFIG,
        "x",
        cliente=cliente,
        herramientas=registro_de_prueba(),
        al_usar_herramienta=lambda nombre, args: avisos.append((nombre, args)),
    )

    texto = "".join(cerebro.responder("¿Cuánto es 2 más 3?"))

    assert texto == "Son cinco."  # el texto del enrutador NO llega al usuario
    assert avisos == [("sumar", {"a": 2, "b": 3})]
    # El redactor recibe el resultado de la herramienta y NO recibe herramientas
    redactor = cliente.llamadas[2]
    assert redactor["messages"][-1] == {"role": "tool", "content": "5", "tool_name": "sumar"}
    assert redactor["tools"] is None
    assert [m["role"] for m in cerebro.historial] == ["user", "assistant", "tool", "assistant"]


def test_enrutador_sin_personalidad_y_redactor_con_ella():
    cliente = ClienteGuion(["Hola"], ["¡Buenas!"])  # enrutador: texto; redactor: respuesta
    cerebro = Cerebro(
        CONFIG, "Eres un mayordomo.", cliente=cliente, herramientas=registro_de_prueba()
    )

    assert "".join(cerebro.responder("Hola")) == "¡Buenas!"

    sistema_enrutador = cliente.llamadas[0]["messages"][0]["content"]
    sistema_redactor = cliente.llamadas[1]["messages"][0]["content"]
    assert "mayordomo" not in sistema_enrutador
    assert sistema_enrutador.startswith(PROMPT_ENRUTADOR)
    assert sistema_redactor.startswith("Eres un mayordomo.")
    assert cliente.llamadas[0]["tools"]  # el enrutador sí ve las herramientas


def test_enrutador_corta_en_cuanto_empieza_a_escribir():
    """Si el enrutador escribe texto, no esperamos al resto: cortamos el stream."""
    leidos = []

    class ClienteContador(ClienteGuion):
        def chat(self, **kwargs):
            for parte in super().chat(**kwargs):
                leidos.append(parte)
                yield parte

    cliente = ClienteContador(["Uno", "dos", "tres", "cuatro"], ["Fin."])
    cerebro = Cerebro(CONFIG, "x", cliente=cliente, herramientas=registro_de_prueba())

    list(cerebro.responder("Hola"))

    assert len(leidos) == 2  # 1 trozo del enrutador (cortado) + 1 del redactor


def test_corrige_acciones_fingidas():
    """Sin herramientas ejecutadas, "he abierto..." se corrige en el código."""
    cliente = ClienteGuion(["texto"], ["Por supuesto, he abierto la calculadora."])
    cerebro = Cerebro(CONFIG, "x", cliente=cliente, herramientas=registro_de_prueba())

    texto = "".join(cerebro.responder("Abre la calculadora"))

    assert texto.endswith(CORRECCION)
    sistema_redactor = cliente.llamadas[1]["messages"][0]["content"]
    assert "Acciones ejecutadas en este turno: NINGUNA" in sistema_redactor


def test_no_corrige_si_la_accion_se_hizo_de_verdad():
    cliente = ClienteGuion([SUMAR], ["no"], ["He anotado el resultado: cinco."])
    cerebro = Cerebro(CONFIG, "x", cliente=cliente, herramientas=registro_de_prueba())

    texto = "".join(cerebro.responder("Suma y apúntalo"))

    assert CORRECCION not in texto
    assert (
        "Acciones ejecutadas en este turno: sumar." in cliente.llamadas[2]["messages"][0]["content"]
    )


def test_enrutador_ve_solo_el_ultimo_intercambio():
    """Pregunta Y respuesta anteriores. Medido: con solo la pregunta anterior, el
    enrutador REPETÍA la acción anterior (duplicaba tareas)."""
    pasos = [["a"], ["Uno."], ["b"], ["Dos."], ["c"], ["Tres."]]
    cliente = ClienteGuion(*pasos)
    cerebro = Cerebro(CONFIG, "x", cliente=cliente, herramientas=registro_de_prueba())

    for pregunta in ["primera", "segunda", "tercera"]:
        list(cerebro.responder(pregunta))

    enrutador_tercera = cliente.llamadas[4]["messages"][1:]  # sin el mensaje de sistema
    assert [m["content"] for m in enrutador_tercera] == ["segunda", "Dos.", "tercera"]


def test_sin_herramientas_no_se_envian_esquemas():
    cliente = ClienteFalso()
    cerebro = Cerebro(CONFIG, "x", cliente=cliente)

    list(cerebro.responder("Hola"))

    assert cliente.llamadas[0]["tools"] is None


def test_limita_las_rondas_de_herramientas():
    """Si el enrutador pide herramientas sin parar, se le corta y se pasa a redactar."""
    cliente = ClienteGuion([SUMAR], [SUMAR], ["Vale, ya paro."])
    cerebro = Cerebro(CONFIG, "x", cliente=cliente, herramientas=registro_de_prueba())

    texto = "".join(cerebro.responder("Suma sin parar"))

    assert texto == "Vale, ya paro."
    assert len(cliente.llamadas) == MAX_RONDAS  # 2 del enrutador + 1 del redactor
    assert cliente.llamadas[-1]["tools"] is None


def test_recorte_no_deja_turnos_a_medias():
    """Tras recortar, el historial siempre empieza por una pregunta del usuario."""
    pasos = []
    for _ in range(3):  # 3 turnos con herramienta = 12 mensajes (máximo: 4)
        pasos += [[SUMAR], ["no"], ["Cinco."]]
    cerebro = Cerebro(CONFIG, "x", cliente=ClienteGuion(*pasos), herramientas=registro_de_prueba())

    for i in range(3):
        list(cerebro.responder(f"pregunta {i}"))

    assert len(cerebro.historial) <= 4
    assert cerebro.historial[0] == {"role": "user", "content": "pregunta 2"}

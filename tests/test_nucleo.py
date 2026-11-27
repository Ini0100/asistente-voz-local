"""Tests del núcleo con TODOS los componentes falsos.

Gracias a la separación núcleo / interfaz, podemos probar la lógica completa
(modos, comandos, interrupciones, eventos) sin micrófono, altavoces ni Ollama.
Llamamos a _paso() a mano: una vuelta del bucle cada vez, sin hilos.
"""

import threading
from dataclasses import replace
from datetime import datetime
from types import SimpleNamespace

import numpy as np
import pytest

from asistente.config import cargar_config
from asistente.nucleo import Asistente, Componentes, Estado, Modo

AUDIO = np.ones(16_000, dtype=np.float32)  # "un segundo de voz"
SILENCIO = np.zeros(0, dtype=np.float32)  # lo que devuelve la grabadora si nadie habla


class CerebroFalso:
    def __init__(self, trozos=("Hola", ", señor. ", "¿Algo más?")):
        self.trozos = trozos
        self.historial = []
        self.preguntas = []
        self.cerrado = False

    def responder(self, texto):
        self.preguntas.append(texto)
        try:
            yield from self.trozos  # yield from: entrega uno a uno los de otra secuencia
        except GeneratorExit:
            self.cerrado = True
            raise

    def reiniciar(self):
        self.historial.clear()


class GrabadoraFalsa:
    def __init__(self, frases=(), palabras=()):
        self.frases = list(frases)
        self.palabras = list(palabras)

    def grabar_frase(self, detector, config, debe_parar, al_nivel):
        al_nivel(0.05)
        return self.frases.pop(0) if self.frases else SILENCIO

    def esperar_palabra(self, detector, umbral, debe_parar, al_nivel):
        return self.palabras.pop(0) if self.palabras else False


class LocutorFalso:
    def __init__(self):
        self.dichas = []
        self.calladas = 0

    def decir(self, frase):
        self.dichas.append(frase)

    def hablando(self):
        return False

    def callar(self):
        self.calladas += 1

    def cerrar(self):
        pass


class MemoriaFalsa:
    def __init__(self):
        self.recuerdos = {1: "Le gusta el té", 2: "Su perro se llama Toby"}

    def listar(self):
        fecha = datetime(2026, 11, 27)
        return [SimpleNamespace(id=i, texto=t, creado=fecha) for i, t in self.recuerdos.items()]

    def borrar(self, id_):
        return self.recuerdos.pop(id_, None) is not None

    def borrar_todo(self):
        n = len(self.recuerdos)
        self.recuerdos.clear()
        return n

    def cerrar(self):
        pass


@pytest.fixture
def crear():
    """Fábrica de asistentes de prueba. Devuelve (asistente, eventos, componentes)."""

    def _crear(voz=True, frases=(), textos=(), palabras=(), cerebro=None):
        config = cargar_config()
        config = replace(config, tts=replace(config.tts, activada=voz))
        transcripciones = list(textos)
        sonidos = []
        componentes = Componentes(
            cerebro=cerebro or CerebroFalso(),
            grabadora=GrabadoraFalsa(frases, palabras),
            detector_voz=None,
            transcriptor=SimpleNamespace(transcribir=lambda audio: transcripciones.pop(0)),
            detector_palabra=None,
            locutor=LocutorFalso(),
            memoria=MemoriaFalsa(),
            sonar=sonidos.append,
        )
        eventos = []
        asistente = Asistente(config, lambda t, d: eventos.append((t, d)), componentes)
        asistente.sonidos = sonidos
        return asistente, eventos, componentes

    return _crear


def tipos(eventos):
    return [t for t, _ in eventos]


def test_texto_escrito_produce_respuesta_y_voz(crear):
    asistente, eventos, c = crear()

    asistente.enviar_texto("Hola")
    asistente._paso()

    assert ("usuario", {"texto": "Hola", "voz": False}) in eventos
    trozos = [d["texto"] for t, d in eventos if t == "respuesta_trozo"]
    assert "".join(trozos) == "Hola, señor. ¿Algo más?"
    assert c.locutor.dichas == ["Hola, señor.", "¿Algo más?"]  # dividido en frases
    assert tipos(eventos)[-1] == "respuesta_fin"


def test_sin_voz_no_habla(crear):
    asistente, _, c = crear(voz=False)

    asistente.enviar_texto("Hola")
    asistente._paso()

    assert c.locutor.dichas == []


def test_escuchar_transcribe_y_responde(crear):
    asistente, eventos, c = crear(frases=[AUDIO], textos=["¿Qué tal?"])

    asistente.escuchar()
    asistente._paso()

    assert c.cerebro.preguntas == ["¿Qué tal?"]
    usuario = next(d for t, d in eventos if t == "usuario")
    assert usuario["voz"] is True
    assert any(t == "nivel" for t, _ in eventos)  # el HUD recibe el volumen del micro


def test_comando_voz_alterna_y_avisa(crear):
    asistente, eventos, _ = crear(voz=True)

    asistente.enviar_texto("/voz")
    asistente._paso()

    assert asistente.voz_activada is False
    assert ("info", {"texto": "Voz desactivada"}) in eventos


def test_comando_salir_detiene(crear):
    asistente, _, _ = crear()

    asistente.enviar_texto("salir")
    asistente._paso()

    assert not asistente.activo


def test_reposo_se_activa_con_la_palabra(crear):
    asistente, _, _ = crear(palabras=[True])
    asistente.modo = Modo.REPOSO

    asistente._paso()

    assert asistente.modo is Modo.CONVERSACION
    assert asistente.sonidos == ["activacion"]


def test_conversacion_vuelve_al_reposo_con_silencio(crear):
    asistente, _, _ = crear(frases=[SILENCIO])
    asistente.modo, asistente._modo_base = Modo.CONVERSACION, Modo.REPOSO

    asistente._paso()

    assert asistente.modo is Modo.REPOSO
    assert asistente.sonidos == ["reposo"]


def test_interrumpir_corta_la_respuesta(crear):
    asistente, eventos, c = crear()

    def respuesta_larga():
        yield "Primera frase. "
        asistente.interrumpir()  # el usuario pulsa "interrumpir" a mitad
        yield "Esto no debería salir."

    c.cerebro.responder = lambda texto: respuesta_larga()
    asistente.enviar_texto("Cuéntame algo largo")
    asistente._paso()

    trozos = [d["texto"] for t, d in eventos if t == "respuesta_trozo"]
    assert trozos == ["Primera frase. "]
    assert ("info", {"texto": "Interrumpido"}) in eventos
    assert c.locutor.calladas >= 1


def test_memoria_por_la_cola(crear):
    asistente, eventos, c = crear()

    asistente.pedir_borrar_recuerdo(1)
    asistente._paso()

    memoria = [d for t, d in eventos if t == "memoria"][-1]
    assert [r["texto"] for r in memoria["recuerdos"]] == ["Su perro se llama Toby"]


def test_olvidar_todo_por_voz_no_borra_nada(crear):
    """Un error de transcripción nunca debe poder borrar toda la memoria."""
    asistente, _, c = crear()

    asistente.enviar_texto("olvidar todo")
    asistente._paso()

    assert len(c.memoria.recuerdos) == 2


def test_borrar_todo_tras_confirmar_en_la_interfaz(crear):
    asistente, _, c = crear()

    asistente.pedir_borrar_toda_la_memoria()
    asistente._paso()

    assert c.memoria.recuerdos == {}


def test_orden_de_pantalla_sin_pasar_por_el_modelo(crear):
    asistente, eventos, c = crear(voz=False)
    asistente.con_pantalla = True

    asistente.enviar_texto("Cierra el chat")
    asistente._paso()

    assert ("interfaz", {"accion": "cerrar_chat"}) in eventos
    assert ("mensaje", {"texto": "Chat plegado."}) in eventos
    assert c.cerebro.preguntas == []  # el modelo ni se ha enterado


def test_sin_pantalla_las_ordenes_van_al_modelo(crear):
    """En la terminal no hay chat que cerrar: lo atiende el modelo (y dirá que no puede)."""
    asistente, eventos, c = crear(voz=False)

    asistente.enviar_texto("Cierra el chat")
    asistente._paso()

    assert c.cerebro.preguntas == ["Cierra el chat"]
    assert not any(t == "interfaz" for t, _ in eventos)


def test_sin_microfono_un_solo_aviso_y_modo_teclado(crear):
    """Antes: 6 errores en 3 segundos. Ahora: uno, y modo teclado."""
    from asistente.oido import ErrorMicrofono

    asistente, eventos, c = crear(voz=False)

    def sin_micro(*args, **kwargs):
        raise ErrorMicrofono("Error querying device 999")

    c.grabadora.esperar_palabra = sin_micro
    asistente.modo = asistente._modo_base = Modo.REPOSO
    hilo = threading.Thread(target=asistente.ejecutar)
    hilo.start()
    threading.Event().wait(1.5)  # en 1,5 s, el bucle antiguo habría fallado 3 veces
    asistente.detener()
    hilo.join(timeout=5)

    assert [t for t, _ in eventos].count("error") == 1
    assert asistente.modo is Modo.MANUAL


def test_ejecutar_en_segundo_plano_y_salir(crear):
    """El ciclo completo con hilos, como lo usa el HUD."""
    asistente, eventos, _ = crear(voz=False)
    fin = threading.Event()
    asistente._al_evento = lambda t, d: (eventos.append((t, d)), t == "salir" and fin.set())

    asistente.arrancar_en_segundo_plano()
    asistente.enviar_texto("Hola")
    asistente.enviar_texto("salir")

    assert fin.wait(timeout=5)
    assert "respuesta_fin" in tipos(eventos)
    assert tipos(eventos)[-2:] == ["mensaje", "salir"]  # despedida y apagado
    assert asistente.estado is Estado.INACTIVO

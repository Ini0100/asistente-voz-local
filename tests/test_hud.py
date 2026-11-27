"""Tests del puente entre la página del HUD y el núcleo (sin abrir ventanas)."""

from datetime import datetime

import pytest

from asistente.config import cargar_config
from asistente.herramientas.temporizadores import GestorTemporizadores
from asistente.hud import app


class AsistenteFalso:
    """Apunta qué órdenes le llegan, en vez de ejecutarlas."""

    def __init__(self):
        self.ordenes = []

    def __getattr__(self, nombre):
        # __getattr__ se llama con cualquier atributo que NO exista. Así,
        # cualquier método (escuchar, interrumpir...) apunta su nombre y argumentos.
        return lambda *args: self.ordenes.append((nombre, *args))


@pytest.fixture
def puente():
    p = app.PuenteHUD(cargar_config())
    p._asistente = AsistenteFalso()
    return p


@pytest.mark.parametrize(
    ("llamada", "orden_esperada"),
    [
        (lambda p: p.enviar_texto("hola"), ("enviar_texto", "hola")),
        (lambda p: p.escuchar(), ("escuchar",)),
        (lambda p: p.interrumpir(), ("interrumpir",)),
        (lambda p: p.alternar_voz(), ("enviar_texto", "/voz")),
        (lambda p: p.reposo(), ("enviar_texto", "/reposo")),
        (lambda p: p.conversacion(), ("enviar_texto", "/conversacion")),
        (lambda p: p.pedir_memoria(), ("pedir_memoria",)),
        (lambda p: p.borrar_recuerdo("7"), ("pedir_borrar_recuerdo", 7)),  # JS manda texto
        (lambda p: p.borrar_toda_la_memoria(), ("pedir_borrar_toda_la_memoria",)),
        (lambda p: p.salir(), ("detener",)),
    ],
)
def test_cada_boton_llega_al_nucleo(puente, llamada, orden_esperada):
    llamada(puente)

    assert puente._asistente.ordenes == [orden_esperada]


def test_listo_avisa_y_devuelve_los_datos(puente):
    datos = puente.listo()

    assert puente._pagina_lista.is_set()
    assert set(datos) == {"nombre", "version", "palabra"}


def test_sistema_da_porcentajes(puente):
    datos = puente.sistema()

    assert 0 <= datos["cpu"] <= 100 and 0 <= datos["ram"] <= 100


def test_temporizadores_para_el_panel(puente, monkeypatch):
    ahora = datetime(2026, 11, 27, 12, 0)
    gestor = GestorTemporizadores(reloj=lambda: ahora)
    monkeypatch.setattr(app, "TEMPORIZADORES", gestor)
    gestor.programar(90, "aviso", "Temporizador de prueba")
    try:
        assert puente.temporizadores() == [
            {"descripcion": "Temporizador de prueba", "restante": 90}
        ]
    finally:
        gestor.cancelar_todos()


def test_lo_privado_no_se_expone_a_javascript(puente):
    """pywebview solo expone lo que NO empieza por _: el núcleo queda oculto."""
    publicos = [n for n in dir(puente) if not n.startswith("_")]

    assert "_asistente" not in publicos
    assert all(callable(getattr(puente, n)) for n in publicos)


def test_clima_sin_internet_no_rompe(puente, monkeypatch):
    def sin_red(ciudad):
        raise ConnectionError("sin red")

    monkeypatch.setattr(app, "prevision_resumida", sin_red)

    assert puente.tiempo() is None

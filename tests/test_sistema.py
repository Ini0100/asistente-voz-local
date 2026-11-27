"""Tests de abrir aplicaciones y del volumen, sin tocar el ordenador de verdad."""

import pytest

from asistente.herramientas import REGISTRO, sistema
from asistente.herramientas.registro import RegistroHerramientas

APPS = {"calculadora": "calc.exe", "youtube": "https://www.youtube.com"}


@pytest.fixture
def abiertas_y_registro():
    abiertas: list[str] = []
    registro = RegistroHerramientas()
    # En lugar de os.startfile, una función que solo apunta lo que se abriría
    sistema.configurar_aplicaciones(registro, APPS, abrir=abiertas.append)
    return abiertas, registro


def test_abre_una_aplicacion_permitida(abiertas_y_registro):
    abiertas, registro = abiertas_y_registro

    resultado = registro.ejecutar("abrir_aplicacion", {"aplicacion": "calculadora"})

    assert resultado == "He abierto calculadora."
    assert abiertas == ["calc.exe"]


@pytest.mark.parametrize(
    "intento",
    ["cmd.exe", "C:\\Windows\\System32\\cmd.exe", "calculadora && del *", "powershell"],
)
def test_no_abre_nada_fuera_de_la_lista_blanca(abiertas_y_registro, intento):
    """Aunque el modelo (o alguien que lo engañe) pida otra cosa, no se abre nada."""
    abiertas, registro = abiertas_y_registro

    resultado = registro.ejecutar("abrir_aplicacion", {"aplicacion": intento})

    assert resultado.startswith("Error")
    assert abiertas == []


def test_el_modelo_solo_ve_los_nombres_permitidos(abiertas_y_registro):
    _, registro = abiertas_y_registro
    parametros = registro.esquemas()[0]["function"]["parameters"]

    assert parametros["properties"]["aplicacion"]["enum"] == ["calculadora", "youtube"]


def test_sin_aplicaciones_no_registra_la_herramienta():
    registro = RegistroHerramientas()

    sistema.configurar_aplicaciones(registro, {})

    assert registro.nombres() == []


# ------------------------------------------------------------------ Volumen
class VolumenFalso:
    """Imita el control de volumen de Windows (pycaw)."""

    def __init__(self, nivel=0.3):
        self.nivel = nivel
        self.silencio = 0

    def GetMasterVolumeLevelScalar(self):  # noqa: N802 (nombre impuesto por Windows)
        return self.nivel

    def SetMasterVolumeLevelScalar(self, nivel, contexto):  # noqa: N802
        self.nivel = nivel

    def SetMute(self, silencio, contexto):  # noqa: N802
        self.silencio = silencio


@pytest.fixture
def volumen(monkeypatch):
    falso = VolumenFalso(nivel=0.3)
    monkeypatch.setattr(sistema, "_control_volumen", lambda: falso)
    return falso


@pytest.mark.parametrize(
    ("argumentos", "nivel_esperado"),
    [
        ({"accion": "subir"}, 0.4),
        ({"accion": "bajar"}, 0.2),
        ({"accion": "fijar", "porcentaje": 75}, 0.75),
        ({"accion": "fijar", "porcentaje": 150}, 1.0),  # nunca más de 100 %
        ({"accion": "fijar", "porcentaje": -20}, 0.0),  # nunca menos de 0 %
    ],
)
def test_ajustar_volumen(volumen, argumentos, nivel_esperado):
    REGISTRO.ejecutar("ajustar_volumen", argumentos)

    assert volumen.nivel == pytest.approx(nivel_esperado)  # approx: 0.1+0.2 != 0.3 en float


def test_silenciar_y_activar(volumen):
    REGISTRO.ejecutar("ajustar_volumen", {"accion": "silenciar"})
    assert volumen.silencio == 1

    REGISTRO.ejecutar("ajustar_volumen", {"accion": "activar"})
    assert volumen.silencio == 0


def test_fijar_sin_porcentaje_es_error(volumen):
    resultado = REGISTRO.ejecutar("ajustar_volumen", {"accion": "fijar"})

    assert resultado.startswith("Error")
    assert volumen.nivel == 0.3  # no ha cambiado

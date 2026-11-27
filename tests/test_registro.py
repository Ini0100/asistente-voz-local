"""Tests del registro de herramientas: decorador, esquema y validación."""

import pytest

from asistente.herramientas.registro import Parametro, RegistroHerramientas


@pytest.fixture
def registro():
    """Un "fixture" de pytest: prepara algo que varios tests necesitan.

    Cada test que tenga un parámetro llamado `registro` recibe uno nuevo,
    recién creado, con estas dos herramientas de prueba.
    """
    reg = RegistroHerramientas()

    @reg.herramienta(
        "Repite un texto varias veces.",
        texto=Parametro("string", "El texto"),
        veces=Parametro("integer", "Cuántas veces", requerido=False),
    )
    def repetir(texto: str, veces: int = 2) -> str:
        return " ".join([texto] * veces)

    @reg.herramienta(
        "Elige un color.", color=Parametro("string", "El color", opciones=("rojo", "azul"))
    )
    def elegir(color: str) -> str:
        return f"Elegido {color}"

    @reg.herramienta("Siempre falla.")
    def rota() -> str:
        raise RuntimeError("se rompió")

    return reg


def test_el_decorador_registra_y_devuelve_la_funcion(registro):
    assert registro.nombres() == ["repetir", "elegir", "rota"]


def test_esquema_para_el_modelo(registro):
    esquema = registro.esquemas()[0]["function"]

    assert esquema["name"] == "repetir"
    assert esquema["parameters"]["properties"]["veces"]["type"] == "integer"
    assert esquema["parameters"]["required"] == ["texto"]  # veces es opcional


def test_esquema_incluye_opciones(registro):
    propiedades = registro.esquemas()[1]["function"]["parameters"]["properties"]

    assert propiedades["color"]["enum"] == ["rojo", "azul"]


def test_ejecuta_con_argumentos_correctos(registro):
    assert registro.ejecutar("repetir", {"texto": "hola", "veces": 3}) == "hola hola hola"


def test_convierte_tipos_que_manda_mal_el_modelo(registro):
    """Los modelos pequeños a veces mandan "3" (texto) en vez de 3 (número)."""
    assert registro.ejecutar("repetir", {"texto": "hola", "veces": "3"}) == "hola hola hola"


def test_ignora_argumentos_inventados(registro):
    assert registro.ejecutar("repetir", {"texto": "hola", "idioma": "fr"}) == "hola hola"


@pytest.mark.parametrize(
    ("nombre", "argumentos", "error_esperado"),
    [
        ("no_existe", {}, "no existe"),
        ("repetir", {}, "falta el parámetro obligatorio 'texto'"),
        ("repetir", {"texto": "x", "veces": "muchas"}, "debería ser de tipo integer"),
        ("elegir", {"color": "verde"}, "debe ser uno de: rojo, azul"),
        ("rota", {}, "Error al ejecutar rota: se rompió"),
    ],
)
def test_los_errores_se_devuelven_como_texto(registro, nombre, argumentos, error_esperado):
    """Nunca lanza excepciones: el modelo recibe el error y se lo explica al usuario."""
    resultado = registro.ejecutar(nombre, argumentos)

    assert resultado.startswith("Error")
    assert error_esperado in resultado


@pytest.mark.parametrize(
    ("valor", "esperado"), [(True, True), ("true", True), ("false", False), ("sí", True)]
)
def test_booleanos(valor, esperado):
    reg = RegistroHerramientas()

    @reg.herramienta("x", activo=Parametro("boolean", "x"))
    def interruptor(activo: bool) -> str:
        return str(activo)

    assert reg.ejecutar("interruptor", {"activo": valor}) == str(esperado)

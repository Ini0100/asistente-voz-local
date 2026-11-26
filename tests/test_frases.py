"""Tests del divisor de frases."""

import pytest

from asistente.frases import DivisorFrases


def dividir_por_trozos(trozos: list[str]) -> list[str]:
    """Ayudante: pasa todos los trozos por el divisor y devuelve todas las frases."""
    divisor = DivisorFrases()
    frases = []
    for trozo in trozos:
        frases.extend(divisor.alimentar(trozo))
    resto = divisor.vaciar()
    if resto:
        frases.append(resto)
    return frases


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Hola. ¿Qué tal?", ["Hola.", "¿Qué tal?"]),
        ("¡Claro! Ahora mismo.", ["¡Claro!", "Ahora mismo."]),
        ("Son las 5.30 de la tarde.", ["Son las 5.30 de la tarde."]),  # punto decimal
        ("El Sr. García ha llegado. Bien.", ["El Sr. García ha llegado.", "Bien."]),
        ("Lo escribió J. R. R. Tolkien.", ["Lo escribió J. R. R. Tolkien."]),
        ("Bueno... Vale.", ["Bueno...", "Vale."]),  # puntos suspensivos
        ("Línea uno\nLínea dos", ["Línea uno", "Línea dos"]),  # salto de línea
        ("Frase sin punto final", ["Frase sin punto final"]),  # lo recoge vaciar()
        ("", []),
    ],
)
def test_divide_texto_completo(texto, esperado):
    assert dividir_por_trozos([texto]) == esperado


def test_frase_cortada_entre_trozos():
    """Así llega de verdad desde el LLM: cortado en sitios arbitrarios."""
    trozos = ["Son las ", "5", ".30. Hoy es", " jueves", ". Ad", "iós."]

    assert dividir_por_trozos(trozos) == ["Son las 5.30.", "Hoy es jueves.", "Adiós."]


def test_entrega_cada_frase_en_cuanto_esta_completa():
    divisor = DivisorFrases()

    assert divisor.alimentar("Hola") == []  # aún no hay frase completa
    assert divisor.alimentar(".") == []  # ¿punto final o decimal? aún no se sabe
    assert divisor.alimentar(" Qué") == ["Hola."]  # el espacio lo confirma
    assert divisor.vaciar() == "Qué"


def test_vaciar_deja_el_divisor_limpio():
    divisor = DivisorFrases()
    divisor.alimentar("Algo pendiente")

    divisor.vaciar()

    assert divisor.vaciar() == ""

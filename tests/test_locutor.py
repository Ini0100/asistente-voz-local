"""Tests del Locutor con una voz FALSA (no suena nada).

Aquí sí hay hilos de verdad: los tests comprueban que el orden se respeta,
que esperar() espera y que callar() descarta lo pendiente.
"""

import threading
import time

from asistente.locutor import Locutor


class VozFalsa:
    """Imita a Voz: 'decir' solo apunta la frase y tarda un poco."""

    def __init__(self, duracion=0.0, bloqueo=None):
        self.duracion = duracion
        self.bloqueo = bloqueo  # un Event para "congelar" la voz en un test
        self.dichas: list[str] = []
        self.paradas = 0

    def decir(self, frase):
        if self.bloqueo:
            self.bloqueo.wait(timeout=2)
        time.sleep(self.duracion)
        self.dichas.append(frase)

    def parar(self):
        self.paradas += 1
        if self.bloqueo:
            self.bloqueo.set()  # desbloquea la frase "sonando"


def test_dice_las_frases_en_orden():
    voz = VozFalsa(duracion=0.01)
    locutor = Locutor(voz)

    for frase in ["Uno.", "Dos.", "Tres."]:
        locutor.decir(frase)
    locutor.esperar()

    assert voz.dichas == ["Uno.", "Dos.", "Tres."]
    locutor.cerrar()


def test_decir_no_bloquea():
    """decir() debe volver al instante aunque la voz tarde."""
    locutor = Locutor(VozFalsa(duracion=0.3))

    inicio = time.perf_counter()
    locutor.decir("Frase lenta.")
    tiempo = time.perf_counter() - inicio

    assert tiempo < 0.1
    assert locutor.hablando()
    locutor.esperar()
    assert not locutor.hablando()
    locutor.cerrar()


def test_callar_descarta_lo_pendiente():
    bloqueo = threading.Event()  # mientras no se active, la voz se queda "hablando"
    voz = VozFalsa(bloqueo=bloqueo)
    locutor = Locutor(voz)

    locutor.decir("Primera.")
    locutor.decir("Segunda.")
    locutor.decir("Tercera.")
    time.sleep(0.05)  # damos tiempo a que el hilo coja "Primera."

    locutor.callar()
    locutor.esperar()

    assert voz.paradas == 1
    assert voz.dichas == ["Primera."]  # la que sonaba; las otras se descartaron
    locutor.cerrar()


def test_un_error_de_voz_no_mata_el_hilo():
    class VozRota(VozFalsa):
        def decir(self, frase):
            if frase == "Rompe.":
                raise RuntimeError("fallo simulado")
            super().decir(frase)

    voz = VozRota()
    locutor = Locutor(voz)

    locutor.decir("Rompe.")
    locutor.decir("Sigue.")
    locutor.esperar()

    assert voz.dichas == ["Sigue."]  # el hilo sobrevivió al error
    locutor.cerrar()

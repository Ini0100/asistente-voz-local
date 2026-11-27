"""El Locutor: un hilo dedicado a hablar, alimentado por una cola de frases.

Es el patrón PRODUCTOR-CONSUMIDOR de ejemplos/hilos_y_colas.py aplicado al
asistente real:
    - Productor (hilo principal): recibe el texto del LLM, lo divide en frases
      y las mete en la cola con locutor.decir(frase). No espera: sigue leyendo.
    - Consumidor (hilo del Locutor): saca frases de la cola y las dice en voz
      alta una tras otra, en orden.
"""

import logging
import queue
import threading
import time

log = logging.getLogger(__name__)


class Locutor:
    """Dice frases en segundo plano, en el orden en que llegan."""

    def __init__(self, voz):
        self.voz = voz
        self._cola: queue.Queue[str | None] = queue.Queue()
        # daemon=True: si el programa principal termina, este hilo no lo mantiene vivo
        self._hilo = threading.Thread(target=self._trabajar, daemon=True, name="locutor")
        self._hilo.start()

    def decir(self, frase: str) -> None:
        """Pone una frase en la cola. Vuelve AL INSTANTE, sin esperar a que suene."""
        self._cola.put(frase)

    def esperar(self) -> None:
        """Espera hasta que se hayan dicho todas las frases pendientes.

        Comprobamos cada 50 ms en lugar de usar cola.join(), porque en Windows
        una espera sin límite de tiempo no se puede interrumpir con Ctrl+C.
        """
        while self.hablando():
            time.sleep(0.05)

    def hablando(self) -> bool:
        """¿Queda algo por decir (en la cola o sonando ahora mismo)?"""
        # unfinished_tasks cuenta las frases que se han metido (put) y aún no se
        # han terminado de procesar (task_done). Incluye la que está sonando.
        return self._cola.unfinished_tasks > 0

    def callar(self) -> None:
        """Descarta las frases pendientes y corta la que esté sonando."""
        while True:
            try:
                self._cola.get_nowait()  # sacar sin esperar
                self._cola.task_done()
            except queue.Empty:
                break
        self.voz.parar()

    def cerrar(self) -> None:
        """Termina el hilo de forma ordenada."""
        self._cola.put(None)  # el centinela: "no hay más frases"
        self._hilo.join(timeout=2)

    def _trabajar(self) -> None:
        """Bucle del hilo del Locutor (NO lo llamamos nosotros: lo ejecuta el hilo)."""
        while True:
            frase = self._cola.get()  # espera hasta que haya algo
            try:
                if frase is None:
                    return
                self.voz.decir(frase)
            except Exception as error:
                # Un error aquí no debe matar el hilo en silencio: lo mostramos
                log.error("Error de voz: %s", error)
            finally:
                # finally se ejecuta SIEMPRE: haya error, return o no.
                # Avisa a la cola de que esta frase ya está procesada.
                self._cola.task_done()

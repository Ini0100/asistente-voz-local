"""Ejemplo didáctico: hilos y colas con el patrón PRODUCTOR-CONSUMIDOR.

Ejecútalo con:   python ejemplos/hilos_y_colas.py

Simulamos el asistente SIN LLM ni audio reales, solo con esperas (sleep):
    - El "LLM" (productor) tarda 0,5 s en generar cada frase.
    - La "voz" (consumidor) tarda 1 s en decir cada frase.

Comparamos dos formas de hacerlo:
    1. SECUENCIAL: primero se generan todas las frases y luego se dicen.
    2. EN PARALELO: un hilo genera frases y las deja en una COLA; otro hilo
       las va recogiendo y diciendo a la vez.
"""

import queue
import threading
import time

FRASES = ["Buenas tardes, señor.", "Todo funciona.", "¿Algo más?"]
TIEMPO_GENERAR = 0.5  # lo que "tarda el LLM" por frase
TIEMPO_DECIR = 1.0  # lo que "tarda la voz" por frase

inicio = 0.0


def log(quien: str, mensaje: str) -> None:
    """Imprime con el tiempo transcurrido, para ver qué pasa y cuándo."""
    print(f"  [{time.perf_counter() - inicio:4.1f}s] {quien:<5} {mensaje}")


# ---------------------------------------------------------------- 1. Secuencial
def secuencial() -> None:
    generadas = []
    for frase in FRASES:
        time.sleep(TIEMPO_GENERAR)
        log("LLM", f"genera  '{frase}'")
        generadas.append(frase)
    for frase in generadas:
        log("VOZ", f"empieza '{frase}'")
        time.sleep(TIEMPO_DECIR)


# ---------------------------------------------------------------- 2. En paralelo
def en_paralelo() -> None:
    # Una Queue es una "cinta transportadora" segura entre hilos: uno pone cosas
    # (put) por un lado y otro las saca (get) por el otro, en el mismo orden.
    # Es "thread-safe": dos hilos pueden usarla a la vez sin estropear nada.
    cola: queue.Queue[str | None] = queue.Queue()

    def consumidor() -> None:
        """Se ejecuta en OTRO hilo: saca frases de la cola y las 'dice'."""
        while True:
            frase = cola.get()  # si la cola está vacía, ESPERA aquí (se bloquea)
            if frase is None:  # None = "señal de fin" (se llama "centinela")
                break
            log("VOZ", f"empieza '{frase}'")
            time.sleep(TIEMPO_DECIR)

    hilo_voz = threading.Thread(target=consumidor)
    hilo_voz.start()  # desde aquí, consumidor() corre EN PARALELO con lo de abajo

    # El hilo principal hace de productor
    for frase in FRASES:
        time.sleep(TIEMPO_GENERAR)
        log("LLM", f"genera  '{frase}'")
        cola.put(frase)  # la deja en la cola y sigue generando sin esperar

    cola.put(None)  # avisamos de que no hay más frases
    hilo_voz.join()  # esperamos a que el hilo de voz termine de hablar


if __name__ == "__main__":
    for nombre, funcion in [("SECUENCIAL", secuencial), ("EN PARALELO", en_paralelo)]:
        print(f"\n=== {nombre} ===")
        inicio = time.perf_counter()
        funcion()
        print(f"  Total: {time.perf_counter() - inicio:.1f}s")

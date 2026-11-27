"""Ventana del HUD: une el núcleo del asistente con la página web (web/).

Hilos:
    - Principal:   la ventana (pywebview necesita el hilo principal).
    - Núcleo:      el bucle del asistente (nucleo.py).
    - Repartidor:  envía los eventos del núcleo a la página en lotes.
    - Los que crea pywebview para atender cada llamada de JavaScript.

Ejecútalo con:  asistente-hud   (o con el acceso directo del escritorio)
"""

import json
import logging
import queue
import threading
import time
from pathlib import Path

import psutil
import webview

from asistente import __version__
from asistente.config import Config, cargar_config

# Estos imports van AQUÍ arriba (en el hilo principal) a propósito: cuando
# estaban dentro de las funciones, JavaScript pedía el clima y los
# temporizadores A LA VEZ, en dos hilos, y ambos intentaban importar el mismo
# módulo simultáneamente -> interbloqueo (Python lanzó _DeadlockError).
from asistente.herramientas import TEMPORIZADORES
from asistente.herramientas.tiempo import prevision_resumida
from asistente.nucleo import Asistente, ErrorArranque
from asistente.registros import configurar_registros

log = logging.getLogger(__name__)

CARPETA_WEB = Path(__file__).parent / "web"
INTERVALO_REPARTO = 0.04  # cada cuánto se envían los eventos a la página (40 ms)


class PuenteHUD:
    """Lo que JavaScript puede llamar:  await window.pywebview.api.enviar_texto("hola")

    pywebview expone a JavaScript los métodos PÚBLICOS de este objeto. Todo lo
    que empieza por _ queda oculto (así JavaScript no puede tocar el núcleo
    directamente, solo usar estos métodos).
    """

    def __init__(self, config: Config):
        self._config = config
        self._asistente = Asistente(config, self._al_evento)
        self._eventos: queue.Queue[tuple[str, dict]] = queue.Queue()
        self._pagina_lista = threading.Event()
        self._ventana: webview.Window | None = None

    # ============================================================ JavaScript -> Python
    def listo(self) -> dict:
        """La página avisa de que ya ha cargado; le devolvemos los datos fijos."""
        self._pagina_lista.set()
        return {
            "nombre": self._config.nombre,
            "version": __version__,
            "palabra": self._config.wake_word.palabra,
        }

    def enviar_texto(self, texto: str) -> None:
        self._asistente.enviar_texto(texto)

    def escuchar(self) -> None:
        self._asistente.escuchar()

    def interrumpir(self) -> None:
        self._asistente.interrumpir()

    def alternar_voz(self) -> None:
        self._asistente.enviar_texto("/voz")

    def reposo(self) -> None:
        self._asistente.enviar_texto("/reposo")

    def conversacion(self) -> None:
        self._asistente.enviar_texto("/conversacion")

    def pedir_memoria(self) -> None:
        self._asistente.pedir_memoria()

    def borrar_recuerdo(self, id_recuerdo: int) -> None:
        self._asistente.pedir_borrar_recuerdo(int(id_recuerdo))

    def borrar_toda_la_memoria(self) -> None:
        # La confirmación ya la ha pedido la página (botón en dos pasos)
        self._asistente.pedir_borrar_toda_la_memoria()

    def sistema(self) -> dict:
        # psutil lee el uso de CPU y RAM del sistema (funciona en Windows, Linux y Mac)
        return {"cpu": psutil.cpu_percent(), "ram": psutil.virtual_memory().percent}

    def tiempo(self) -> dict | None:
        try:
            return prevision_resumida(self._config.herramientas.ciudad)
        except Exception as error:  # sin internet, el panel simplemente no se actualiza
            log.warning("No se pudo actualizar el clima: %s", error)
            return None

    def temporizadores(self) -> list[dict]:
        ahora = TEMPORIZADORES.reloj()
        return [
            {"descripcion": t.descripcion, "restante": max(0, (t.fin - ahora).total_seconds())}
            for t in TEMPORIZADORES.pendientes()
        ]

    def salir(self) -> None:
        self._asistente.detener()

    # ============================================================ Python -> JavaScript
    def _al_evento(self, tipo: str, datos: dict) -> None:
        """Lo llama el núcleo. Solo encola: el núcleo nunca espera a la pantalla."""
        self._eventos.put((tipo, datos))

    def _repartir_eventos(self) -> None:
        """Hilo repartidor: cada 40 ms envía a la página todo lo acumulado."""
        while True:
            time.sleep(INTERVALO_REPARTO)
            lote: list[list] = []
            while not self._eventos.empty():
                tipo, datos = self._eventos.get_nowait()
                if tipo == "nivel" and lote and lote[-1][0] == "nivel":
                    lote[-1] = [tipo, datos]  # del volumen solo importa el último valor
                else:
                    lote.append([tipo, datos])
            if not lote:
                continue
            try:
                # json.dumps convierte las listas y diccionarios de Python en
                # texto JavaScript válido: [["estado", {"estado": "reposo"}], ...]
                self._ventana.evaluate_js(f"hud.eventos({json.dumps(lote, default=str)})")
            except Exception:
                log.exception("No se pudieron enviar eventos a la página")
            if any(tipo == "salir" for tipo, _ in lote):
                time.sleep(0.8)  # que se vea "DESCONECTADO" un instante
                self._ventana.destroy()
                return

    # ============================================================ Arranque y cierre
    def _arrancar(self, ventana: webview.Window) -> None:
        """pywebview lo ejecuta en un hilo aparte en cuanto crea la ventana."""
        self._ventana = ventana
        threading.Thread(target=self._repartir_eventos, daemon=True, name="repartidor").start()
        self._pagina_lista.wait(timeout=30)  # esperamos a que la página llame a listo()
        try:
            self._asistente.iniciar()
        except ErrorArranque as error:
            self._al_evento("error", {"texto": str(error)})
            self._al_evento("estado", {"estado": "apagado", "modo": "manual", "voz": False})
            return
        self._asistente.arrancar_en_segundo_plano()

    def _al_cerrar(self) -> None:
        """Al cerrar la ventana con la X: apagamos el asistente ordenadamente."""
        if self._asistente.activo:
            self._asistente.detener()
            self._asistente.esperar_fin(maximo=5)


def main() -> None:
    configurar_registros(consola=False)  # sin consola: todo va a data/asistente.log
    log.info("Arrancando el HUD")
    config = cargar_config()
    puente = PuenteHUD(config)
    ventana = webview.create_window(
        f"{config.nombre} · HUD",
        url=str(CARPETA_WEB / "index.html"),
        js_api=puente,
        width=1360,
        height=820,
        min_size=(1100, 680),
        background_color="#02070d",  # mientras carga, fondo oscuro (sin "fogonazo" blanco)
    )
    ventana.events.closing += puente._al_cerrar
    try:
        webview.start(puente._arrancar, ventana)  # bloquea hasta que se cierra la ventana
    except Exception:
        log.exception("El HUD se ha cerrado por un error")
        raise
    log.info("HUD cerrado")


if __name__ == "__main__":
    main()

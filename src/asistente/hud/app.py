"""Ventana del HUD: une el núcleo del asistente con la página web (web/).

Hilos:
    - Principal:   la ventana (pywebview necesita el hilo principal).
    - Núcleo:      el bucle del asistente (nucleo.py).
    - Repartidor:  envía los eventos del núcleo a la página en lotes.
    - Los que crea pywebview para atender cada llamada de JavaScript.

Ejecútalo con:  asistente-hud   (o con el acceso directo del escritorio)
"""

import ctypes
import json
import logging
import queue
import socket
import threading
import time
from datetime import date
from pathlib import Path

import psutil
import webview

from asistente import __version__
from asistente.agenda import como_diccionario
from asistente.config import Config, cargar_config
from asistente.fechas import interpretar_hora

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
        # con_pantalla=True: aquí sí se pueden obedecer órdenes como "cierra el chat"
        self._asistente = Asistente(config, self._al_evento, con_pantalla=True)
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

    def borrar_conversacion(self) -> None:
        """Botón "Borrar" del chat: olvida la conversación actual (no la memoria)."""
        self._asistente.enviar_texto("/reset")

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

    # ------------------------------------------------------------ Agenda (calendario)
    # La agenda es segura entre hilos, así que la usamos directamente (sin la cola).
    def agenda_mes(self, ano: int, mes: int) -> list[dict]:
        if (agenda := self._asistente.agenda) is None:
            return []
        return [como_diccionario(e) for e in agenda.eventos_del_mes(int(ano), int(mes))]

    def agenda_crear_evento(self, titulo: str, fecha: str, hora: str = "") -> bool:
        agenda = self._asistente.agenda
        if agenda is None or not titulo.strip():
            return False
        hora_ok = interpretar_hora(hora) if hora else None  # "18:30" del formulario
        agenda.crear_evento(titulo, date.fromisoformat(fecha), hora_ok)
        return True

    def agenda_borrar_evento(self, id_evento: int) -> None:
        if (agenda := self._asistente.agenda) is not None:
            agenda.borrar_evento(int(id_evento))

    # ------------------------------------------------------------ Agenda (tablero)
    def tablero(self, sprint_id: int | None = None) -> dict:
        """Todo lo que necesita el tablero: sprints, el elegido y sus tareas.

        sprint_id: None = el sprint actual; 0 = las tareas sin sprint.
        """
        agenda = self._asistente.agenda
        if agenda is None:
            return {"sprints": [], "sprint": 0, "tareas": []}
        if sprint_id is None:
            actual = agenda.sprint_actual(date.today())
            sprint_id = actual.id if actual else 0
        return {
            "sprints": [como_diccionario(s) for s in agenda.sprints()],
            "sprint": sprint_id,
            "tareas": [como_diccionario(t) for t in agenda.tareas(sprint_id or None)],
        }

    def tablero_crear_tarea(self, titulo: str, sprint_id: int = 0, descripcion: str = "") -> None:
        if (agenda := self._asistente.agenda) is not None and titulo.strip():
            agenda.crear_tarea(titulo, int(sprint_id) or None, descripcion)

    def tablero_mover_tarea(self, id_tarea: int, estado: str) -> None:
        if (agenda := self._asistente.agenda) is not None:
            agenda.mover_tarea(int(id_tarea), estado)

    def tablero_borrar_tarea(self, id_tarea: int) -> None:
        if (agenda := self._asistente.agenda) is not None:
            agenda.borrar_tarea(int(id_tarea))

    def tablero_crear_sprint(self, nombre: str, inicio: str = "", fin: str = "") -> int:
        agenda = self._asistente.agenda
        if agenda is None or not nombre.strip():
            return 0
        a_fecha = lambda texto: date.fromisoformat(texto) if texto else None  # noqa: E731
        return agenda.crear_sprint(nombre, a_fecha(inicio), a_fecha(fin)).id

    def tablero_borrar_sprint(self, id_sprint: int) -> None:
        if (agenda := self._asistente.agenda) is not None:
            agenda.borrar_sprint(int(id_sprint))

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
        self._iniciar_asistente()

    def _iniciar_asistente(self) -> None:
        try:
            self._asistente.iniciar()
        except ErrorArranque as error:
            log.warning("No se pudo arrancar: %s", error)
            # La página muestra una pantalla con el problema y un botón "Reintentar"
            self._al_evento("error_arranque", {"texto": str(error)})
            return
        self._al_evento("arrancado", {})
        self._asistente.arrancar_en_segundo_plano()

    def reintentar(self) -> None:
        """Botón "Reintentar" de la pantalla de error (p. ej. tras abrir Ollama)."""
        threading.Thread(target=self._iniciar_asistente, daemon=True, name="reintento").start()

    def _al_cerrar(self) -> None:
        """Al cerrar la ventana con la X: apagamos el asistente ordenadamente."""
        if self._asistente.activo:
            self._asistente.detener()
            self._asistente.esperar_fin(maximo=5)


PUERTO_INSTANCIA = 47_653  # un puerto cualquiera, solo para saber si ya hay otro HUD


def _reservar_instancia() -> socket.socket | None:
    """Evita abrir el HUD dos veces (dos asistentes escuchando y hablando a la vez).

    Truco clásico: "ocupar" un puerto de red local. Solo un programa puede ocuparlo:
    si ya está cogido, es que hay otro HUD abierto. Al cerrarse el programa, el
    sistema lo libera solo (aunque se cierre de golpe).
    """
    reserva = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        reserva.bind(("127.0.0.1", PUERTO_INSTANCIA))
        return reserva
    except OSError:
        reserva.close()
        return None


def main() -> None:
    configurar_registros(consola=False)  # sin consola: todo va a data/asistente.log
    log.info("Arrancando el HUD")
    config = cargar_config()
    reserva = _reservar_instancia()  # hay que GUARDARLA: si se libera, otro podría abrirse
    if reserva is None:
        log.info("Ya hay un HUD abierto: no se abre otro")
        # Un cuadro de aviso nativo de Windows (sin consola, un print no se vería)
        ctypes.windll.user32.MessageBoxW(
            None, f"{config.nombre} ya está abierto.", config.nombre, 0x40
        )
        return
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
    finally:
        reserva.close()
    log.info("HUD cerrado")


if __name__ == "__main__":
    main()

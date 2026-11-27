"""Interfaz de TERMINAL del asistente (la otra interfaz es el HUD: gui.py).

Se puede ejecutar de dos formas:
    python -m asistente
    asistente            (comando creado por pyproject.toml)

Ya no contiene lógica: solo traduce el teclado en órdenes para el núcleo y
dibuja en pantalla los eventos que el núcleo emite.

Hilos:
    - Principal: ejecuta el bucle del núcleo.
    - Teclado:   espera líneas con input() y las envía al núcleo.
"""

import signal
import threading
from typing import Any

from asistente import __version__
from asistente.comandos import Comando, interpretar_comando
from asistente.config import cargar_config
from asistente.nucleo import Asistente, ErrorArranque
from asistente.registros import configurar_registros

AYUDA = (
    "Escribe tu mensaje, o pulsa Enter sin escribir nada para HABLAR.\n"
    "Los comandos se pueden escribir (con o sin /) o decir en voz alta.\n"
    "Comandos: /reposo (esperar la palabra de activación) · /conversacion (hablar sin pulsar)\n"
    "          /reset (olvidar conversación) · /historial (ver nº de mensajes)\n"
    "          /memoria (ver recuerdos) · /olvidar <nº | todo> (borrar recuerdos)\n"
    "          /voz (activar/desactivar voz) · /salir (terminar)\n"
    "Ctrl+C: interrumpir lo que esté haciendo (dos veces seguidas en reposo: salir)."
)


class Terminal:
    def __init__(self, nombre: str, palabra: str):
        self.nombre = nombre
        self.palabra = palabra
        self.asistente: Asistente | None = None
        self._estado: str | None = None  # último estado mostrado

    # ------------------------------------------------------------ Teclado -> núcleo
    def leer_teclado(self) -> None:
        """Hilo del teclado. Es "daemon": al terminar el programa, muere con él."""
        while self.asistente.activo:
            try:
                linea = input().strip()
            except (EOFError, OSError):  # Ctrl+Z o la consola se ha cerrado
                self.asistente.detener()
                return
            if not linea:
                self.asistente.escuchar()
            elif interpretar_comando(linea) == Comando("olvidar", "todo"):
                self.confirmar_borrar_todo()
            else:
                self.asistente.enviar_texto(linea)

    def confirmar_borrar_todo(self) -> None:
        respuesta = input("¿Seguro que quieres borrar TODOS los recuerdos? (s/n): ")
        if respuesta.strip().lower() == "s":
            self.asistente.pedir_borrar_toda_la_memoria()
        else:
            print("(Cancelado)")

    def al_pulsar_ctrl_c(self, senal, marco) -> None:
        """Manejador de la señal SIGINT (Ctrl+C).

        Sin esto, Ctrl+C lanzaría KeyboardInterrupt en mitad de cualquier
        cosa. Así decidimos nosotros: interrumpir, o salir si ya no hacía nada.
        """
        if self.asistente.estado.value == "inactivo":
            print("\n(Saliendo...)")
            self.asistente.detener()
        else:
            self.asistente.interrumpir()

    # ------------------------------------------------------------ Núcleo -> pantalla
    def al_evento(self, tipo: str, datos: dict[str, Any]) -> None:
        match tipo:
            case "carga" | "mensaje":
                print(datos["texto"])
            case "estado":
                self._mostrar_estado(datos["estado"])
            case "usuario" if datos["voz"]:
                print(f"Tú (voz): {datos['texto']}   [{datos['segundos']}s]")
            case "respuesta_inicio":
                print(f"{self.nombre}: ", end="", flush=True)
            case "respuesta_trozo":
                print(datos["texto"], end="", flush=True)
            case "respuesta_fin":
                print()
            case "herramienta":
                args = ", ".join(f"{k}={v!r}" for k, v in datos["argumentos"].items())
                print(f"[🔧 {datos['nombre']}({args})] ", end="", flush=True)
            case "recuerdos":
                print(f"[🧠 {len(datos['recuerdos'])}] ", end="", flush=True)
            case "aviso":
                print(f"\n⏰ {datos['texto']}")
            case "info":
                print(f"({datos['texto']})")
            case "error":
                print(f"\n[Error] {datos['texto']}")
            case "memoria":
                self._mostrar_memoria(datos["recuerdos"])
            case "agenda":
                pass  # la terminal no tiene calendario que refrescar
            case "mapa":  # la terminal no tiene mapa: mostramos las coordenadas
                print(f"[🗺  {datos['lugar']} · {datos['lat']:.2f}, {datos['lon']:.2f}] ", end="")
            # "nivel", "salir" y el "usuario" escrito no se dibujan en la terminal

    def _mostrar_estado(self, estado: str) -> None:
        anterior, self._estado = self._estado, estado
        if estado == "inactivo":
            print("\nTú: ", end="", flush=True)  # siempre: vuelve a pedir texto
        elif estado == anterior:
            return  # el resto, solo cuando CAMBIA (no repetir "En reposo")
        elif estado == "reposo":
            print(f"\n💤 En reposo. Di «{self.palabra}» para activarme (Ctrl+C: modo manual).")
        elif estado == "escuchando":
            print("\n🎙  Te escucho...")

    @staticmethod
    def _mostrar_memoria(recuerdos: list[dict]) -> None:
        if not recuerdos:
            print("(La memoria está vacía)")
            return
        print(f"Recuerdos guardados ({len(recuerdos)}):")
        for r in recuerdos:
            print(f"  [{r['id']}] {r['texto']}   ({r['fecha']})")
        print("Para borrar uno: /olvidar <número> · Para borrarlos todos: /olvidar todo")


def main() -> None:
    configurar_registros(consola=True)
    config = cargar_config()
    terminal = Terminal(config.nombre, config.wake_word.palabra)
    asistente = Asistente(config, terminal.al_evento)
    terminal.asistente = asistente

    print(f"Iniciando {config.nombre} v{__version__}...")
    try:
        asistente.iniciar()
    except ErrorArranque as error:
        print(f"[Error] {error}")
        return
    print(AYUDA)

    signal.signal(signal.SIGINT, terminal.al_pulsar_ctrl_c)
    threading.Thread(target=terminal.leer_teclado, daemon=True, name="teclado").start()
    asistente.ejecutar()  # bloquea hasta que el asistente se apaga


# Este bloque solo se ejecuta si lanzas el archivo directamente,
# no cuando otro módulo lo importa.
if __name__ == "__main__":
    main()

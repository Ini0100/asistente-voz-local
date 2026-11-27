"""Herramientas: temporizadores y recordatorios.

Cada temporizador es un threading.Timer: un hilo que espera X segundos y
luego llama a una función. Mientras espera, el asistente sigue funcionando.

Concepto nuevo: el CERROJO (threading.Lock).
    La lista de temporizadores activos la tocan VARIOS hilos:
        - el principal (al crear o cancelar temporizadores)
        - cada temporizador (al sonar, se borra de la lista)
    Si dos hilos modifican la misma lista a la vez, pueden estropearla (una
    "condición de carrera"). El cerrojo garantiza que solo un hilo la toca
    en cada momento: los demás esperan su turno en el `with self._cerrojo:`.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from asistente.herramientas.registro import REGISTRO, Parametro

MAX_MINUTOS = 24 * 60  # no aceptamos temporizadores de más de un día


@dataclass
class Temporizador:
    aviso: str  # lo que dirá el asistente cuando suene
    descripcion: str  # cómo aparece en la lista de pendientes
    fin: datetime
    hilo: threading.Timer


class GestorTemporizadores:
    def __init__(self, reloj: Callable[[], datetime] = datetime.now):
        self.reloj = reloj
        # Función a la que se llama cuando suena un temporizador. Por defecto
        # print; main la cambia por una que también suena y habla.
        self.al_sonar: Callable[[str], None] = print
        self._activos: dict[int, Temporizador] = {}
        self._siguiente_id = 1
        self._cerrojo = threading.Lock()

    def programar(self, segundos: float, aviso: str, descripcion: str = "") -> datetime:
        """Programa un aviso dentro de `segundos`. Devuelve cuándo sonará."""
        with self._cerrojo:
            identificador = self._siguiente_id
            self._siguiente_id += 1
            hilo = threading.Timer(segundos, self._sonar, args=(identificador,))
            hilo.daemon = True  # no impide cerrar el programa
            fin = self.reloj() + timedelta(seconds=segundos)
            self._activos[identificador] = Temporizador(aviso, descripcion or aviso, fin, hilo)
        hilo.start()
        return fin

    def pendientes(self) -> list[Temporizador]:
        with self._cerrojo:
            return sorted(self._activos.values(), key=lambda t: t.fin)

    def cancelar_todos(self) -> int:
        with self._cerrojo:
            for temporizador in self._activos.values():
                temporizador.hilo.cancel()
            cantidad = len(self._activos)
            self._activos.clear()
        return cantidad

    def _sonar(self, identificador: int) -> None:
        """Se ejecuta en el hilo del temporizador cuando se cumple el tiempo."""
        with self._cerrojo:
            temporizador = self._activos.pop(identificador, None)
        # Llamamos a al_sonar FUERA del cerrojo: si tardara (hablar lleva segundos),
        # bloquearía a cualquiera que quisiera crear o cancelar temporizadores.
        if temporizador is not None:
            self.al_sonar(temporizador.aviso)


GESTOR = GestorTemporizadores()


def _describir_duracion(minutos: float) -> str:
    if minutos < 1:
        return f"{round(minutos * 60)} segundos"
    horas, resto = divmod(round(minutos), 60)  # divmod: cociente y resto a la vez
    if horas and resto:
        return f"{horas} h y {resto} min"
    return f"{horas} h" if horas else f"{resto} minutos"


@REGISTRO.herramienta(
    "Pone un temporizador que avisa pasado un tiempo. Úsala para peticiones como "
    "'avísame en 10 minutos', 'pon un temporizador de media hora' o 'en 30 segundos'.",
    # Medido: con solo "minutos", el modelo convirtió "seis segundos" en minutos=6.
    # Con un parámetro por unidad, solo tiene que copiar el número a su sitio.
    minutos=Parametro("number", "Minutos hasta el aviso", requerido=False),
    segundos=Parametro("number", "Segundos hasta el aviso", requerido=False),
    motivo=Parametro("string", "Para qué es el aviso, p. ej. 'sacar la pizza'", requerido=False),
)
def poner_temporizador(
    minutos: float | None = None, segundos: float | None = None, motivo: str | None = None
) -> str:
    total_minutos = (minutos or 0) + (segundos or 0) / 60
    if not 0 < total_minutos <= MAX_MINUTOS:
        return f"Error: la duración debe estar entre 1 segundo y {MAX_MINUTOS // 60} horas."
    duracion = _describir_duracion(total_minutos)
    aviso = f"Ha terminado el temporizador de {duracion}" + (f": {motivo}." if motivo else ".")
    descripcion = f"Temporizador de {duracion}" + (f" ({motivo})" if motivo else "")
    fin = GESTOR.programar(total_minutos * 60, aviso, descripcion)
    return f"Temporizador de {duracion} puesto. Sonará a las {fin:%H:%M:%S}."


@REGISTRO.herramienta(
    "Programa un recordatorio a una hora concreta del día. Úsala para peticiones como "
    "'recuérdame a las 18:30 que llame a mi madre'.",
    hora=Parametro("string", "Hora en formato 24 h HH:MM, p. ej. '18:30'"),
    motivo=Parametro("string", "Qué hay que recordar"),
)
def poner_recordatorio(hora: str, motivo: str) -> str:
    try:
        hora_objetivo = datetime.strptime(hora.strip(), "%H:%M").time()
    except ValueError:
        return f"Error: '{hora}' no es una hora válida (formato HH:MM, p. ej. 18:30)."
    ahora = GESTOR.reloj()
    momento = datetime.combine(ahora.date(), hora_objetivo)
    if momento <= ahora:  # si esa hora ya ha pasado hoy, es para mañana
        momento += timedelta(days=1)
    GESTOR.programar(
        (momento - ahora).total_seconds(), f"Recordatorio: {motivo}.", f"Recordatorio ({motivo})"
    )
    cuando = "hoy" if momento.date() == ahora.date() else "mañana"
    return f"Recordatorio programado para {cuando} a las {momento:%H:%M}: {motivo}."


@REGISTRO.herramienta("Dice qué temporizadores y recordatorios hay pendientes.")
def consultar_temporizadores() -> str:
    pendientes = GESTOR.pendientes()
    if not pendientes:
        return "No hay temporizadores ni recordatorios pendientes."
    ahora = GESTOR.reloj()
    # Usamos la DESCRIPCIÓN, no el aviso: medido que "Ha terminado el temporizador..."
    # en esta lista hacía creer al modelo que ya había sonado.
    lineas = [
        f"- {t.descripcion}: sonará a las {t.fin:%H:%M}, "
        f"dentro de {_describir_duracion((t.fin - ahora).total_seconds() / 60)}"
        for t in pendientes
    ]
    return "Pendientes (todavía no han sonado):\n" + "\n".join(lineas)


@REGISTRO.herramienta("Cancela todos los temporizadores y recordatorios pendientes.")
def cancelar_temporizadores() -> str:
    cantidad = GESTOR.cancelar_todos()
    if cantidad == 0:
        return "No había nada que cancelar."
    return f"Cancelados {cantidad} temporizadores o recordatorios."

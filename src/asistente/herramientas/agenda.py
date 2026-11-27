"""Herramientas de la agenda: eventos del calendario y tareas del tablero.

Las fechas y horas las interpreta el CÓDIGO (asistente/fechas.py), no el modelo:
el modelo solo copia lo que dice el usuario ("el viernes", "a las 6 de la tarde").
"""

from collections.abc import Callable
from datetime import date, timedelta

from asistente.agenda import ESTADOS, NOMBRES_ESTADO, Agenda
from asistente.contexto import DIAS, MESES
from asistente.fechas import interpretar_fecha, interpretar_hora
from asistente.herramientas.registro import Parametro, RegistroHerramientas

PERIODOS = {"hoy": 0, "mañana": 1, "semana": 6, "mes": 30}


def _fecha_bonita(iso: str) -> str:
    """'2026-12-04' -> 'viernes 4 de diciembre' (para que el modelo lo diga bien)."""
    f = date.fromisoformat(iso)
    return f"{DIAS[f.weekday()]} {f.day} de {MESES[f.month - 1]}"


def configurar_agenda(
    registro: RegistroHerramientas,
    agenda: Agenda,
    al_cambiar: Callable[[], None] = lambda: None,
    hoy: Callable[[], date] = date.today,
) -> None:
    """Registra las herramientas. `al_cambiar` avisa al HUD para que se actualice."""

    def crear_evento(titulo: str, fecha: str, hora: str | None = None) -> str:
        dia = interpretar_fecha(fecha, hoy())
        if dia is None:
            return (
                f"Error: no entiendo la fecha '{fecha}'. Pide al usuario que la diga de otra forma."
            )
        hora_ok = interpretar_hora(hora) if hora else None
        if hora and hora_ok is None:
            return f"Error: no entiendo la hora '{hora}'."
        agenda.crear_evento(titulo, dia, hora_ok)
        al_cambiar()
        cuando = _fecha_bonita(dia.isoformat()) + (f" a las {hora_ok}" if hora_ok else "")
        return f"Evento «{titulo}» apuntado en el calendario para el {cuando}."

    def consultar_agenda(periodo: str = "semana") -> str:
        inicio = hoy() + timedelta(days=1 if periodo == "mañana" else 0)
        fin = hoy() + timedelta(days=PERIODOS.get(periodo, 6))
        eventos = agenda.eventos_entre(inicio, fin)
        lineas = [f"Eventos ({periodo}):"] if eventos else [f"No hay eventos ({periodo})."]
        for e in eventos:
            lineas.append(
                f"- {_fecha_bonita(e.fecha)}{f' a las {e.hora}' if e.hora else ''}: {e.titulo}"
            )

        sprint = agenda.sprint_actual(hoy())
        pendientes = [
            t for t in agenda.tareas(sprint.id if sprint else None) if t.estado != "hecha"
        ]
        if pendientes:
            lineas.append(f"Tareas sin terminar{f' del {sprint.nombre}' if sprint else ''}:")
            lineas += [f"- {t.titulo} ({NOMBRES_ESTADO[t.estado]})" for t in pendientes]
        return "\n".join(lineas)

    def crear_tarea(titulo: str, sprint: str | None = None) -> str:
        destino = agenda.buscar_sprint(sprint) if sprint else agenda.sprint_actual(hoy())
        if sprint and destino is None:
            return f"Error: no existe ningún sprint llamado '{sprint}'."
        agenda.crear_tarea(titulo, destino.id if destino else None)
        al_cambiar()
        donde = f"en el {destino.nombre}" if destino else "en el tablero"
        return f"Tarea «{titulo}» creada {donde}, en la columna «Por hacer»."

    def mover_tarea(tarea: str, estado: str) -> str:
        encontrada = agenda.buscar_tarea(tarea)
        if encontrada is None:
            return f"Error: no encuentro ninguna tarea parecida a '{tarea}'."
        agenda.mover_tarea(encontrada.id, estado)
        al_cambiar()
        return f"Tarea «{encontrada.titulo}» movida a «{NOMBRES_ESTADO[estado]}»."

    registro.registrar(
        "crear_evento",
        "Apunta un evento o cita en el calendario (médico, cumpleaños, reunión...). Úsala "
        "cuando el usuario pida apuntar, anotar o recordar algo para un DÍA concreto.",
        crear_evento,
        titulo=Parametro("string", "Qué es, p. ej. 'Dentista' o 'Cumpleaños de Laura'"),
        fecha=Parametro(
            "string",
            "El día TAL COMO LO DIGA el usuario: 'mañana', 'el viernes', '15 de diciembre'",
        ),
        hora=Parametro(
            "string", "La hora tal como la diga, p. ej. '17:30' o '6 de la tarde'", requerido=False
        ),
    )
    registro.registrar(
        "consultar_agenda",
        "Dice los eventos del calendario y las tareas pendientes. Úsala cuando pregunte qué "
        "tiene hoy, mañana, esta semana o este mes, o qué le queda por hacer.",
        consultar_agenda,
        periodo=Parametro("string", "Qué periodo mirar", requerido=False, opciones=tuple(PERIODOS)),
    )
    registro.registrar(
        "crear_tarea",
        "Crea una tarea en el tablero de trabajo (estilo Trello), en el sprint actual o en el "
        "que diga el usuario. Úsala para 'añade una tarea', 'crea la tarea...'.",
        crear_tarea,
        titulo=Parametro("string", "La tarea, p. ej. 'Diseñar el logo'"),
        sprint=Parametro(
            "string", "Nombre del sprint, solo si el usuario lo dice", requerido=False
        ),
    )
    registro.registrar(
        "mover_tarea",
        "Cambia una tarea del tablero de columna: por hacer, en curso o hecha. Úsala para "
        "'marca X como hecha', 'empiezo con X', 'pasa X a en curso'.",
        mover_tarea,
        tarea=Parametro("string", "El título de la tarea (o una parte)"),
        estado=Parametro("string", "La columna de destino", opciones=ESTADOS),
    )

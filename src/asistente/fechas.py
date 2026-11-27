"""Entender fechas y horas dichas en español: "mañana", "el viernes", "a las 6 y media".

¿Por qué no dejar que el modelo calcule la fecha? Porque los modelos pequeños
se equivocan mucho con el calendario ("el próximo viernes" -> ¿qué día es?).
Lo mismo que con los segundos del temporizador: el modelo COPIA lo que dice el
usuario y el código, que no se equivoca, hace la cuenta.

Funciones puras (sin reloj real ni internet): reciben "hoy" como parámetro, así
los tests son exactos.
"""

import re
from datetime import date, timedelta

from asistente.comandos import quitar_tildes

DIAS_SEMANA = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
MESES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]  # fmt: skip
NUMEROS = {
    "un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
    "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12,
}  # fmt: skip


def _normalizar(texto: str) -> str:
    texto = quitar_tildes(texto).lower().strip().rstrip(".")
    # Quitamos palabras de relleno del principio: "para el viernes" -> "viernes"
    return re.sub(r"^(para |a )?(el |la |este |esta )?", "", texto).strip()


def _numero(palabra: str) -> int | None:
    return int(palabra) if palabra.isdigit() else NUMEROS.get(palabra)


def interpretar_fecha(texto: str, hoy: date) -> date | None:
    """Convierte una fecha dicha en español en un objeto date (None si no la entiende)."""
    t = _normalizar(texto)

    if t == "hoy":
        return hoy
    if t == "manana":
        return hoy + timedelta(days=1)
    if t == "pasado manana":
        return hoy + timedelta(days=2)

    # "2026-12-15" (formato ISO: el que usa el propio programa)
    if m := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t):
        return _fecha_segura(int(m[1]), int(m[2]), int(m[3]))

    # "dentro de 3 dias", "dentro de dos semanas", "en una semana"
    if m := re.fullmatch(r"(?:dentro de|en) (\w+) (dia|dias|semana|semanas)", t):
        cantidad = _numero(m[1])
        if cantidad is not None:
            return hoy + timedelta(days=cantidad * (7 if m[2].startswith("semana") else 1))

    # "viernes", "proximo viernes", "viernes que viene"
    if m := re.fullmatch(r"(?:proximo |siguiente )?(\w+)(?: que viene)?", t):
        if m[1] in DIAS_SEMANA:
            dias = (DIAS_SEMANA.index(m[1]) - hoy.weekday()) % 7
            return hoy + timedelta(days=dias or 7)  # si hoy es viernes, "el viernes" = el siguiente

    # "15 de diciembre", "15 de diciembre de 2027"
    if m := re.fullmatch(r"(\d{1,2}) de (\w+)(?: de (\d{4}))?", t):
        if m[2] in MESES:
            return _con_ano(int(m[1]), MESES.index(m[2]) + 1, m[3], hoy)

    # "15/12", "15/12/2027", "15-12"
    if m := re.fullmatch(r"(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?", t):
        return _con_ano(int(m[1]), int(m[2]), m[3], hoy)

    return None


def _fecha_segura(ano: int, mes: int, dia: int) -> date | None:
    """date() lanza un error con fechas imposibles (31 de febrero): devolvemos None."""
    try:
        return date(ano, mes, dia)
    except ValueError:
        return None


def _con_ano(dia: int, mes: int, ano_texto: str | None, hoy: date) -> date | None:
    """Si no dicen el año: este año, o el que viene si esa fecha ya ha pasado."""
    if ano_texto:
        ano = int(ano_texto)
        return _fecha_segura(ano + 2000 if ano < 100 else ano, mes, dia)
    fecha = _fecha_segura(hoy.year, mes, dia)
    if fecha and fecha < hoy:
        fecha = _fecha_segura(hoy.year + 1, mes, dia)
    return fecha


def interpretar_hora(texto: str) -> str | None:
    """Convierte una hora dicha en español en "HH:MM" (None si no la entiende).

    "18:30", "18h", "6 de la tarde", "6 y media", "a las 9 de la noche", "mediodia"
    """
    t = quitar_tildes(texto).lower().strip().rstrip(".")
    t = re.sub(r"^(a )?(las |la )?", "", t)
    if t in ("mediodia", "las doce del mediodia"):
        return "12:00"

    m = re.fullmatch(
        # (\d{1,2}|[a-z]+): cifras O letras. Con \w+ (letras Y cifras), "18h" se
        # capturaba entero como "18h" y no era un número válido.
        r"(\d{1,2}|[a-z]+)(?:[:.h](\d{2}))?h?(?: y (media|cuarto))?"
        r"(?: de la (manana|tarde|noche|madrugada))?",
        t,
    )
    if not m or (hora := _numero(m[1])) is None:
        return None
    minutos = int(m[2]) if m[2] else {"media": 30, "cuarto": 15}.get(m[3], 0)
    if m[4] in ("tarde", "noche") and hora < 12:
        hora += 12  # "6 de la tarde" -> 18
    if not (0 <= hora <= 23 and 0 <= minutos <= 59):
        return None
    return f"{hora:02d}:{minutos:02d}"

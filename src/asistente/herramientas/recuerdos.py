"""Herramientas de memoria: recordar, olvidar y consultar lo que se sabe del usuario.

Dependen de la base de datos (que se abre al arrancar), así que se registran
con configurar_recuerdos() en lugar de con el decorador.
"""

from asistente.herramientas.registro import Parametro, RegistroHerramientas
from asistente.memoria import Memoria

SIMILITUD_DUPLICADO = 0.9  # tan parecido a uno existente que es "lo mismo"
SIMILITUD_OLVIDAR = 0.3  # parecido mínimo para estar seguros de qué recuerdo borrar
MAX_LISTADO = 20  # el modelo pequeño se pierde con listas muy largas


def configurar_recuerdos(registro: RegistroHerramientas, memoria: Memoria) -> None:
    """Registra las herramientas de memoria usando esta base de datos."""

    def recordar_dato(dato: str) -> str:
        parecido = memoria.buscar(dato, maximo=1, umbral=SIMILITUD_DUPLICADO)
        if parecido:
            return f"Ya lo tenía guardado: {parecido[0].recuerdo.texto}"
        memoria.guardar(dato)
        return f"Guardado en la memoria: {dato}"

    def olvidar_dato(que: str) -> str:
        candidatos = memoria.buscar(que, maximo=1, umbral=SIMILITUD_OLVIDAR)
        if not candidatos:
            return f"No encuentro ningún recuerdo sobre '{que}'."
        recuerdo = candidatos[0].recuerdo
        memoria.borrar(recuerdo.id)
        return f"He olvidado: {recuerdo.texto}"

    def consultar_memoria() -> str:
        recuerdos = memoria.listar()
        if not recuerdos:
            return "La memoria está vacía: todavía no sé nada del usuario."
        lineas = [f"- {r.texto}" for r in recuerdos[-MAX_LISTADO:]]  # los más recientes
        return f"Lo que sé del usuario ({len(recuerdos)} recuerdos):\n" + "\n".join(lineas)

    registro.registrar(
        "recordar_dato",
        "Guarda en la memoria a largo plazo un dato sobre el usuario para recordarlo en el "
        "futuro. Úsala cuando el usuario diga 'recuerda que...', 'apunta que...' o cuente "
        "algo personal importante (gustos, nombres, fechas, alergias...).",
        recordar_dato,
        dato=Parametro(
            "string",
            "El dato en tercera persona y completo, p. ej. 'El usuario es alérgico a las nueces'",
        ),
    )
    registro.registrar(
        "olvidar_dato",
        "Borra de la memoria un dato sobre el usuario. Úsala cuando pida olvidar algo.",
        olvidar_dato,
        # Ojo: no se puede llamar "descripcion", porque registrar() ya tiene un
        # argumento con ese nombre y Python recibiría dos valores para él.
        que=Parametro("string", "Qué hay que olvidar, p. ej. 'la alergia'"),
    )
    registro.registrar(
        "consultar_memoria",
        "Lista todo lo que recuerdas del usuario. Úsala cuando pregunte qué sabes de él.",
        consultar_memoria,
    )

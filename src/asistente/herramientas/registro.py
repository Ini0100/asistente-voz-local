"""Registro de herramientas: qué puede pedir el LLM y cómo se ejecuta de forma segura.

Principios de seguridad (importantes en cualquier sistema con IA):
    1. LISTA BLANCA: el modelo solo puede usar las herramientas registradas aquí.
    2. El modelo NUNCA ejecuta nada: solo PIDE. Nuestro código valida y decide.
    3. Los argumentos que manda el modelo no son de fiar (puede inventarlos):
       se validan antes de usarlos.
    4. Un fallo en una herramienta nunca tumba el asistente: se convierte en un
       mensaje de error que el modelo puede explicar al usuario.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


def _a_booleano(valor: Any) -> bool:
    """¡Cuidado! bool("false") es True en Python (todo texto no vacío es "verdadero")."""
    if isinstance(valor, bool):
        return valor
    return str(valor).strip().lower() in ("true", "1", "si", "sí", "yes")


# Tipos de JSON Schema que aceptamos -> función de Python que convierte a ese tipo
_CONVERSORES: dict[str, Callable[[Any], Any]] = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": _a_booleano,
}


@dataclass(frozen=True)
class Parametro:
    """Un parámetro de una herramienta, tal y como se lo describimos al modelo."""

    tipo: str  # "string", "integer", "number" o "boolean"
    descripcion: str
    requerido: bool = True
    opciones: tuple[str, ...] | None = None  # si solo admite ciertos valores


@dataclass
class Herramienta:
    nombre: str
    descripcion: str
    parametros: dict[str, Parametro]
    funcion: Callable[..., str]

    def esquema(self) -> dict:
        """Descripción en formato JSON Schema: lo ÚNICO que el modelo ve de ella."""
        propiedades = {}
        for nombre, p in self.parametros.items():
            propiedad = {"type": p.tipo, "description": p.descripcion}
            if p.opciones:
                propiedad["enum"] = list(p.opciones)
            propiedades[nombre] = propiedad
        return {
            "type": "function",
            "function": {
                "name": self.nombre,
                "description": self.descripcion,
                "parameters": {
                    "type": "object",
                    "properties": propiedades,
                    "required": [n for n, p in self.parametros.items() if p.requerido],
                },
            },
        }


@dataclass
class RegistroHerramientas:
    _herramientas: dict[str, Herramienta] = field(default_factory=dict)

    def herramienta(self, descripcion: str, **parametros: Parametro):
        """Decorador que registra una función como herramienta.

        Uso:
            @registro.herramienta(
                "Dice la hora en una ciudad.",
                ciudad=Parametro("string", "Nombre de la ciudad"),
            )
            def hora_en(ciudad: str) -> str: ...

        Un decorador es una función que recibe otra función y hace algo con
        ella (aquí: apuntarla en el registro). La @ es solo una forma corta de
        escribir:  hora_en = registro.herramienta(...)(hora_en)
        """

        def decorador(funcion: Callable[..., str]) -> Callable[..., str]:
            self.registrar(funcion.__name__, descripcion, funcion, **parametros)
            return funcion  # devolvemos la función intacta: se puede seguir usando

        return decorador

    def registrar(
        self, nombre: str, descripcion: str, funcion: Callable[..., str], **parametros: Parametro
    ) -> None:
        """Registra una herramienta sin decorador.

        Útil cuando la herramienta depende de la configuración y no se puede
        definir al importar el módulo (p. ej. la lista de aplicaciones permitidas).
        Si ya existía una con ese nombre, se sustituye.
        """
        self._herramientas[nombre] = Herramienta(
            nombre=nombre, descripcion=descripcion, parametros=parametros, funcion=funcion
        )

    def esquemas(self) -> list[dict]:
        """Las descripciones de todas las herramientas, para enviárselas al modelo."""
        return [h.esquema() for h in self._herramientas.values()]

    def nombres(self) -> list[str]:
        return list(self._herramientas)

    def ejecutar(self, nombre: str, argumentos: dict | None) -> str:
        """Ejecuta una herramienta pedida por el modelo. SIEMPRE devuelve texto."""
        herramienta = self._herramientas.get(nombre)
        if herramienta is None:
            return f"Error: no existe ninguna herramienta llamada '{nombre}'."

        try:
            argumentos_validos = self._validar(herramienta, argumentos or {})
        except ValueError as error:
            return f"Error en los argumentos de {nombre}: {error}"

        try:
            return str(herramienta.funcion(**argumentos_validos))
        except Exception as error:  # cualquier fallo -> mensaje, nunca un cuelgue
            return f"Error al ejecutar {nombre}: {error}"

    @staticmethod
    def _validar(herramienta: Herramienta, argumentos: dict) -> dict:
        """Comprueba y limpia los argumentos que ha mandado el modelo."""
        limpios = {}
        for nombre, parametro in herramienta.parametros.items():
            if nombre not in argumentos or argumentos[nombre] in (None, ""):
                if parametro.requerido:
                    raise ValueError(f"falta el parámetro obligatorio '{nombre}'")
                continue
            try:
                # Los modelos a veces mandan "3" en vez de 3: lo convertimos
                valor = _CONVERSORES[parametro.tipo](argumentos[nombre])
            except (TypeError, ValueError):
                raise ValueError(f"'{nombre}' debería ser de tipo {parametro.tipo}") from None
            if parametro.opciones and valor not in parametro.opciones:
                raise ValueError(f"'{nombre}' debe ser uno de: {', '.join(parametro.opciones)}")
            limpios[nombre] = valor
        # Los argumentos que el modelo se haya inventado (no están en la lista) se ignoran
        return limpios


# El registro global del asistente: cada módulo de herramientas se apunta aquí
REGISTRO = RegistroHerramientas()

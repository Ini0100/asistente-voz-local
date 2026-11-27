"""Ejemplo didáctico: cómo funciona el "tool calling" (uso de herramientas).

Ejecútalo con:   python ejemplos/herramientas_basico.py

Le damos al modelo UNA herramienta: tirar un dado. El modelo no puede generar
números aleatorios de verdad (solo predice texto), así que si le pedimos
tirar un dado, debería PEDIRNOS que usemos la herramienta.

El flujo tiene 3 pasos:
    1. Enviamos la pregunta + la DESCRIPCIÓN de las herramientas disponibles.
    2. El modelo responde con una PETICIÓN de herramienta (no con texto).
       Nosotros ejecutamos la función de verdad y le enviamos el resultado.
    3. El modelo lee el resultado y redacta la respuesta final.
"""

import json
import random

import ollama

MODELO = "gemma4:e2b"


# ------------------------------------------------------------ La función real
def tirar_dado(caras: int = 6) -> str:
    """Esto es Python normal: el modelo nunca lo ejecuta, solo nos pide que lo hagamos."""
    return str(random.randint(1, caras))


# --------------------------------------------- Lo que el MODELO ve de ella
# Una descripción en formato "JSON Schema": nombre, para qué sirve y qué
# parámetros acepta. El modelo decide si usarla SOLO leyendo este texto,
# así que una buena descripción es tan importante como el código.
HERRAMIENTA_DADO = {
    "type": "function",
    "function": {
        "name": "tirar_dado",
        "description": "Tira un dado y devuelve el número que ha salido.",
        "parameters": {
            "type": "object",
            "properties": {
                "caras": {
                    "type": "integer",
                    "description": "Número de caras del dado (6 por defecto)",
                }
            },
            "required": [],
        },
    },
}


def preguntar(pregunta: str) -> None:
    print(f"\n👤 {pregunta}")
    mensajes = [{"role": "user", "content": pregunta}]

    # ---- Paso 1: pregunta + herramientas disponibles
    respuesta = ollama.chat(model=MODELO, messages=mensajes, tools=[HERRAMIENTA_DADO], think=False)

    if not respuesta.message.tool_calls:
        print(f"🤖 (sin herramientas) {respuesta.message.content}")
        return

    # ---- Paso 2: el modelo PIDE usar herramientas; nosotros las ejecutamos
    mensajes.append(respuesta.message)  # guardamos su petición en la conversación
    for llamada in respuesta.message.tool_calls:
        nombre = llamada.function.name
        argumentos = llamada.function.arguments  # un diccionario, p. ej. {"caras": 20}
        print(f"🔧 El modelo pide: {nombre}({json.dumps(argumentos)})")

        resultado = (
            tirar_dado(**argumentos) if nombre == "tirar_dado" else "Herramienta desconocida"
        )
        print(f"⚙️  Python ejecuta y devuelve: {resultado}")
        # El resultado vuelve al modelo como un mensaje con rol "tool"
        mensajes.append({"role": "tool", "content": resultado, "tool_name": nombre})

    # ---- Paso 3: el modelo redacta la respuesta usando el resultado
    final = ollama.chat(model=MODELO, messages=mensajes, think=False)
    print(f"🤖 {final.message.content}")


if __name__ == "__main__":
    preguntar("Tira un dado de 20 caras, por favor.")
    preguntar("¿De qué color es el cielo?")  # aquí NO debería usar la herramienta

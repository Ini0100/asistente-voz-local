"""Ejemplo didáctico: embeddings y similitud coseno.

Ejecútalo con:   python ejemplos/embeddings.py

Un EMBEDDING convierte un texto en una lista de números (aquí, 768) que
representa su SIGNIFICADO. Textos con significado parecido dan listas parecidas,
aunque no compartan ninguna palabra.

Para medir lo "parecidas" que son dos listas usamos la SIMILITUD COSENO:
imagina cada lista como una flecha en un espacio de 768 dimensiones. Si las
dos flechas apuntan en la misma dirección, el coseno del ángulo que forman es
1; si son perpendiculares (nada que ver), es 0.
"""

import numpy as np
import ollama

MODELO = "embeddinggemma"

RECUERDOS = [
    "El usuario es alérgico a los frutos secos",
    "El perro del usuario se llama Toby",
    "El usuario trabaja como desarrollador de videojuegos",
    "El cumpleaños del usuario es el 14 de marzo",
]
# En el MISMO orden que RECUERDOS: la pregunta i se responde con el recuerdo i
PREGUNTAS = [
    "¿Qué puedo cenar esta noche?",
    "¿Cómo se llama mi mascota?",
    "¿A qué me dedico?",
    "¿Cuándo es mi cumpleaños?",
]

# EmbeddingGemma rinde mejor si le decimos qué es cada texto (lo recomienda su
# documentación): una PREGUNTA que busca, o un DOCUMENTO donde buscar.
PREFIJO_PREGUNTA = "task: search result | query: "
PREFIJO_DOCUMENTO = "title: none | text: "


def similitud_coseno(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Similitud coseno entre cada fila de `a` y cada fila de `b`.

    coseno = (a · b) / (|a| · |b|)
    Si primero "normalizamos" cada vector (lo dividimos por su longitud para
    que mida 1), el coseno es simplemente el producto escalar: a @ b.T
    """
    a = a / np.linalg.norm(a, axis=1, keepdims=True)
    b = b / np.linalg.norm(b, axis=1, keepdims=True)
    return a @ b.T  # @ es la multiplicación de matrices: todas las parejas de golpe


def vectores(textos: list[str]) -> np.ndarray:
    return np.array(ollama.embed(model=MODELO, input=textos).embeddings)


def mostrar(titulo: str, preguntas: np.ndarray, recuerdos: np.ndarray) -> None:
    print(f"\n=== {titulo} ===")
    similitudes = similitud_coseno(preguntas, recuerdos)
    aciertos = 0
    for i, pregunta in enumerate(PREGUNTAS):
        fila = similitudes[i]
        mejor = int(fila.argmax())  # argmax: la posición del valor más alto
        aciertos += mejor == i  # en este ejemplo, la pregunta i va con el recuerdo i
        barras = "  ".join(f"{s:.2f}" for s in fila)
        print(f"{barras}   {pregunta}  ->  {RECUERDOS[mejor]}")
    print(f"Aciertos: {aciertos}/{len(PREGUNTAS)}")


if __name__ == "__main__":
    print(f"Cada texto se convierte en {len(vectores(['hola'])[0])} números.")
    print("Columnas = recuerdos:", " | ".join(f"[{i}] {r}" for i, r in enumerate(RECUERDOS)))

    mostrar("Sin prefijos", vectores(PREGUNTAS), vectores(RECUERDOS))
    mostrar(
        "Con prefijos (pregunta / documento)",
        vectores([PREFIJO_PREGUNTA + p for p in PREGUNTAS]),
        vectores([PREFIJO_DOCUMENTO + r for r in RECUERDOS]),
    )

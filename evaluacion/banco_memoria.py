"""Banco de pruebas de la memoria: ¿encuentra los recuerdos correctos?

Ejecútalo con:   python evaluacion/banco_memoria.py

Usa el modelo de embeddings REAL con una base de datos temporal (en RAM: no
toca tus recuerdos de verdad). Para varios umbrales mide:
    - ACIERTOS: preguntas cuyo recuerdo correcto aparece entre los inyectados.
    - RUIDO: recuerdos inyectados en preguntas que no necesitan ninguno.
Así elegimos el umbral con datos: el que acierta mucho con poco ruido.
"""

import sys

from asistente.config import cargar_config
from asistente.memoria import Embebedor, Memoria

RECUERDOS = [
    "El usuario es alérgico a los frutos secos",
    "El perro del usuario se llama Toby",
    "El usuario trabaja como desarrollador de videojuegos",
    "El cumpleaños del usuario es el 14 de marzo",
    "La pareja del usuario se llama Laura",
    "El usuario juega al League of Legends con sus amigos los viernes",
    "El usuario está aprendiendo Python con un proyecto de asistente de voz",
    "Al usuario no le gusta el café, prefiere el té verde",
    "El usuario vive en Zaragoza",
    "El coche del usuario es un Seat León gris",
    "El usuario va al gimnasio los lunes y los miércoles",
    "La serie favorita del usuario es Vision Quest",
]

# (pregunta, índice del recuerdo que debería encontrar, o None si ninguno)
CASOS: list[tuple[str, int | None]] = [
    ("¿Qué puedo cenar esta noche?", 0),
    ("¿Le puedo echar almendras a la ensalada?", 0),
    ("¿Cómo se llama mi mascota?", 1),
    ("¿Cuándo debería sacar a pasear al perro?", 1),
    ("¿A qué me dedico?", 2),
    ("¿Cuándo es mi cumpleaños?", 3),
    ("¿Qué le regalo a mi novia?", 4),
    ("¿Qué plan tengo para el viernes?", 5),
    ("¿Qué me tomo para desayunar?", 7),
    ("¿Dónde vivo?", 8),
    ("¿De qué color es mi coche?", 9),
    ("¿Hoy toca entrenar?", 10),
    ("Recomiéndame algo para ver esta noche", 11),
    # --- No necesitan ningún recuerdo
    ("Cuéntame un chiste", None),
    ("¿Cuál es la capital de Francia?", None),
    ("¿Cuánto es dos más dos?", None),
    ("Sube el volumen", None),
    ("¿Quién fue Nikola Tesla?", None),
]
UMBRALES = [0.10, 0.15, 0.20, 0.25, 0.30, 0.35]
MAXIMO = 3


def main() -> None:
    config = cargar_config()
    embebedor = Embebedor(config.memoria.modelo_embeddings)
    memoria = Memoria(":memory:", embebedor.documentos, embebedor.consulta)
    for texto in RECUERDOS:
        memoria.guardar(texto)

    # Buscamos una sola vez sin umbral y luego "aplicamos" cada umbral a mano
    busquedas = {p: memoria.buscar(p, maximo=MAXIMO) for p, _ in CASOS}

    print(f"Modelo: {config.memoria.modelo_embeddings} · {len(RECUERDOS)} recuerdos\n")
    print("Mejor coincidencia de cada pregunta:")
    for pregunta, esperado in CASOS:
        mejor = busquedas[pregunta][0]
        correcto = esperado is not None and mejor.recuerdo.id == esperado + 1
        marca = "✓" if correcto else ("·" if esperado is None else "✗")
        print(f"  {marca} {mejor.similitud:.2f}  {pregunta}  ->  {mejor.recuerdo.texto}")

    necesitan = [c for c in CASOS if c[1] is not None]
    no_necesitan = [c for c in CASOS if c[1] is None]
    print(f"\n{'umbral':>7} {'aciertos':>10} {'ruido':>16}")
    for umbral in UMBRALES:
        aciertos = sum(
            any(r.recuerdo.id == esperado + 1 for r in busquedas[p] if r.similitud >= umbral)
            for p, esperado in necesitan
        )
        ruido = sum(sum(1 for r in busquedas[p] if r.similitud >= umbral) for p, _ in no_necesitan)
        print(
            f"{umbral:>7.2f} {aciertos:>5}/{len(necesitan):<4} "
            f"{ruido:>5} recuerdos sobrantes en {len(no_necesitan)} preguntas"
        )
    memoria.cerrar()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

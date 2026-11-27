"""Banco de pruebas del enrutador: ¿elige bien las herramientas?

Ejecútalo con:
    python evaluacion/banco_herramientas.py
    python evaluacion/banco_herramientas.py --modelo qwen3.5:2b --repeticiones 5

Usa el modelo REAL, pero NO ejecuta ninguna herramienta: solo mide qué
herramienta PIDE el enrutador para cada pregunta y la compara con la esperada.

Esto es una "evaluación" (eval): la forma de comparar modelos o prompts con
datos en lugar de impresiones. Los modelos son aleatorios (temperatura > 0),
por eso cada pregunta se repite varias veces.
"""

import argparse
import sys
import time
from collections import defaultdict
from dataclasses import replace

from asistente.agenda import Agenda
from asistente.cerebro import Cerebro
from asistente.config import cargar_config
from asistente.herramientas import REGISTRO, configurar_herramientas
from asistente.herramientas.agenda import configurar_agenda
from asistente.herramientas.recuerdos import configurar_recuerdos
from asistente.memoria import Embebedor, Memoria

# (pregunta, herramienta esperada o None si no debe usar ninguna)
CASOS: list[tuple[str, str | None]] = [
    # --- El tiempo
    ("¿Qué tiempo hará mañana?", "obtener_tiempo"),
    ("¿Necesito paraguas hoy en Bilbao?", "obtener_tiempo"),
    ("¿Hace frío en Sevilla?", "obtener_tiempo"),
    ("¿Qué tiempo hace?", "obtener_tiempo"),
    # --- Aplicaciones
    ("Abre la calculadora", "abrir_aplicacion"),
    ("Ponme YouTube", "abrir_aplicacion"),
    ("Abre el navegador, por favor", "abrir_aplicacion"),
    # --- Volumen
    ("Sube el volumen", "ajustar_volumen"),
    ("Silencia el ordenador", "ajustar_volumen"),
    ("Pon el volumen al cincuenta por ciento", "ajustar_volumen"),
    # --- Temporizadores y recordatorios
    ("Avísame en diez minutos", "poner_temporizador"),
    ("Avísame en treinta segundos", "poner_temporizador"),
    ("Pon un temporizador de media hora para la pizza", "poner_temporizador"),
    ("Recuérdame a las seis y media que llame a mi madre", "poner_recordatorio"),
    ("¿Qué temporizadores tengo?", "consultar_temporizadores"),
    ("Cancela los temporizadores", "cancelar_temporizadores"),
    # --- Wikipedia
    ("¿Cuál es el avión más rápido de la historia?", "buscar_wikipedia"),
    ("¿En qué año se construyó la Torre Eiffel?", "buscar_wikipedia"),
    ("¿Quién fue Nikola Tesla?", "buscar_wikipedia"),
    # --- Mapa
    ("Enséñame dónde está Tokio", "mostrar_en_mapa"),
    ("Muéstrame Francia en el mapa", "mostrar_en_mapa"),
    ("¿Dónde está la Torre Eiffel?", "mostrar_en_mapa"),
    # --- Pantalla
    ("Cierra el chat", "controlar_interfaz"),
    ("Quita el relieve del mapa", "controlar_interfaz"),
    ("Abre el tablero de tareas", "controlar_interfaz"),
    # --- Agenda
    ("Apunta que el viernes tengo dentista a las cinco", "crear_evento"),
    ("Anota el cumpleaños de Laura el 15 de diciembre", "crear_evento"),
    ("¿Qué tengo esta semana?", "consultar_agenda"),
    ("Crea una tarea para diseñar el logo", "crear_tarea"),
    ("Marca la tarea del logo como hecha", "mover_tarea"),
    # --- Memoria
    ("Recuerda que mi color favorito es el azul", "recordar_dato"),
    ("Apunta que mi perro se llama Toby", "recordar_dato"),
    ("¿Qué sabes de mí?", "consultar_memoria"),
    ("¿Qué recuerdas sobre mí?", "consultar_memoria"),
    ("Olvida lo de la alergia", "olvidar_dato"),
    ("Borra de tu memoria lo de mi perro", "olvidar_dato"),
    # --- NO deben usar herramientas
    ("Hola, ¿qué tal estás?", None),
    ("Cuéntame un chiste", None),
    ("¿Qué hora es?", None),  # está en el contexto: no hace falta herramienta
    ("¿Cuánto es dos más dos?", None),
    ("Gracias, eso es todo", None),
]


def main() -> None:
    argumentos = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    argumentos.add_argument("--modelo", help="modelo de Ollama (por defecto, el de settings.toml)")
    argumentos.add_argument("--repeticiones", type=int, default=3)
    opciones = argumentos.parse_args()

    config = cargar_config()
    llm = replace(config.llm, modelo=opciones.modelo) if opciones.modelo else config.llm
    configurar_herramientas(config.herramientas)
    # Memoria temporal en RAM: solo hace falta para registrar sus herramientas
    embebedor = Embebedor(config.memoria.modelo_embeddings)
    configurar_recuerdos(REGISTRO, Memoria(":memory:", embebedor.documentos, embebedor.consulta))
    configurar_agenda(REGISTRO, Agenda(":memory:"))  # agenda temporal: no toca la tuya
    cerebro = Cerebro(llm, "", herramientas=REGISTRO, ciudad=config.herramientas.ciudad)
    cerebro.precalentar()

    print(f"Modelo: {llm.modelo} · {len(CASOS)} preguntas × {opciones.repeticiones} repeticiones\n")
    aciertos_por_grupo: dict[str, list[bool]] = defaultdict(list)
    tiempos: list[float] = []
    fallos: list[str] = []

    for pregunta, esperada in CASOS:
        resultados = []
        for _ in range(opciones.repeticiones):
            inicio = time.perf_counter()
            llamadas = cerebro.decidir_herramientas(pregunta)
            tiempos.append(time.perf_counter() - inicio)
            elegida = llamadas[0]["function"]["name"] if llamadas else None
            acierto = elegida == esperada
            resultados.append(acierto)
            if not acierto:
                fallos.append(f"  «{pregunta}» -> {elegida} (esperada: {esperada})")
        grupo = esperada or "(ninguna)"
        aciertos_por_grupo[grupo].extend(resultados)
        marcas = "".join("✓" if r else "✗" for r in resultados)
        print(f"{marcas}  {pregunta}")

    total = [r for lista in aciertos_por_grupo.values() for r in lista]
    print("\nAciertos por herramienta:")
    for grupo, lista in sorted(aciertos_por_grupo.items()):
        print(f"  {sum(lista):>2}/{len(lista):<2} {grupo}")
    print(f"\nTOTAL: {sum(total)}/{len(total)} ({100 * sum(total) / len(total):.0f} %)")
    print(f"Tiempo medio de decisión: {sum(tiempos) / len(tiempos):.2f} s")
    if fallos:
        print("\nFallos:")
        print("\n".join(fallos))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # para los ✓ y ✗ en cualquier terminal
    main()

"""Configuración del registro (logging): dónde se guardan los avisos y errores.

En la aplicación de escritorio NO hay consola: un print() no se ve en ningún
sitio. Por eso usamos `logging`, que escribe en data/asistente.log. Si algo
falla, ese archivo es lo primero que hay que mirar.

Niveles (de menos a más grave): DEBUG < INFO < WARNING < ERROR < CRITICAL.
"""

import logging
from logging.handlers import RotatingFileHandler

from asistente.config import RAIZ_PROYECTO

RUTA_LOG = RAIZ_PROYECTO / "data" / "asistente.log"


def configurar_registros(consola: bool) -> None:
    RUTA_LOG.parent.mkdir(parents=True, exist_ok=True)
    # "Rotatorio": cuando el archivo llega a 1 MB, se renombra a .log.1 y se
    # empieza otro. Así nunca crece sin límite (se guardan 3 como máximo).
    archivo = RotatingFileHandler(RUTA_LOG, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    archivo.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s [%(name)s] %(message)s"))
    manejadores: list[logging.Handler] = [archivo]
    if consola:
        en_consola = logging.StreamHandler()
        en_consola.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
        manejadores.append(en_consola)
    logging.basicConfig(level=logging.INFO, handlers=manejadores, force=True)
    # Las librerías externas solo nos interesan si avisan de algo grave
    for ruidosa in ("httpx", "urllib3", "faster_whisper", "pywebview"):
        logging.getLogger(ruidosa).setLevel(logging.WARNING)

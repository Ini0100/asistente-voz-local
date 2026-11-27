"""Crea el icono del asistente y sus accesos directos (escritorio y menú Inicio).

Ejecútalo una vez, con el entorno activado:
    python scripts/instalar_acceso_directo.py

Después podrás abrir el HUD con doble clic, o escribiendo el nombre del
asistente en el buscador de Windows. Sin terminal y sin activar nada: el acceso
directo apunta a .venv\\Scripts\\asistente-hud.exe, que ya sabe qué Python usar.

Para quitar los accesos directos, bórralos como cualquier otro archivo.
"""

import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

RAIZ = Path(__file__).resolve().parents[1]
RUTA_ICONO = RAIZ / "src" / "asistente" / "hud" / "icono.ico"
EJECUTABLE = RAIZ / ".venv" / "Scripts" / "asistente-hud.exe"
CIAN = (62, 232, 255)


def dibujar_icono(tamano: int = 256) -> Image.Image:
    """El núcleo del HUD en miniatura: anillos cian y un corazón brillante."""
    imagen = Image.new("RGBA", (tamano, tamano), (0, 0, 0, 0))
    d = ImageDraw.Draw(imagen)
    c = tamano / 2

    def circulo(radio, **estilo):
        d.ellipse((c - radio, c - radio, c + radio, c + radio), **estilo)

    circulo(tamano * 0.49, fill=(2, 12, 20, 255), outline=(*CIAN, 120), width=4)
    # Arcos segmentados, como el anillo del HUD
    for inicio in range(0, 360, 120):
        caja = (tamano * 0.12, tamano * 0.12, tamano * 0.88, tamano * 0.88)
        d.arc(caja, inicio, inicio + 80, fill=(*CIAN, 230), width=int(tamano * 0.05))
    circulo(tamano * 0.27, outline=(*CIAN, 160), width=3)

    # El brillo: un círculo desenfocado debajo de uno nítido
    brillo = Image.new("RGBA", imagen.size, (0, 0, 0, 0))
    ImageDraw.Draw(brillo).ellipse(
        (c - tamano * 0.2, c - tamano * 0.2, c + tamano * 0.2, c + tamano * 0.2), fill=(*CIAN, 255)
    )
    imagen = Image.alpha_composite(imagen, brillo.filter(ImageFilter.GaussianBlur(tamano * 0.06)))
    d = ImageDraw.Draw(imagen)
    circulo(tamano * 0.09, fill=(235, 253, 255, 255))
    return imagen


def crear_acceso(carpeta: Path, nombre: str) -> Path:
    """Crea un .lnk usando PowerShell y el objeto COM de Windows "WScript.Shell"."""
    ruta = carpeta / f"{nombre}.lnk"
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:ACC_RUTA);"
        "$s.TargetPath = $env:ACC_DESTINO;"
        "$s.WorkingDirectory = $env:ACC_CARPETA;"
        "$s.IconLocation = $env:ACC_ICONO;"
        "$s.Description = 'Asistente virtual por voz (HUD)';"
        "$s.Save()"
    )
    # Pasamos las rutas como variables de entorno y no dentro del texto del
    # script: así una ruta con comillas o caracteres raros no puede romperlo.
    entorno = {
        **__import__("os").environ,
        "ACC_RUTA": str(ruta),
        "ACC_DESTINO": str(EJECUTABLE),
        "ACC_CARPETA": str(RAIZ),
        "ACC_ICONO": str(RUTA_ICONO),
    }
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, env=entorno)
    return ruta


# Códigos de Windows para sus carpetas especiales ("CSIDL")
CARPETAS = {"Desktop": 0x10, "Programs": 0x02}  # escritorio y menú Inicio > Programas


def carpeta_especial(nombre: str) -> Path:
    """Escritorio o menú Inicio (pueden estar en OneDrive: se lo preguntamos a Windows).

    Primera versión: se lo preguntaba a PowerShell y leía su respuesta como
    texto... y la Ñ de "IÑIGO" llegaba como "I�IGO" (dos programas usando
    codificaciones distintas). Ahora llamamos DIRECTAMENTE a Windows con ctypes
    y su función Unicode (la "W" final = wide, Unicode): ningún carácter se pierde.
    """
    import ctypes

    buffer = ctypes.create_unicode_buffer(260)  # 260 = longitud máxima de ruta clásica
    ctypes.windll.shell32.SHGetFolderPathW(None, CARPETAS[nombre], None, 0, buffer)
    return Path(buffer.value)


def main() -> None:
    if not EJECUTABLE.exists():
        sys.exit(f"No existe {EJECUTABLE}. Ejecuta antes: pip install -e .")

    sys.path.insert(0, str(RAIZ / "src"))
    from asistente.config import cargar_config

    nombre = cargar_config().nombre

    icono = dibujar_icono()
    icono.save(RUTA_ICONO, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"Icono creado: {RUTA_ICONO}")

    for carpeta in ("Desktop", "Programs"):  # escritorio y menú Inicio
        print(f"Acceso directo creado: {crear_acceso(carpeta_especial(carpeta), nombre)}")


if __name__ == "__main__":
    main()

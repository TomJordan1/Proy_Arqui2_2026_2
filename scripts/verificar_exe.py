"""Comprueba el formato y los recursos indispensables del artefacto de Windows."""

import struct
import sys
from pathlib import Path

from PyInstaller.archive.readers import CArchiveReader


def verificar_exe(ruta: Path) -> None:
    with ruta.open("rb") as exe:
        if exe.read(2) != b"MZ":
            raise ValueError("El archivo generado no es un ejecutable de Windows.")
        exe.seek(60)
        exe.seek(struct.unpack("<I", exe.read(4))[0])
        if exe.read(6) != b"PE\0\0\x64\x86":
            raise ValueError("El archivo generado no es un ejecutable x64.")

    contenido = {nombre.replace("\\", "/") for nombre in CArchiveReader(str(ruta)).toc}
    requeridos = {
        "main",
        "python312.dll",
        "public/tiku_logo.svg",
        "public/icons/tukituki.svg",
        "PySide6/plugins/platforms/qwindows.dll",
    }
    faltan = requeridos - contenido
    if faltan:
        raise ValueError("Faltan recursos en TIKU.exe: " + ", ".join(sorted(faltan)))


if __name__ == "__main__":
    verificar_exe(Path(sys.argv[1]))

"""Destinos de impresión: la impresora de Windows (RAW) o una carpeta, para probar."""

import itertools
from datetime import datetime
from pathlib import Path


class Windows:
    """Manda los bytes ESC/POS tal cual al spooler de Windows, sin pasar por el driver gráfico."""

    def __init__(self, nombre: str) -> None:
        self.nombre = nombre

    def imprimir(self, datos: bytes) -> None:
        import win32print  # solo existe en Windows

        manejador = win32print.OpenPrinter(self.nombre)
        try:
            win32print.StartDocPrinter(manejador, 1, ("Zuqui's", None, "RAW"))
            try:
                win32print.StartPagePrinter(manejador)
                win32print.WritePrinter(manejador, datos)
                win32print.EndPagePrinter(manejador)
            finally:
                win32print.EndDocPrinter(manejador)
        finally:
            win32print.ClosePrinter(manejador)


class Archivo:
    """Guarda cada ticket como .bin en una carpeta (desarrollo sin impresora)."""

    def __init__(self, carpeta: Path) -> None:
        self.carpeta = Path(carpeta)
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self._n = itertools.count(1)

    def imprimir(self, datos: bytes) -> None:
        nombre = f"{datetime.now():%Y%m%d-%H%M%S}-{next(self._n):04d}.bin"
        (self.carpeta / nombre).write_bytes(datos)

"""Versión instalada. La escribe el armado del instalador en app/VERSION a partir de la etiqueta
de la versión (v1.2.0 → 1.2.0); en desarrollo no existe y vale 0.0.0-dev."""

from pathlib import Path

SIN_VERSION = "0.0.0-dev"


def leer_version(ruta: Path) -> str:
    try:
        return ruta.read_text(encoding="utf-8").strip() or SIN_VERSION
    except FileNotFoundError:
        return SIN_VERSION


VERSION = leer_version(Path(__file__).resolve().parent / "VERSION")

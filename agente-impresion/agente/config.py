"""Configuración del programa de impresión, en un archivo .ini que deja el instalador."""

import configparser
import os
from dataclasses import dataclass
from pathlib import Path

RUTA_POR_DEFECTO = Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Zuquis" / "agente.ini"


@dataclass(frozen=True)
class Config:
    url_api: str
    token: str
    impresora: str
    modo: str = "windows"  # "windows" imprime de verdad; "archivo" guarda los tickets (pruebas)
    carpeta_archivo: Path = Path("tickets")
    intervalo: float = 1.5


def leer(ruta: Path = RUTA_POR_DEFECTO) -> Config:
    ini = configparser.ConfigParser()
    if not ini.read(ruta, encoding="utf-8"):
        raise FileNotFoundError(f"No existe la configuración {ruta}")
    s = ini["agente"]
    modo = s.get("modo", "windows")
    if modo not in ("windows", "archivo"):
        raise ValueError(f"modo debe ser 'windows' o 'archivo', no '{modo}'")
    return Config(
        url_api=s["url_api"].rstrip("/"),
        token=s["token"],
        impresora=s.get("impresora", ""),
        modo=modo,
        carpeta_archivo=Path(s.get("carpeta_archivo", "tickets")),
        intervalo=s.getfloat("intervalo", 1.5),
    )

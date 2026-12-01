"""zuquis-impresion [--config RUTA]: imprime en la impresora POS los tickets de la cola."""

import argparse
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from agente import config as configuracion
from agente.api import ApiCola
from agente.bucle import correr
from agente.impresoras import Archivo, Windows


def main() -> None:
    parser = argparse.ArgumentParser(prog="zuquis-impresion", description=__doc__)
    parser.add_argument("--config", type=Path, default=configuracion.RUTA_POR_DEFECTO)
    args = parser.parse_args()
    c = configuracion.leer(args.config)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            RotatingFileHandler(
                args.config.parent / "agente.log",
                maxBytes=1_000_000,
                backupCount=3,
                encoding="utf-8",
            ),
            logging.StreamHandler(),
        ],
    )
    # Cada consulta a la API no va al registro: solo lo impreso y los errores.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    impresora = Windows(c.impresora) if c.modo == "windows" else Archivo(c.carpeta_archivo)
    logging.getLogger("agente").info("Iniciado: %s → %s (%s)", c.url_api, c.impresora, c.modo)
    correr(ApiCola(c.url_api, c.token), impresora, c.intervalo)


if __name__ == "__main__":
    main()

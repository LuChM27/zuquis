"""Arranque del servicio ZuquisAPI en el PC del local (#50): aplica las migraciones y sirve la API
(y el frontend, con WEB_DIR) en el puerto de zuquis.ini. Si una migración falla, no arranca.

python -m app.arranque     (desde la carpeta que contiene app\\ y alembic.ini)
"""

import logging
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config

from app.core.config import obtener_config

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"
# cloudflared (servicio ZuquisTunel, #70) entra por 127.0.0.1 con la IP real del celular en
# X-Forwarded-For. Solo desde ahí se cree: desde la red del local nadie puede falsificar su IP
# (el límite de intentos y la auditoría la usan).
IPS_CONFIABLES = "127.0.0.1"


def migrar() -> None:
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("script_location", str(ALEMBIC_INI.parent / "migrations"))
    command.upgrade(config, "head")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    migrar()
    # En el local la API recibe directo a los celulares de la red: escucha en todas las
    # interfaces (el firewall la limita a la red privada).
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",  # noqa: S104
        port=obtener_config().puerto,
        proxy_headers=True,
        forwarded_allow_ips=IPS_CONFIABLES,
    )


if __name__ == "__main__":
    main()

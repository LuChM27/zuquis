"""Aviso de versión nueva: la última versión publicada en GitHub Releases (repositorio público,
sin token). Se consulta como máximo una vez al día; sin internet simplemente no hay aviso."""

import json
import logging
import re
import urllib.request
from datetime import datetime, timedelta
from typing import Any

log = logging.getLogger(__name__)

URL_ULTIMA = "https://api.github.com/repos/LuChM27/zuquis/releases/latest"
CADA = timedelta(hours=24)
_VERSION = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")

# (cuándo se consultó, resultado). También se guarda el None de un error, para no insistir.
_cache: tuple[datetime, dict | None] | None = None


def _pedir_json(url: str) -> Any:
    pedido = urllib.request.Request(  # noqa: S310 (URL fija https)
        url, headers={"User-Agent": "zuquis", "Accept": "application/vnd.github+json"}
    )
    with urllib.request.urlopen(pedido, timeout=5) as r:  # noqa: S310
        return json.load(r)


def consultar_ultima() -> dict | None:
    """{"version": "1.2.0", "enlace": url del release} o None (error, borrador o prerelease)."""
    try:
        datos = _pedir_json(URL_ULTIMA)
        if datos.get("draft") or datos.get("prerelease"):
            return None
        version = str(datos["tag_name"]).removeprefix("v")
        if not _VERSION.match(version):
            return None
        return {"version": version, "enlace": datos.get("html_url")}
    except Exception as e:  # sin red, límite de GitHub, respuesta rara: no hay aviso
        log.info("No se pudo consultar la última versión: %s", e)
        return None


def ultima_version(ahora: datetime) -> dict | None:
    global _cache
    if _cache is None or ahora - _cache[0] >= CADA:
        _cache = (ahora, consultar_ultima())
    return _cache[1]


def _partes(v: str) -> tuple[int, int, int] | None:
    m = _VERSION.match(v.strip())
    return tuple(int(x) for x in m.groups()) if m else None  # type: ignore[return-value]


def es_mayor(a: str, b: str) -> bool:
    """¿La versión a es más nueva que b? Una versión inválida (o 0.0.0-dev) nunca es mayor, y
    cualquier versión válida es mayor que una inválida."""
    pa, pb = _partes(a), _partes(b)
    if pa is None:
        return False
    return pb is None or pa > pb

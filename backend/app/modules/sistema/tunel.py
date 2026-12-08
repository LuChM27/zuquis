"""Dirección HTTPS del túnel de Cloudflare del local, para el QR del celular (#70).

El servicio ZuquisTunel corre cloudflared. Con el túnel rápido la dirección cambia en cada
arranque, y cloudflared la publica en su página de métricas local (/quicktunnel). Con un
dominio propio, TUNEL_URL la fija. Sin túnel o sin internet (/ready no da 200): None, y el
QR usa la IP.
"""

import json
import threading
import time
import urllib.request

from app.core.config import obtener_config

_SEGUNDOS_CACHE = 10.0
_TIMEOUT = 1.0
_lock = threading.Lock()
_cache: tuple[float, str | None] | None = None


def _pedir_metricas(url: str, timeout: float) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 (siempre 127.0.0.1)
        return bytes(r.read(4096))


def _normalizar(valor: str) -> str:
    valor = valor.strip().rstrip("/")
    return valor if valor.startswith("https://") else f"https://{valor.removeprefix('http://')}"


def _consultar() -> str | None:
    config = obtener_config()
    base = f"http://{config.tunel_metricas}"
    # Cualquier falla (cloudflared apagado, otro programa en el puerto, respuesta que no es
    # HTTP) deja el QR con la IP: nunca un error en /sistema/acceso.
    try:
        # Sin internet cloudflared sigue dando el hostname viejo, pero /ready responde 503
        # (urlopen lo lanza): solo se ofrece el túnel si está conectado con Cloudflare.
        _pedir_metricas(f"{base}/ready", _TIMEOUT)
        if config.tunel_url:
            return _normalizar(config.tunel_url)
        datos = json.loads(_pedir_metricas(f"{base}/quicktunnel", _TIMEOUT))
    except Exception:  # noqa: BLE001
        return None
    host = datos.get("hostname") if isinstance(datos, dict) else None
    return _normalizar(host) if isinstance(host, str) and host.strip() else None


def direccion() -> str | None:
    """https://… del túnel, o None si no hay. Se guarda unos segundos: lo piden el QR de la
    barra lateral y el de Configuración."""
    global _cache
    with _lock:
        ahora = time.monotonic()
        if _cache and ahora - _cache[0] < _SEGUNDOS_CACHE:
            return _cache[1]
        resultado = _consultar()
        _cache = (ahora, resultado)
        return resultado


def _cache_clear() -> None:
    global _cache
    with _lock:
        _cache = None

"""Dirección HTTPS del túnel de Cloudflare del local, para el QR del celular (#70).

El servicio ZuquisTunel corre cloudflared. Con el túnel rápido la dirección cambia en cada
arranque, y cloudflared la publica en su página de métricas local (/quicktunnel). Con un
dominio propio, TUNEL_URL la fija. Sin túnel o sin internet (/ready no da 200): None, y el
QR usa la IP.
"""

import json
import re
import threading
import time
import urllib.request

from app.core.config import obtener_config

_SEGUNDOS_CACHE = 10.0
# Corto: cloudflared responde en milisegundos, y con el túnel apagado Windows reintenta la
# conexión rechazada (~1 s) antes de rendirse; así el QR no espera de más.
_TIMEOUT = 0.5
_lock = threading.Lock()
_cache: tuple[float, str | None] | None = None


# Sin proxy: uno configurado en Windows no debe interceptar la consulta a 127.0.0.1.
_sin_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _pedir_metricas(url: str, timeout: float) -> bytes:
    with _sin_proxy.open(url, timeout=timeout) as r:  # siempre 127.0.0.1
        return bytes(r.read(4096))


def _normalizar(valor: str) -> str:
    valor = re.sub(r"^https?://", "", valor.strip(), flags=re.IGNORECASE).rstrip("/")
    return f"https://{valor}"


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

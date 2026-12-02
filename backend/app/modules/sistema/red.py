"""Dirección del PC en la red del local, para abrir el sistema desde el celular (#65).

Solo se publican IPv4 privadas: la IP pública, el nombre del equipo, los nombres de las
interfaces y las MAC nunca salen de aquí.
"""

import ipaddress
import socket

# 169.254/16 (sin DHCP) y 127/8 no sirven para que otro equipo llegue al PC.
_REDES_PRIVADAS = tuple(
    ipaddress.ip_network(r) for r in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


def _privada(texto: str) -> bool:
    try:
        ip = ipaddress.ip_address(texto)
    except ValueError:
        return False
    return ip.version == 4 and any(ip in red for red in _REDES_PRIVADAS)


def privadas(candidatas: list[str], principal: str | None) -> list[str]:
    """Las IPv4 privadas sin repetir, con la principal (si es privada) primero."""
    orden = ([principal] if principal else []) + candidatas
    vistas: list[str] = []
    for ip in orden:
        if _privada(ip) and ip not in vistas:
            vistas.append(ip)
    return vistas


def _principal() -> str | None:
    """La IP de la interfaz con la ruta por defecto. Conectar un socket UDP no envía nada; el
    destino es una dirección de documentación (pública) para no caer en la ruta de una VPN 10.x."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 1))
            return s.getsockname()[0]
    except OSError:
        return None


def direcciones() -> list[str]:
    try:
        candidatas = [
            info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        ]
    except (OSError, UnicodeError):  # sin red, o un nombre de equipo que no se puede codificar
        candidatas = []
    return privadas(candidatas, _principal())

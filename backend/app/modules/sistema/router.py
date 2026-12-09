from fastapi import APIRouter, Depends, Response

from app import version
from app.core.config import obtener_config
from app.core.deps import Contexto, requiere, requiere_alguno
from app.modules.sistema import actualizaciones, red, tunel
from app.shared.fechas import ahora

router = APIRouter(tags=["Sistema"])


@router.get("/sistema/acceso")
def acceso(
    respuesta: Response,
    _ctx: Contexto = Depends(requiere_alguno("config.editar", "caja.abrir")),
) -> dict[str, list[str] | bool | str | None]:
    """IPv4 privadas del PC (la principal primero) y, si está activo, la dirección del túnel de
    Cloudflare (#70), para armar el QR que abre el sistema en el celular. Solo para quien
    muestra el QR, y sin guardarse en caché."""
    respuesta.headers["Cache-Control"] = "no-store"
    # Por HTTP en la red del local la cookie de sesión no puede ser Secure: si lo es, el
    # celular pierde la sesión al recargar. La pantalla lo avisa para que se corrija.
    return {
        "direcciones": red.direcciones(),
        "sesion_celular": not obtener_config().cookie_secure,
        "tunel": tunel.direccion(),
    }


@router.get("/sistema/version")
def version_instalada(
    _ctx: Contexto = Depends(requiere("config.editar")),
) -> dict[str, str | bool | None]:
    """La versión instalada y, si GitHub Releases tiene una más nueva, el enlace a descargarla."""
    ultima = actualizaciones.ultima_version(ahora())
    hay_nueva = bool(ultima) and actualizaciones.es_mayor(ultima["version"], version.VERSION)
    return {
        "instalada": version.VERSION,
        "ultima": ultima["version"] if ultima else None,
        "hay_nueva": hay_nueva,
        "enlace": ultima.get("enlace") if ultima else None,
    }

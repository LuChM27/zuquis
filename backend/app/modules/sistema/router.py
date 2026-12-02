from fastapi import APIRouter, Depends, Response

from app.core.config import obtener_config
from app.core.deps import Contexto, requiere_alguno
from app.modules.sistema import red

router = APIRouter(tags=["Sistema"])


@router.get("/sistema/acceso")
def acceso(
    respuesta: Response,
    _ctx: Contexto = Depends(requiere_alguno("config.editar", "caja.abrir")),
) -> dict[str, list[str] | bool]:
    """IPv4 privadas del PC (la principal primero) para armar el QR que abre el sistema en el
    celular. Solo para quien muestra el QR, y sin guardarse en caché."""
    respuesta.headers["Cache-Control"] = "no-store"
    # Por HTTP en la red del local la cookie de sesión no puede ser Secure: si lo es, el
    # celular pierde la sesión al recargar. La pantalla lo avisa para que se corrija.
    return {
        "direcciones": red.direcciones(),
        "sesion_celular": not obtener_config().cookie_secure,
    }

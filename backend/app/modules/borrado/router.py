import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.db import obtener_db
from app.core.deps import Contexto, requiere
from app.modules.borrado import service

router = APIRouter(tags=["borrado"])
borrador = requiere("registros.borrar")


@router.get("/borrado/{tipo}/{registro_id}/impacto")
def ver_impacto(
    tipo: str,
    registro_id: uuid.UUID,
    ctx: Contexto = Depends(borrador),
    db: Session = Depends(obtener_db),
) -> dict:
    """Nombre del registro y dónde se usa (si se usa, no se borra para siempre)."""
    return service.impacto(db, ctx, tipo, registro_id)


@router.get("/borrado/{tipo}/{registro_id}/impacto-todo")
def ver_impacto_todo(
    tipo: str,
    registro_id: uuid.UUID,
    ctx: Contexto = Depends(borrador),
    db: Session = Depends(obtener_db),
) -> dict:
    """Qué se borra con todo su historial: documentos completos, cierres y existencias."""
    return service.impacto_todo(db, ctx, tipo, registro_id)


@router.delete("/borrado/{tipo}/{registro_id}", status_code=204)
def borrar(
    tipo: str,
    registro_id: uuid.UUID,
    modo: Literal["definitivo", "mantener", "todo"] = Query(...),
    confirmacion: str | None = Query(None, description="Con modo=todo: el nombre exacto"),
    ctx: Contexto = Depends(borrador),
    db: Session = Depends(obtener_db),
) -> Response:
    service.borrar(db, ctx, tipo, registro_id, modo, confirmacion)
    return Response(status_code=204)

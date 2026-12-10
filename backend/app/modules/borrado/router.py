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


@router.get("/borrado/{tipo}/{registro_id}/donde-se-usa")
def ver_donde_se_usa(
    tipo: str,
    registro_id: uuid.UUID,
    modo: Literal["directo", "todo"] = Query("directo"),
    ctx: Contexto = Depends(borrador),
    db: Session = Depends(obtener_db),
) -> dict:
    """Los documentos donde se usa, agrupados (los primeros de cada grupo), y los conteos."""
    return service.donde_se_usa(db, ctx, tipo, registro_id, modo)


@router.get("/borrado/{tipo}/{registro_id}/donde-se-usa/{grupo}")
def ver_donde_se_usa_grupo(
    tipo: str,
    registro_id: uuid.UUID,
    grupo: str,
    modo: Literal["directo", "todo"] = Query("directo"),
    page: int = Query(1, ge=1),
    ctx: Contexto = Depends(borrador),
    db: Session = Depends(obtener_db),
) -> dict:
    """Otra página de un grupo de «dónde se usa»."""
    return service.donde_se_usa_grupo(db, ctx, tipo, registro_id, modo, grupo, page)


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

"""Importar datos maestros desde la plantilla de Excel (spec 2026-12-12, §4)."""

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.db import obtener_db
from app.core.deps import Contexto, requiere
from app.modules.importar.plantilla import generar_plantilla

router = APIRouter(prefix="/importar", tags=["Importar"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
editor = requiere("config.editar")


@router.get("/plantilla")
def descargar_plantilla(
    ctx: Contexto = Depends(editor), db: Session = Depends(obtener_db)
) -> Response:
    return Response(
        content=generar_plantilla(db, ctx.sede_id),
        media_type=XLSX,
        headers={"Content-Disposition": 'attachment; filename="plantilla-zuquis.xlsx"'},
    )

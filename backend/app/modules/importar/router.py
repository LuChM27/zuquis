"""Importar datos maestros desde la plantilla de Excel (spec 2026-12-12, §4)."""

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.db import obtener_db
from app.core.deps import Contexto, requiere
from app.modules.importar.lector import leer
from app.modules.importar.plantilla import generar_plantilla
from app.modules.importar.revision import revisar
from app.modules.importar.schemas import RevisionSalida
from app.shared.errores import ErrorNegocio

router = APIRouter(prefix="/importar", tags=["Importar"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
editor = requiere("config.editar")
MAX_BYTES = 5 * 1024 * 1024


@router.get("/plantilla")
def descargar_plantilla(
    ctx: Contexto = Depends(editor), db: Session = Depends(obtener_db)
) -> Response:
    return Response(
        content=generar_plantilla(db, ctx.sede_id),
        media_type=XLSX,
        headers={"Content-Disposition": 'attachment; filename="plantilla-zuquis.xlsx"'},
    )


async def _contenido(archivo: UploadFile) -> bytes:
    # Un byte de más para saber si pasa del límite sin leer archivos enormes enteros.
    contenido = await archivo.read(MAX_BYTES + 1)
    if len(contenido) > MAX_BYTES:
        raise ErrorNegocio(
            "ARCHIVO_GRANDE",
            "El archivo pasa de 5 MB: quita filas o imágenes y súbelo otra vez.",
            status=413,
        )
    return contenido


@router.post("/revisar", response_model=RevisionSalida)
async def revisar_archivo(
    archivo: UploadFile = File(...),
    ctx: Contexto = Depends(editor),
    db: Session = Depends(obtener_db),
) -> RevisionSalida:
    """Resumen por hoja y errores por fila, sin guardar nada."""
    plan = revisar(db, ctx, leer(await _contenido(archivo)))
    return RevisionSalida(resumen=plan.resumen, errores=plan.errores)

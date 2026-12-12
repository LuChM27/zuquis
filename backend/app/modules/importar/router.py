"""Importar datos maestros desde la plantilla de Excel (spec 2026-12-12, §4)."""

import hashlib

from fastapi import APIRouter, Depends, File, Header, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.db import obtener_db
from app.core.deps import Contexto, requiere
from app.core.idempotencia import Idempotencia
from app.modules.importar.aplicar import aplicar
from app.modules.importar.lector import Fila, leer
from app.modules.importar.plantilla import generar_plantilla
from app.modules.importar.revision import revisar
from app.modules.importar.schemas import RevisionSalida
from app.shared.errores import ErrorNegocio, SinPermiso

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


# Cada hoja con filas pide el permiso de la pantalla que edita lo mismo.
PERMISO_POR_HOJA = {
    "Categorías": "carta.editar",
    "Insumos": "insumos.gestionar",
    "Presentaciones": "insumos.gestionar",
    "Proveedores": "proveedores.gestionar",
    "Adiciones": "carta.editar",
    "Productos": "carta.editar",
    "Recetas": "recetas.editar",
    "Clientes": "clientes.gestionar",
}


def _leer_con_permisos(ctx: Contexto, contenido: bytes) -> dict[str, list[Fila]]:
    hojas = leer(contenido)
    for hoja, filas in hojas.items():
        permiso = PERMISO_POR_HOJA[hoja]
        if filas and not ctx.puede(permiso):
            raise SinPermiso(permiso)
    return hojas


def _contenido(archivo: UploadFile) -> bytes:
    # Un byte de más para saber si pasa del límite sin leer archivos enormes enteros.
    contenido = archivo.file.read(MAX_BYTES + 1)
    if len(contenido) > MAX_BYTES:
        raise ErrorNegocio(
            "ARCHIVO_GRANDE",
            "El archivo pasa de 5 MB: quita filas o imágenes y súbelo otra vez.",
            status=413,
        )
    return contenido


@router.post("/revisar", response_model=RevisionSalida)
def revisar_archivo(
    archivo: UploadFile = File(...),
    ctx: Contexto = Depends(editor),
    db: Session = Depends(obtener_db),
) -> RevisionSalida:
    """Resumen por hoja y errores por fila, sin guardar nada. Rutas `def` (no async): FastAPI
    las corre en otro hilo y leer un archivo grande no detiene la caja ni los pedidos."""
    plan = revisar(db, ctx, _leer_con_permisos(ctx, _contenido(archivo)))
    return RevisionSalida(resumen=plan.resumen, errores=plan.errores)


@router.post("/aplicar", response_model=RevisionSalida)
def aplicar_archivo(
    request: Request,
    archivo: UploadFile = File(...),
    clave: str | None = Header(default=None, alias="Idempotency-Key", max_length=100),
    ctx: Contexto = Depends(editor),
    db: Session = Depends(obtener_db),
):
    """Revisa otra vez y, sin errores, guarda todo en una sola transacción. Con errores responde
    422 IMPORTACION_CON_ERRORES con el resumen y los errores en `detalle`: no se guarda nada."""
    if not (clave or "").strip():
        raise ErrorNegocio(
            "IDEMPOTENCIA_REQUERIDA", "Falta el encabezado Idempotency-Key.", status=400
        )
    contenido = _contenido(archivo)
    hojas = _leer_con_permisos(ctx, contenido)
    # El separador del multipart cambia en cada envío: la clave se ata al archivo, no al cuerpo
    # (por eso no se usa la dependencia `idempotencia`, que además leería el cuerpo otra vez).
    idem = Idempotencia(
        clave=clave.strip(),
        ruta=f"{request.method} {request.url.path}",
        hash_cuerpo=hashlib.sha256(contenido).hexdigest(),
    )
    if (previa := idem.iniciar(db, ctx)) is not None:
        return previa
    plan = revisar(db, ctx, hojas)
    if plan.errores:
        salida = RevisionSalida(resumen=plan.resumen, errores=plan.errores)
        raise ErrorNegocio(
            "IMPORTACION_CON_ERRORES",
            "El archivo tiene errores: no se guardó nada.",
            salida.model_dump(mode="json"),
            status=422,
        )
    salida = RevisionSalida(resumen=aplicar(db, ctx, plan), errores=[])
    idem.guardar(db, 200, salida)
    db.commit()
    return salida

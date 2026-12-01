import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import obtener_db
from app.core.deps import Contexto, requiere_alguno
from app.core.idempotencia import Idempotencia, idempotencia
from app.modules.impresion import service
from app.modules.impresion.schemas import TrabajoCrear, TrabajoSalida

router = APIRouter(tags=["Impresión"])

usuario_que_imprime = requiere_alguno(*service.TODOS_LOS_PERMISOS)


@router.post("/impresion/trabajos", response_model=TrabajoSalida, status_code=201)
def encolar(
    datos: TrabajoCrear,
    ctx: Contexto = Depends(usuario_que_imprime),
    idem: Idempotencia = Depends(idempotencia(requerida=True)),
    db: Session = Depends(obtener_db),
):
    """Manda un ticket a la impresora POS. Un doble toque con la misma clave imprime una vez."""
    if (previa := idem.iniciar(db, ctx)) is not None:
        return previa
    trabajo = service.encolar(db, ctx, datos.tipo, datos.referencia_id)
    salida = TrabajoSalida.model_validate(trabajo).model_dump(mode="json")
    idem.guardar(db, 201, salida)
    db.commit()
    return salida


@router.get("/impresion/trabajos/{trabajo_id}", response_model=TrabajoSalida)
def consultar(
    trabajo_id: uuid.UUID,
    ctx: Contexto = Depends(usuario_que_imprime),
    db: Session = Depends(obtener_db),
):
    return service.obtener(db, ctx, trabajo_id)


@router.post("/impresion/trabajos/{trabajo_id}/reintentar", response_model=TrabajoSalida)
def reintentar(
    trabajo_id: uuid.UUID,
    ctx: Contexto = Depends(usuario_que_imprime),
    db: Session = Depends(obtener_db),
):
    trabajo = service.reintentar(db, ctx, trabajo_id)
    db.commit()
    return trabajo

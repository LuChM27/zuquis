import base64
import uuid

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy.orm import Session

from app.core.db import obtener_db
from app.core.deps import Contexto, requiere, requiere_alguno
from app.core.idempotencia import Idempotencia, idempotencia
from app.modules.impresion import service
from app.modules.impresion.models import AgenteImpresion
from app.modules.impresion.schemas import (
    AgenteCreado,
    AgenteCrear,
    AgenteSalida,
    Resultado,
    TrabajoCrear,
    TrabajoParaImprimir,
    TrabajoSalida,
)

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


# --- Gestión de los programas de impresión (Configuración → Impresora) ---------------------

administrador = requiere("config.editar")


@router.post("/impresion/agentes", response_model=AgenteCreado, status_code=201)
def crear_agente(
    datos: AgenteCrear, ctx: Contexto = Depends(administrador), db: Session = Depends(obtener_db)
):
    agente, token = service.crear_agente(db, ctx, datos.nombre)
    db.commit()
    return {"id": agente.id, "nombre": agente.nombre, "token": token}


@router.get("/impresion/agentes", response_model=list[AgenteSalida])
def listar_agentes(ctx: Contexto = Depends(administrador), db: Session = Depends(obtener_db)):
    return service.listar_agentes(db, ctx)


@router.post("/impresion/agentes/{agente_id}/revocar", status_code=200)
def revocar_agente(
    agente_id: uuid.UUID, ctx: Contexto = Depends(administrador), db: Session = Depends(obtener_db)
) -> dict[str, bool]:
    service.revocar_agente(db, ctx, agente_id)
    db.commit()
    return {"ok": True}


# --- Lo que llama el programa de impresión del PC (sin usuario, con token de equipo) -------


def agente_actual(
    token: str | None = Header(None, alias="X-Agente-Token"), db: Session = Depends(obtener_db)
) -> AgenteImpresion:
    return service.agente_por_token(db, token)


@router.post(
    "/impresion/agente/siguiente",
    response_model=TrabajoParaImprimir,
    responses={204: {"description": "No hay nada por imprimir"}},
)
def siguiente(agente: AgenteImpresion = Depends(agente_actual), db: Session = Depends(obtener_db)):
    trabajo = service.tomar_siguiente(db, agente)
    db.commit()
    if trabajo is None:
        return Response(status_code=204)
    return {"id": trabajo.id, "contenido_b64": base64.b64encode(trabajo.contenido).decode()}


@router.post("/impresion/agente/trabajos/{trabajo_id}/resultado")
def resultado(
    trabajo_id: uuid.UUID,
    datos: Resultado,
    agente: AgenteImpresion = Depends(agente_actual),
    db: Session = Depends(obtener_db),
) -> dict[str, str]:
    trabajo = service.informar(db, agente, trabajo_id, datos.ok, datos.error)
    db.commit()
    return {"estado": trabajo.estado}

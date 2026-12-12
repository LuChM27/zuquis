import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import obtener_db
from app.core.deps import Contexto, requiere, requiere_alguno
from app.core.idempotencia import Idempotencia, idempotencia
from app.modules.inventario import merma_consumo
from app.modules.inventario.schemas import ConsumoFila
from app.modules.pedidos import service
from app.modules.pedidos.schemas import (
    AvanzarComanda,
    ComandaCocina,
    ItemsAgregar,
    PedidoCobro,
    PedidoCrear,
    PedidoSalida,
    Quitar,
)
from app.modules.ventas import service as ventas
from app.modules.ventas.descuentos import AutorizacionInvalida, contar_intento_fallido
from app.modules.ventas.schemas import VentaSalida
from app.shared.errores import NoEncontrado

router = APIRouter(tags=["Pedidos"])

lector_pedidos = requiere_alguno("pedidos.tomar", "ventas.crear", "pedidos.preparar")
quita_pedidos = requiere_alguno("pedidos.tomar", "ventas.crear")


@router.post("/pedidos", response_model=PedidoSalida, status_code=201)
def crear_pedido(
    datos: PedidoCrear,
    ctx: Contexto = Depends(requiere("pedidos.tomar")),
    idem: Idempotencia = Depends(idempotencia(requerida=True)),
    db: Session = Depends(obtener_db),
):
    """Abre el pedido con su primera comanda y descuenta el inventario. Idempotency-Key
    obligatorio: si la red reintenta, no se abren dos pedidos."""
    if (previa := idem.iniciar(db, ctx)) is not None:
        return previa
    pedido = service.crear(db, ctx, datos)
    salida = service.salida(db, pedido).model_dump(mode="json")
    idem.guardar(db, 201, salida)
    db.commit()
    return salida


@router.get("/pedidos", response_model=list[PedidoSalida])
def listar_pedidos(
    estado: Literal["abierto", "cobrado", "cancelado"] = Query(
        "abierto", description="Por defecto, los abiertos: la lista de todos crecería sin fin"
    ),
    ctx: Contexto = Depends(lector_pedidos),
    db: Session = Depends(obtener_db),
):
    return service.listar(db, ctx, estado)


@router.get("/pedidos/{pedido_id}", response_model=PedidoSalida)
def obtener_pedido(
    pedido_id: uuid.UUID,
    ctx: Contexto = Depends(lector_pedidos),
    db: Session = Depends(obtener_db),
):
    return service.salida(db, service.obtener(db, ctx, pedido_id))


@router.post("/pedidos/{pedido_id}/items", response_model=PedidoSalida)
def agregar_items(
    pedido_id: uuid.UUID,
    datos: ItemsAgregar,
    ctx: Contexto = Depends(requiere("pedidos.tomar")),
    idem: Idempotencia = Depends(idempotencia(requerida=True)),
    db: Session = Depends(obtener_db),
):
    """Agrega productos en una comanda nueva (solo con lo agregado)."""
    if (previa := idem.iniciar(db, ctx)) is not None:
        return previa
    pedido = service.agregar(db, ctx, pedido_id, datos.items)
    salida = service.salida(db, pedido).model_dump(mode="json")
    idem.guardar(db, 200, salida)
    db.commit()
    return salida


@router.get("/pedidos/{pedido_id}/consumo", response_model=list[ConsumoFila])
def consumo_pedido(
    pedido_id: uuid.UUID,
    ctx: Contexto = Depends(lector_pedidos),
    db: Session = Depends(obtener_db),
):
    """Lo que salió del inventario por los productos activos, para cancelar el pedido."""
    pedido = service.obtener(db, ctx, pedido_id)
    referencias = [(service.REFERENCIA_ITEM, i.id) for i in pedido.items if i.estado == "activo"]
    return merma_consumo.consumo(db, ctx.sede_id, referencias)


@router.get("/pedidos/{pedido_id}/items/{item_id}/consumo", response_model=list[ConsumoFila])
def consumo_item(
    pedido_id: uuid.UUID,
    item_id: uuid.UUID,
    ctx: Contexto = Depends(lector_pedidos),
    db: Session = Depends(obtener_db),
):
    """Lo que salió del inventario por un producto del pedido, para quitarlo."""
    pedido = service.obtener(db, ctx, pedido_id)
    if not any(i.id == item_id for i in pedido.items):
        raise NoEncontrado("el producto del pedido", item_id)
    return merma_consumo.consumo(db, ctx.sede_id, [(service.REFERENCIA_ITEM, item_id)])


@router.post("/pedidos/{pedido_id}/items/{item_id}/quitar", response_model=PedidoSalida)
def quitar_item(
    pedido_id: uuid.UUID,
    item_id: uuid.UUID,
    datos: Quitar,
    ctx: Contexto = Depends(quita_pedidos),
    db: Session = Depends(obtener_db),
):
    pedido = service.quitar_item(db, ctx, pedido_id, item_id, datos)
    salida = service.salida(db, pedido)
    db.commit()
    return salida


@router.post("/pedidos/{pedido_id}/cancelar", response_model=PedidoSalida)
def cancelar_pedido(
    pedido_id: uuid.UUID,
    datos: Quitar,
    ctx: Contexto = Depends(quita_pedidos),
    db: Session = Depends(obtener_db),
):
    pedido = service.cancelar(db, ctx, pedido_id, datos)
    salida = service.salida(db, pedido)
    db.commit()
    return salida


@router.post("/pedidos/{pedido_id}/cobrar", response_model=VentaSalida, status_code=201)
def cobrar_pedido(
    pedido_id: uuid.UUID,
    datos: PedidoCobro,
    ctx: Contexto = Depends(requiere("ventas.crear")),
    idem: Idempotencia = Depends(idempotencia(requerida=True)),
    db: Session = Depends(obtener_db),
):
    """Convierte el pedido en una venta cobrada, sin volver a descontar el inventario."""
    if (previa := idem.iniciar(db, ctx)) is not None:
        return previa
    try:
        venta = service.cobrar(db, ctx, pedido_id, datos)
    except AutorizacionInvalida as exc:
        db.rollback()
        if exc.usuario_id:
            contar_intento_fallido(db, exc.usuario_id)
            db.commit()
        raise
    salida = ventas.salida(db, venta).model_dump(mode="json")
    idem.guardar(db, 201, salida)
    db.commit()
    return salida


cocina = requiere("pedidos.preparar")


@router.get("/comandas", response_model=list[ComandaCocina])
def tablero_cocina(
    ctx: Contexto = Depends(cocina),
    db: Session = Depends(obtener_db),
):
    """El tablero de cocina: comandas pendientes, en preparación y listas."""
    return service.tablero(db, ctx)


@router.post("/comandas/{comanda_id}/avanzar", response_model=ComandaCocina)
def avanzar_comanda(
    comanda_id: uuid.UUID,
    datos: AvanzarComanda,
    ctx: Contexto = Depends(cocina),
    db: Session = Depends(obtener_db),
):
    """Pendiente → preparando → listo → entregado, siempre hacia adelante."""
    salida = service.avanzar_comanda(db, ctx, comanda_id, datos.desde)
    db.commit()
    return salida

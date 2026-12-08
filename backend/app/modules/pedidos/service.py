"""Pedidos abiertos y comandas (#64).

El inventario sale al enviar cada comanda, por ítem (referencia ``pedido_item``). Quitar un
ítem lo devuelve al inventario o lo deja como merma; cobrar crea una venta que no vuelve a
consumir (ver ``ventas.crear_de_pedido``).
"""

import uuid
from collections import defaultdict
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import Contexto
from app.modules.auditoria.service import auditar
from app.modules.auth.models import Usuario
from app.modules.carta.models import Modificador, Producto
from app.modules.configuracion import service as configuracion
from app.modules.impresion import service as impresion
from app.modules.impresion.models import TrabajoImpresion
from app.modules.inventario import motor
from app.modules.inventario.models import FaltanteInventario, Merma, MovimientoInventario
from app.modules.pedidos import ticket
from app.modules.pedidos.models import Comanda, Pedido, PedidoItem, PedidoItemModificador
from app.modules.pedidos.schemas import (
    ComandaCocina,
    ComandaSalida,
    ItemCocina,
    ModificadorPedido,
    PedidoCobro,
    PedidoCrear,
    PedidoItemSalida,
    PedidoSalida,
    Quitar,
)
from app.modules.ventas import service as ventas
from app.modules.ventas.schemas import ItemEntrada
from app.shared.dinero import costo_linea
from app.shared.errores import Conflicto, NoEncontrado, SinPermiso
from app.shared.fechas import ahora

REFERENCIA_ITEM = "pedido_item"
SIGUIENTE = {"pendiente": "preparando", "preparando": "listo", "listo": "entregado"}
MARCA_DE_TIEMPO = {"preparando": "preparando_en", "listo": "listo_en", "entregado": "entregado_en"}


def obtener(db: Session, ctx: Contexto, pedido_id: uuid.UUID, bloquear: bool = False) -> Pedido:
    consulta = select(Pedido).where(Pedido.id == pedido_id, Pedido.sede_id == ctx.sede_id)
    if bloquear:
        consulta = consulta.with_for_update()
    pedido = db.scalar(consulta)
    if pedido is None:
        raise NoEncontrado("el pedido", pedido_id)
    return pedido


def obtener_comanda(db: Session, ctx: Contexto, comanda_id: uuid.UUID) -> Comanda:
    comanda = db.get(Comanda, comanda_id)
    if comanda is None or comanda.sede_id != ctx.sede_id:
        raise NoEncontrado("la comanda", comanda_id)
    return comanda


def _imprimir(db: Session, ctx: Contexto, referencia_id: uuid.UUID, armar) -> None:
    """Encola el ticket en la impresora POS con el papel configurado."""
    impresora = configuracion.valor(db, ctx.sede_id, "impresora")
    contenido = armar(impresora.papel, impresora.tabla_caracteres, impresora.cortar_papel)
    impresion.encolar_interno(db, ctx, "comanda", referencia_id, contenido)


def _requerir_abierto(pedido: Pedido) -> None:
    if pedido.estado != "abierto":
        raise Conflicto("PEDIDO_NO_ABIERTO", "Este pedido ya se cobró o se canceló.")


def _requerir_dueno_o_vendedor(ctx: Contexto, pedido: Pedido) -> None:
    """Quita o cancela quien tomó el pedido, o cualquiera con permiso de vender."""
    if pedido.usuario_id != ctx.usuario_id and not ctx.puede("ventas.crear"):
        raise SinPermiso("ventas.crear")


def _comanda(db: Session, ctx: Contexto, pedido: Pedido, items: list[ItemEntrada]) -> Comanda:
    """Crea la comanda con sus ítems y descuenta el inventario de cada uno."""
    lineas = ventas.lineas_de_items(db, ctx, items)
    numero = 1 + (
        db.scalar(select(func.max(Comanda.numero)).where(Comanda.pedido_id == pedido.id)) or 0
    )
    comanda = Comanda(
        id=uuid.uuid4(), sede_id=ctx.sede_id, pedido_id=pedido.id, numero=numero, creada_en=ahora()
    )
    pedido.comandas.append(comanda)
    orden = len(pedido.items)
    nuevos = [
        PedidoItem(
            id=uuid.uuid4(),
            sede_id=ctx.sede_id,
            pedido_id=pedido.id,
            comanda_id=comanda.id,
            producto_id=linea.producto.id,
            cantidad=linea.cantidad,
            precio_unitario=linea.precio_unitario,
            bruto=linea.bruto,
            descuento=linea.descuento,
            nota=linea.nota,
            descuento_motivo=entrada.descuento.motivo if entrada.descuento else None,
            orden=orden + n,
        )
        for n, (linea, entrada) in enumerate(zip(lineas, items, strict=True))
    ]
    db.flush()
    ventas.consumir_lineas(
        db,
        ctx,
        lineas,
        [(REFERENCIA_ITEM, item.id) for item in nuevos],
        configuracion.valor(db, ctx.sede_id, "permitir_venta_sin_stock"),
    )
    for item, linea in zip(nuevos, lineas, strict=True):
        item.costo_total = linea.costo
        item.modificadores = [
            PedidoItemModificador(
                sede_id=ctx.sede_id, modificador_id=m.id, precio=precio, costo_total=costo, orden=a
            )
            for a, (m, precio, costo) in enumerate(
                zip(linea.modificadores, linea.precios_mods, linea.costos_mods, strict=True)
            )
        ]
        pedido.items.append(item)
    db.flush()
    _imprimir(
        db,
        ctx,
        comanda.id,
        lambda papel, tabla, cuchilla: ticket.comanda(db, ctx, comanda, papel, tabla, cuchilla),
    )
    return comanda


def crear(db: Session, ctx: Contexto, datos: PedidoCrear) -> Pedido:
    pedido = Pedido(
        id=uuid.uuid4(),
        sede_id=ctx.sede_id,
        numero=ventas.siguiente_numero(db, ctx.sede_id, "pedido"),
        identificacion=datos.identificacion,
        tipo_servicio=datos.tipo_servicio,
        estado="abierto",
        usuario_id=ctx.usuario_id,
        fecha=ahora(),
    )
    db.add(pedido)
    db.flush()
    _comanda(db, ctx, pedido, datos.items)
    auditar(
        db,
        ctx,
        "crear",
        "pedidos",
        pedido.id,
        despues={"numero": pedido.numero, "identificacion": pedido.identificacion},
    )
    return pedido


def agregar(db: Session, ctx: Contexto, pedido_id: uuid.UUID, items: list[ItemEntrada]) -> Pedido:
    pedido = obtener(db, ctx, pedido_id, bloquear=True)
    _requerir_abierto(pedido)
    comanda = _comanda(db, ctx, pedido, items)
    auditar(
        db,
        ctx,
        "agregar",
        "pedidos",
        pedido.id,
        despues={"numero": pedido.numero, "comanda": comanda.numero, "items": len(items)},
    )
    return pedido


def _a_merma(db: Session, ctx: Contexto, pedido: Pedido, item: PedidoItem) -> None:
    """El inventario ya salió: no se mueve otra vez. Lo que salió (y lo que faltó, al último
    costo) queda como merma para que cuente en los reportes. El faltante sigue abierto: eso sí se
    usó, y el próximo lote lo descuenta para que el stock cuadre con lo que hay."""
    cantidades: dict[tuple[str, uuid.UUID], Decimal] = defaultdict(Decimal)
    costos: dict[tuple[str, uuid.UUID], int] = defaultdict(int)
    for m in db.scalars(
        select(MovimientoInventario).where(
            MovimientoInventario.referencia_tipo == REFERENCIA_ITEM,
            MovimientoInventario.referencia_id == item.id,
        )
    ):
        cantidades[(m.tipo_item, m.item_id)] -= m.cantidad
        costos[(m.tipo_item, m.item_id)] -= m.costo_total
    for f in db.scalars(
        select(FaltanteInventario).where(
            FaltanteInventario.referencia_tipo == REFERENCIA_ITEM,
            FaltanteInventario.referencia_id == item.id,
            FaltanteInventario.estado == "abierto",
        )
    ):
        clave = (f.tipo_item, f.item_id)
        cantidades[clave] += f.cantidad_pendiente
        ultimo = motor.ultimo_costo(db, ctx.sede_id, f.tipo_item, f.item_id) or 0
        costos[clave] += costo_linea(f.cantidad_pendiente, Decimal(ultimo))
    nota = f"Pedido {pedido.numero} – {pedido.identificacion}"[:200]
    for (tipo_item, item_id), cantidad in cantidades.items():
        if cantidad <= 0:
            continue
        merma = Merma(
            id=uuid.uuid4(),
            sede_id=ctx.sede_id,
            tipo_item=tipo_item,
            item_id=item_id,
            cantidad=cantidad,
            motivo="pedido_cancelado",
            nota=nota,
            costo_total=costos[(tipo_item, item_id)],
            usuario_id=ctx.usuario_id,
            fecha=ahora(),
        )
        db.add(merma)
        db.flush()
        auditar(
            db,
            ctx,
            "crear",
            "mermas",
            merma.id,
            despues={"cantidad": str(cantidad), "motivo": merma.motivo, "nota": nota},
        )


def _quitar(db: Session, ctx: Contexto, pedido: Pedido, item: PedidoItem, datos: Quitar) -> bool:
    """Devuelve si cocina debe enterarse: la comanda ya salió en papel y no se ha entregado."""
    if datos.destino == "inventario":
        motor.reversar(db, ctx, REFERENCIA_ITEM, item.id)
    else:
        _a_merma(db, ctx, pedido, item)
    item.estado = "quitado"
    item.quitado_motivo = datos.motivo
    item.quitado_destino = datos.destino
    item.quitado_por = ctx.usuario_id
    item.quitado_en = ahora()
    return db.get(Comanda, item.comanda_id).estado != "entregado"


def _imprimir_anulacion(db: Session, ctx: Contexto, items: list[PedidoItem]) -> None:
    """Las comandas ya salieron en papel: un ANULADO para que cocina no prepare (o no termine)
    lo quitado. Lo ya entregado no se anula en cocina."""
    if items:
        _imprimir(
            db,
            ctx,
            items[0].comanda_id,
            lambda papel, tabla, cuchilla: ticket.anulacion(db, ctx, items, papel, tabla, cuchilla),
        )


def quitar_item(
    db: Session, ctx: Contexto, pedido_id: uuid.UUID, item_id: uuid.UUID, datos: Quitar
) -> Pedido:
    pedido = obtener(db, ctx, pedido_id, bloquear=True)
    _requerir_dueno_o_vendedor(ctx, pedido)
    _requerir_abierto(pedido)
    item = next((i for i in pedido.items if i.id == item_id), None)
    if item is None or item.estado != "activo":
        raise NoEncontrado("el producto del pedido", item_id)
    if sum(1 for i in pedido.items if i.estado == "activo") == 1:
        raise Conflicto("PEDIDO_VACIO", "Es el último producto: cancela el pedido.")
    if _quitar(db, ctx, pedido, item, datos):
        _imprimir_anulacion(db, ctx, [item])
    db.flush()
    auditar(
        db,
        ctx,
        "quitar_item",
        "pedidos",
        pedido.id,
        despues={
            "numero": pedido.numero,
            "item": str(item.id),
            "motivo": datos.motivo,
            "destino": datos.destino,
        },
    )
    return pedido


def cancelar(db: Session, ctx: Contexto, pedido_id: uuid.UUID, datos: Quitar) -> Pedido:
    pedido = obtener(db, ctx, pedido_id, bloquear=True)
    _requerir_dueno_o_vendedor(ctx, pedido)
    _requerir_abierto(pedido)
    # Un solo ANULADO con todo lo que cocina tenía pendiente del pedido.
    avisar_cocina = [
        item
        for item in pedido.items
        if item.estado == "activo" and _quitar(db, ctx, pedido, item, datos)
    ]
    _imprimir_anulacion(db, ctx, avisar_cocina)
    pedido.estado = "cancelado"
    pedido.cancelado_por = ctx.usuario_id
    pedido.cancelado_en = ahora()
    pedido.motivo_cancelacion = datos.motivo
    db.flush()
    auditar(
        db,
        ctx,
        "cancelar",
        "pedidos",
        pedido.id,
        antes={"estado": "abierto"},
        despues={"numero": pedido.numero, "motivo": datos.motivo, "destino": datos.destino},
    )
    return pedido


def cobrar(db: Session, ctx: Contexto, pedido_id: uuid.UUID, datos: PedidoCobro):
    """Lo cobra el mesero o la caja. El pedido bloqueado garantiza que, si los dos tocan Cobrar
    a la vez, solo uno crea la venta; el otro recibe PEDIDO_NO_ABIERTO."""
    pedido = obtener(db, ctx, pedido_id, bloquear=True)
    _requerir_abierto(pedido)
    venta = ventas.crear_de_pedido(db, ctx, pedido, datos)
    pedido.estado = "cobrado"
    pedido.venta_id = venta.id
    db.flush()
    auditar(
        db,
        ctx,
        "cobrar",
        "pedidos",
        pedido.id,
        antes={"estado": "abierto"},
        despues={"numero": pedido.numero, "venta": venta.numero},
    )
    return venta


def avanzar_comanda(db: Session, ctx: Contexto, comanda_id: uuid.UUID, desde: str) -> ComandaCocina:
    """Avanza un paso desde el estado que vio quien tocó: un doble toque, o dos cocineros a la
    vez, no saltan de preparando a entregado."""
    comanda = db.scalar(
        select(Comanda)
        .where(Comanda.id == comanda_id, Comanda.sede_id == ctx.sede_id)
        .with_for_update()
    )
    if comanda is None:
        raise NoEncontrado("la comanda", comanda_id)
    if comanda.estado == "entregado":
        raise Conflicto("COMANDA_ENTREGADA", "Esta comanda ya se entregó.")
    if comanda.estado != desde:
        raise Conflicto(
            "COMANDA_CAMBIO",
            f"Esta comanda ya está en {comanda.estado}: el tablero se actualizó.",
            {"estado": comanda.estado},
        )
    antes = comanda.estado
    comanda.estado = SIGUIENTE[antes]
    setattr(comanda, MARCA_DE_TIEMPO[comanda.estado], ahora())
    db.flush()
    auditar(
        db,
        ctx,
        "avanzar",
        "comandas",
        comanda.id,
        antes={"estado": antes},
        despues={"estado": comanda.estado},
    )
    return _cocina(db, [comanda])[0]


def tablero(db: Session, ctx: Contexto) -> list[ComandaCocina]:
    """Lo que cocina tiene por hacer: comandas sin entregar de pedidos vigentes, la más vieja
    primero. Una comanda a la que le quitaron todo ya no aparece."""
    comandas = db.scalars(
        select(Comanda)
        .join(Pedido, Pedido.id == Comanda.pedido_id)
        .where(
            Comanda.sede_id == ctx.sede_id,
            Comanda.estado != "entregado",
            Pedido.estado.in_(("abierto", "cobrado")),
        )
        .order_by(Comanda.creada_en, Comanda.numero)
    ).all()
    return [c for c in _cocina(db, comandas) if c.items]


def _cocina(db: Session, comandas: list[Comanda]) -> list[ComandaCocina]:
    items = db.scalars(
        select(PedidoItem)
        .where(PedidoItem.comanda_id.in_({c.id for c in comandas}), PedidoItem.estado == "activo")
        .order_by(PedidoItem.orden)
    ).all()
    productos = dict(
        db.execute(
            select(Producto.id, Producto.nombre).where(
                Producto.id.in_({i.producto_id for i in items})
            )
        ).all()
    )
    mods = dict(
        db.execute(
            select(Modificador.id, Modificador.nombre).where(
                Modificador.id.in_({m.modificador_id for i in items for m in i.modificadores})
            )
        ).all()
    )
    pedidos = {c.pedido_id: c.pedido for c in comandas}
    meseros = dict(
        db.execute(
            select(Usuario.id, Usuario.nombre).where(
                Usuario.id.in_({p.usuario_id for p in pedidos.values()})
            )
        ).all()
    )
    por_comanda: dict[uuid.UUID, list[ItemCocina]] = defaultdict(list)
    for i in items:
        por_comanda[i.comanda_id].append(
            ItemCocina(
                id=i.id,
                cantidad=i.cantidad,
                producto=productos.get(i.producto_id, ""),
                modificadores=[mods.get(m.modificador_id, "") for m in i.modificadores],
                nota=i.nota,
            )
        )
    return [
        ComandaCocina(
            id=c.id,
            numero=c.numero,
            estado=c.estado,
            creada_en=c.creada_en,
            pedido_id=c.pedido_id,
            pedido_numero=pedidos[c.pedido_id].numero,
            identificacion=pedidos[c.pedido_id].identificacion,
            mesero=meseros.get(pedidos[c.pedido_id].usuario_id, ""),
            items=por_comanda[c.id],
        )
        for c in comandas
    ]


# --- Consultas ------------------------------------------------------------------------------


def listar(db: Session, ctx: Contexto, estado: str) -> list[PedidoSalida]:
    consulta = select(Pedido).where(Pedido.sede_id == ctx.sede_id, Pedido.estado == estado)
    return [salida(db, p) for p in db.scalars(consulta.order_by(Pedido.fecha, Pedido.numero))]


def salida(db: Session, p: Pedido) -> PedidoSalida:
    productos = dict(
        db.execute(
            select(Producto.id, Producto.nombre).where(
                Producto.id.in_({i.producto_id for i in p.items})
            )
        ).all()
    )
    mods = dict(
        db.execute(
            select(Modificador.id, Modificador.nombre).where(
                Modificador.id.in_({m.modificador_id for i in p.items for m in i.modificadores})
            )
        ).all()
    )
    numeros = {c.id: c.numero for c in p.comandas}
    # La primera impresión de cada comanda (la que salió al enviarla).
    trabajos: dict[uuid.UUID, uuid.UUID] = {}
    for referencia, trabajo_id in db.execute(
        select(TrabajoImpresion.referencia_id, TrabajoImpresion.id)
        .where(TrabajoImpresion.referencia_id.in_(numeros), TrabajoImpresion.tipo == "comanda")
        .order_by(TrabajoImpresion.creado_en.desc())
    ):
        trabajos[referencia] = trabajo_id
    activos = [i for i in p.items if i.estado == "activo"]
    return PedidoSalida(
        id=p.id,
        numero=p.numero,
        identificacion=p.identificacion,
        tipo_servicio=p.tipo_servicio,
        estado=p.estado,
        usuario_id=p.usuario_id,
        usuario=db.scalar(select(Usuario.nombre).where(Usuario.id == p.usuario_id)) or "",
        fecha=p.fecha,
        venta_id=p.venta_id,
        total=sum(i.bruto - i.descuento for i in activos),
        items=[
            PedidoItemSalida(
                id=i.id,
                comanda_numero=numeros.get(i.comanda_id, 0),
                producto_id=i.producto_id,
                producto=productos.get(i.producto_id, ""),
                cantidad=i.cantidad,
                precio_unitario=i.precio_unitario,
                modificadores=[
                    ModificadorPedido(
                        modificador_id=m.modificador_id,
                        nombre=mods.get(m.modificador_id, ""),
                        precio=m.precio,
                    )
                    for m in i.modificadores
                ],
                bruto=i.bruto,
                descuento=i.descuento,
                subtotal=i.bruto - i.descuento,
                nota=i.nota,
                estado=i.estado,
                quitado_motivo=i.quitado_motivo,
                quitado_destino=i.quitado_destino,
            )
            for i in p.items
        ],
        comandas=[
            ComandaSalida(
                id=c.id,
                numero=c.numero,
                estado=c.estado,
                creada_en=c.creada_en,
                trabajo_impresion_id=trabajos.get(c.id),
            )
            for c in p.comandas
        ],
    )

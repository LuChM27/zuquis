"""Comandas para cocina en la impresora POS (#64). Sin precios: solo qué preparar."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import Contexto
from app.modules.auth.models import Usuario
from app.modules.carta.models import Modificador, Producto
from app.modules.configuracion import service as configuracion
from app.modules.pedidos.models import Comanda, Pedido, PedidoItem
from app.modules.ventas.comprobante import SERVICIO, _cantidad
from app.shared.escpos import COLUMNAS, Ticket
from app.shared.fechas import a_local


def _encabezado(
    db: Session, ctx: Contexto, pedido: Pedido, papel: str, tabla: int, cuchilla: bool
) -> Ticket:
    negocio = configuracion.valor(db, ctx.sede_id, "negocio")
    t = Ticket(COLUMNAS[papel], tabla, cuchilla)
    t.texto(negocio.nombre, negrita=True, alinear="centro")
    t.linea()
    t.texto(f"PEDIDO {pedido.numero}", negrita=True, doble=True)
    t.texto(pedido.identificacion, negrita=True, doble=True)
    return t


def _nombre(db: Session, modelo, id_) -> str:
    return db.scalar(select(modelo.nombre).where(modelo.id == id_)) or ""


def comanda(
    db: Session, ctx: Contexto, c: Comanda, papel: str, tabla: int, cuchilla: bool = True
) -> bytes:
    pedido = c.pedido
    t = _encabezado(db, ctx, pedido, papel, tabla, cuchilla)
    if c.numero > 1:
        t.texto("ADICIÓN", negrita=True, doble=True)
    mesero = _nombre(db, Usuario, pedido.usuario_id)
    t.texto(f"Comanda {c.numero} · {mesero} · {a_local(c.creada_en):%H:%M}")
    t.texto(SERVICIO.get(pedido.tipo_servicio, ""))
    t.linea()
    for i in pedido.items:
        if i.comanda_id != c.id or i.estado != "activo":
            continue
        t.texto(f"{_cantidad(i.cantidad)} x {_nombre(db, Producto, i.producto_id)}", doble=True)
        for m in i.modificadores:
            t.texto(f"  + {_nombre(db, Modificador, m.modificador_id)}")
        if i.nota:
            t.texto(f"  > {i.nota}", negrita=True)
    t.saltos(2)
    return t.cortar().bytes()


def anulacion(
    db: Session,
    ctx: Contexto,
    items: list[PedidoItem],
    papel: str,
    tabla: int,
    cuchilla: bool = True,
) -> bytes:
    """Lo que cocina ya tenía y ya no debe preparar (un producto, o todo un pedido cancelado)."""
    t = _encabezado(db, ctx, items[0].pedido, papel, tabla, cuchilla)
    t.texto("ANULADO", negrita=True, doble=True)
    t.linea()
    for item in items:
        t.texto(
            f"{_cantidad(item.cantidad)} x {_nombre(db, Producto, item.producto_id)}", doble=True
        )
    if items[0].quitado_motivo:
        t.texto(f"  {items[0].quitado_motivo}")
    t.saltos(2)
    return t.cortar().bytes()

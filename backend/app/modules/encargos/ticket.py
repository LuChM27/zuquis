"""Orden de producción de un encargo para la impresora POS (#64). Sin precios ni abonos."""

from sqlalchemy.orm import Session

from app.core.deps import Contexto
from app.modules.configuracion import service as configuracion
from app.modules.encargos.schemas import EncargoSalida
from app.modules.ventas.comprobante import _cantidad
from app.shared.escpos import COLUMNAS, Ticket
from app.shared.pdf import fecha_hora


def orden(
    db: Session, ctx: Contexto, e: EncargoSalida, papel: str, tabla: int, cuchilla: bool = True
) -> bytes:
    negocio = configuracion.valor(db, ctx.sede_id, "negocio")
    t = Ticket(COLUMNAS[papel], tabla, cuchilla)
    t.texto(negocio.nombre, negrita=True, alinear="centro")
    t.linea()
    t.texto(f"ORDEN DE ENCARGO {e.numero}", negrita=True)
    t.texto(f"Cliente: {e.cliente.nombre}")
    t.texto(f"Entrega: {fecha_hora(e.fecha_entrega)}", negrita=True, doble=True)
    if e.tipo_entrega == "domicilio":
        t.texto(f"Domicilio: {e.direccion_entrega or 'sin dirección'}")
    else:
        t.texto("Recoge en el local")
    t.linea()
    for i in e.items:
        t.texto(f"{_cantidad(i.cantidad)} x {i.descripcion}", doble=True)
        if i.decoracion:
            t.texto(f"  Decoración: {i.decoracion}", negrita=True)
    if e.observaciones:
        t.linea()
        t.texto(f"Observaciones: {e.observaciones}")
    t.saltos(2)
    return t.cortar().bytes()

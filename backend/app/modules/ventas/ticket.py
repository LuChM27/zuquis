"""Comprobante de venta para la impresora POS (#63). Mismo contenido que el PDF."""

from sqlalchemy.orm import Session

from app.core.deps import Contexto
from app.modules.configuracion import service as configuracion
from app.modules.ventas.comprobante import LEYENDA, SERVICIO, _cantidad
from app.modules.ventas.schemas import VentaSalida
from app.shared.escpos import COLUMNAS, Ticket
from app.shared.pdf import fecha_hora, pesos


def comprobante(
    db: Session, ctx: Contexto, v: VentaSalida, papel: str, tabla: int, cuchilla: bool = True
) -> bytes:
    negocio = configuracion.valor(db, ctx.sede_id, "negocio")
    t = Ticket(COLUMNAS[papel], tabla, cuchilla)
    t.texto(negocio.nombre, negrita=True, doble=True, alinear="centro")
    for dato in (negocio.nit and f"NIT {negocio.nit}", negocio.direccion, negocio.telefono):
        if dato:
            t.texto(dato, alinear="centro")
    t.linea()
    t.texto(f"Comprobante n.º {v.numero:04d}", negrita=True)
    t.texto(fecha_hora(v.fecha))
    encargo = f" · Encargo n.º {v.encargo_numero:04d}" if v.encargo_numero else ""
    t.texto(f"{SERVICIO.get(v.tipo_servicio, '')}{encargo}")
    t.texto(f"Atendió: {v.cajero}")
    if v.estado == "anulada":
        t.texto(f"ANULADA · {v.motivo_anulacion}", negrita=True)
    t.linea()
    for i in v.items:
        t.columnas2(f"{_cantidad(i.cantidad)} × {i.producto}", pesos(i.subtotal))
        for m in i.modificadores:
            t.texto(f"  + {m.nombre}")
        if i.nota:
            t.texto(f"  {i.nota}")
        if i.descuento:
            t.texto(f"  Descuento {pesos(-i.descuento)}")
    t.linea()
    t.columnas2("Subtotal", pesos(v.subtotal))
    if v.descuento_total:
        motivo = f" · {v.descuento_motivo}" if v.descuento_motivo else ""
        t.columnas2(f"Descuento{motivo}", pesos(-v.descuento_total))
    t.columnas2("Total de la venta", pesos(v.total), negrita=True)
    if v.propina:
        t.columnas2("Propina (aparte, no es venta)", pesos(v.propina))
    if v.valor_domicilio:
        t.columnas2("Domicilio (del domiciliario)", pesos(v.valor_domicilio))
    if v.abonos_aplicados:
        t.columnas2("Abonos ya recibidos", pesos(-v.abonos_aplicados))
    t.columnas2("Total cobrado", pesos(v.cobrado), negrita=True)
    t.linea()
    t.texto("Cómo pagó", negrita=True)
    for p in v.pagos:
        recibido = f" · recibido {pesos(p.recibido)}" if p.recibido else ""
        t.columnas2(f"{p.metodo}{recibido}", pesos(p.monto))
    if v.cambio:
        t.columnas2("Cambio", pesos(v.cambio), negrita=True)
    if not v.pagos:
        t.texto(
            "Pagado con los abonos del encargo." if v.abonos_aplicados else "Cortesía: sin cobro."
        )
    t.saltos()
    t.texto(LEYENDA, alinear="centro")
    t.texto("¡Gracias por tu compra!", alinear="centro")
    t.saltos(2)
    return t.cortar().bytes()

"""Resumen de cierre de caja para la impresora POS (#63). Mismo contenido que el PDF."""

from sqlalchemy.orm import Session

from app.core.deps import Contexto
from app.modules.caja.schemas import SesionDetalle
from app.modules.configuracion import service as configuracion
from app.shared.escpos import COLUMNAS, Ticket
from app.shared.pdf import fecha_hora, pesos


def cierre(
    db: Session, ctx: Contexto, d: SesionDetalle, papel: str, tabla: int, cuchilla: bool = True
) -> bytes:
    negocio = configuracion.valor(db, ctx.sede_id, "negocio")
    t = Ticket(COLUMNAS[papel], tabla, cuchilla)
    t.texto(negocio.nombre, negrita=True, doble=True, alinear="centro")
    t.texto("Resumen de caja", negrita=True, alinear="centro")
    t.linea()
    t.texto(f"Abierta {fecha_hora(d.abierta_en)} por {d.responsable}")
    t.columnas2("Base", pesos(d.base_inicial))
    t.texto(f"Cerrada {fecha_hora(d.cerrada_en)}" if d.cerrada_en else "Caja abierta")
    t.linea()
    t.texto("Arqueo", negrita=True)
    for a in d.arqueos:
        t.texto(a.metodo, negrita=True)
        t.columnas2("  Debería haber", pesos(a.esperado))
        t.columnas2("  Contado", "—" if a.contado is None else pesos(a.contado))
        t.columnas2("  Diferencia", "—" if a.diferencia is None else pesos(a.diferencia))
    if d.observacion:
        t.texto(f"Observación: {d.observacion}")
    t.linea()
    t.texto("De dónde sale el efectivo", negrita=True)
    for x in d.efectivo:
        t.columnas2(x.concepto, pesos(x.monto))
    t.columnas2("Debería haber en efectivo", pesos(d.efectivo_esperado), negrita=True)
    t.linea()
    t.texto("Resumen del turno", negrita=True)
    r = d.resumen
    for texto, monto in (
        ("Ventas del turno", r.ventas),
        ("Abonos recibidos", r.abonos),
        ("Propinas (dinero de terceros)", r.propinas),
        ("Gastos pagados de la caja", r.gastos),
        ("Domicilios entregados al domiciliario", r.domicilios_entregados),
        ("Pagos a proveedores", r.pagos_proveedores),
        ("Anulaciones", r.anulaciones),
    ):
        t.columnas2(texto, pesos(monto))
    t.saltos(2)
    return t.cortar().bytes()

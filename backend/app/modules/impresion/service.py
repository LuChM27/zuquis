"""Cola de impresión para la impresora POS (#63).

El ticket se arma en ESC/POS al encolar y queda guardado: lo que se imprime es la foto del
momento en que se pidió. El programa de impresión del PC toma los trabajos e informa el
resultado (ver la parte de agentes más abajo).
"""

import uuid

from sqlalchemy.orm import Session

from app.core.deps import Contexto
from app.modules.configuracion import service as configuracion
from app.modules.impresion.models import TrabajoImpresion
from app.shared.errores import Conflicto, NoEncontrado, SinPermiso
from app.shared.escpos import COLUMNAS, Ticket
from app.shared.fechas import ahora

# Quién puede imprimir cada tipo: los mismos permisos que ver su PDF.
PERMISOS = {
    "comprobante": ("ventas.crear", "ventas.anular", "reportes.ver"),
    "cierre": ("caja.cerrar", "reportes.ver", "reportes.ver_caja_propia"),
    "prueba": ("config.editar",),
}
TODOS_LOS_PERMISOS = tuple(sorted({p for ps in PERMISOS.values() for p in ps}))


def _pagina_de_prueba(db: Session, ctx: Contexto, papel: str, tabla: int) -> bytes:
    negocio = configuracion.valor(db, ctx.sede_id, "negocio")
    t = Ticket(COLUMNAS[papel], tabla)
    t.texto(negocio.nombre, negrita=True, doble=True, alinear="centro")
    t.texto("Página de prueba", negrita=True, alinear="centro")
    t.linea()
    t.texto(f"Papel de {papel}: {COLUMNAS[papel]} caracteres por línea")
    t.texto("".join(str(i % 10) for i in range(1, COLUMNAS[papel] + 1)))
    t.texto("Tildes: áéíóú ÁÉÍÓÚ ñÑ ü ¿? ¡!")
    t.columnas2("Total", "$12.500", negrita=True)
    t.saltos(2)
    return t.cortar().bytes()


def _contenido(db: Session, ctx: Contexto, tipo: str, referencia_id: uuid.UUID | None) -> bytes:
    impresora = configuracion.valor(db, ctx.sede_id, "impresora")
    papel, tabla = impresora.papel, impresora.tabla_caracteres
    if tipo == "comprobante":
        from app.modules.ventas import service as ventas
        from app.modules.ventas import ticket

        v = ventas.salida(db, ventas.obtener(db, ctx, referencia_id))
        uno = ticket.comprobante(db, ctx, v, papel, tabla)
        return uno * impresora.copias
    if tipo == "cierre":
        from app.modules.caja import cierre, ticket

        return ticket.cierre(db, ctx, cierre.detalle(db, ctx, referencia_id), papel, tabla)
    return _pagina_de_prueba(db, ctx, papel, tabla)


def encolar(
    db: Session, ctx: Contexto, tipo: str, referencia_id: uuid.UUID | None
) -> TrabajoImpresion:
    permisos = PERMISOS[tipo]
    if not any(ctx.puede(p) for p in permisos):
        raise SinPermiso(" | ".join(permisos))
    trabajo = TrabajoImpresion(
        sede_id=ctx.sede_id,
        tipo=tipo,
        referencia_id=referencia_id,
        contenido=_contenido(db, ctx, tipo, referencia_id),
        estado="pendiente",
        intentos=0,
    )
    db.add(trabajo)
    db.flush()
    db.refresh(trabajo)
    return trabajo


def obtener(db: Session, ctx: Contexto, trabajo_id: uuid.UUID) -> TrabajoImpresion:
    trabajo = db.get(TrabajoImpresion, trabajo_id)
    if trabajo is None or trabajo.sede_id != ctx.sede_id:
        raise NoEncontrado("el trabajo de impresión", trabajo_id)
    return trabajo


def reintentar(db: Session, ctx: Contexto, trabajo_id: uuid.UUID) -> TrabajoImpresion:
    trabajo = obtener(db, ctx, trabajo_id)
    if trabajo.estado != "fallido":
        raise Conflicto("NO_FALLIDO", "Solo se reintenta un trabajo que falló.")
    trabajo.estado, trabajo.intentos, trabajo.ultimo_error = "pendiente", 0, None
    trabajo.disponible_desde = ahora()
    db.flush()
    return trabajo

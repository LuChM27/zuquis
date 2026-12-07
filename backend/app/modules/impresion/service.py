"""Cola de impresión para la impresora POS (#63).

El ticket se arma en ESC/POS al encolar y queda guardado: lo que se imprime es la foto del
momento en que se pidió. El programa de impresión del PC toma los trabajos e informa el
resultado (ver la parte de agentes más abajo).
"""

import secrets
import uuid
from datetime import timedelta

from sqlalchemy import and_, case, select, update
from sqlalchemy.orm import Session

from app.core.deps import Contexto
from app.core.seguridad import hash_refresh
from app.modules.auditoria.service import auditar
from app.modules.configuracion import service as configuracion
from app.modules.impresion.models import AgenteImpresion, TrabajoImpresion
from app.shared.errores import Conflicto, NoAutenticado, NoEncontrado, SinPermiso
from app.shared.escpos import COLUMNAS, Ticket
from app.shared.fechas import ahora

# Quién puede imprimir cada tipo: los mismos permisos que ver su PDF.
PERMISOS = {
    "comprobante": ("ventas.crear", "ventas.anular", "reportes.ver"),
    "cierre": ("caja.cerrar", "reportes.ver", "reportes.ver_caja_propia"),
    "prueba": ("config.editar",),
    "comanda": ("pedidos.tomar", "pedidos.preparar", "ventas.crear"),
    "orden_encargo": ("encargos.crear",),
}
TODOS_LOS_PERMISOS = tuple(sorted({p for ps in PERMISOS.values() for p in ps}))


def _pagina_de_prueba(db: Session, ctx: Contexto, papel: str, tabla: int, cuchilla: bool) -> bytes:
    negocio = configuracion.valor(db, ctx.sede_id, "negocio")
    t = Ticket(COLUMNAS[papel], tabla, cuchilla)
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
    papel, tabla, cuchilla = impresora.papel, impresora.tabla_caracteres, impresora.cortar_papel
    if tipo == "comprobante":
        from app.modules.ventas import service as ventas
        from app.modules.ventas import ticket

        v = ventas.salida(db, ventas.obtener(db, ctx, referencia_id))
        uno = ticket.comprobante(db, ctx, v, papel, tabla, cuchilla)
        return uno * impresora.copias
    if tipo == "cierre":
        from app.modules.caja import cierre, ticket

        return ticket.cierre(
            db, ctx, cierre.detalle(db, ctx, referencia_id), papel, tabla, cuchilla
        )
    if tipo == "comanda":
        from app.modules.pedidos import service as pedidos
        from app.modules.pedidos import ticket

        return ticket.comanda(
            db, ctx, pedidos.obtener_comanda(db, ctx, referencia_id), papel, tabla, cuchilla
        )
    if tipo == "orden_encargo":
        from app.modules.encargos import service as encargos
        from app.modules.encargos import ticket

        e = encargos.salida(db, ctx, encargos.obtener(db, ctx, referencia_id))
        return ticket.orden(db, ctx, e, papel, tabla, cuchilla)
    return _pagina_de_prueba(db, ctx, papel, tabla, cuchilla)


def encolar(
    db: Session, ctx: Contexto, tipo: str, referencia_id: uuid.UUID | None
) -> TrabajoImpresion:
    permisos = PERMISOS[tipo]
    if not any(ctx.puede(p) for p in permisos):
        raise SinPermiso(" | ".join(permisos))
    return encolar_interno(db, ctx, tipo, referencia_id, _contenido(db, ctx, tipo, referencia_id))


def encolar_interno(
    db: Session, ctx: Contexto, tipo: str, referencia_id: uuid.UUID | None, contenido: bytes
) -> TrabajoImpresion:
    """Lo encola el sistema (la comanda al tomar un pedido): el permiso ya se revisó al pedir."""
    trabajo = TrabajoImpresion(
        sede_id=ctx.sede_id,
        tipo=tipo,
        referencia_id=referencia_id,
        contenido=contenido,
        estado="pendiente",
        intentos=0,
    )
    db.add(trabajo)
    db.flush()
    db.refresh(trabajo)
    return trabajo


def obtener(db: Session, ctx: Contexto, trabajo_id: uuid.UUID) -> TrabajoImpresion:
    """Solo lo ve quien podría imprimirlo: mismo permiso y, en un cierre, una caja visible."""
    trabajo = db.get(TrabajoImpresion, trabajo_id)
    if trabajo is None or trabajo.sede_id != ctx.sede_id:
        raise NoEncontrado("el trabajo de impresión", trabajo_id)
    permisos = PERMISOS.get(trabajo.tipo, ())
    if not any(ctx.puede(p) for p in permisos):
        raise NoEncontrado("el trabajo de impresión", trabajo_id)
    if trabajo.tipo == "cierre":
        from app.modules.caja import cierre

        try:
            cierre.detalle(db, ctx, trabajo.referencia_id)
        except NoEncontrado:
            raise NoEncontrado("el trabajo de impresión", trabajo_id) from None
    return trabajo


def reintentar(db: Session, ctx: Contexto, trabajo_id: uuid.UUID) -> TrabajoImpresion:
    trabajo = obtener(db, ctx, trabajo_id)
    if trabajo.estado != "fallido":
        raise Conflicto("NO_FALLIDO", "Solo se reintenta un trabajo que falló.")
    trabajo.estado, trabajo.intentos, trabajo.ultimo_error = "pendiente", 0, None
    trabajo.disponible_desde = ahora()
    db.flush()
    return trabajo


# --- Programas de impresión (agentes) ------------------------------------------------------

ESPERA_TRAS_ERROR = timedelta(seconds=15)
TRABAJO_COLGADO = timedelta(seconds=60)
CONECTADO_SI_CONTACTO = timedelta(seconds=10)
INTENTOS_MAXIMOS = 3
# Un ticket que esperó más que esto ya no sirve (el PC estuvo apagado): no se imprime tarde.
VENCE_EN_COLA = timedelta(minutes=10)


def crear_agente(db: Session, ctx: Contexto, nombre: str) -> tuple[AgenteImpresion, str]:
    """Devuelve el agente y su token; el token solo se conoce aquí (se guarda su hash)."""
    token = secrets.token_urlsafe(32)
    agente = AgenteImpresion(sede_id=ctx.sede_id, nombre=nombre, token_hash=hash_refresh(token))
    db.add(agente)
    db.flush()
    auditar(db, ctx, "crear", "agente_impresion", agente.id, despues={"nombre": nombre})
    return agente, token


def listar_agentes(db: Session, ctx: Contexto) -> list[dict]:
    limite = ahora() - CONECTADO_SI_CONTACTO
    return [
        {
            "id": a.id,
            "nombre": a.nombre,
            "ultimo_contacto": a.ultimo_contacto,
            "conectado": a.revocado_en is None
            and a.ultimo_contacto is not None
            and a.ultimo_contacto > limite,
            "revocado": a.revocado_en is not None,
        }
        for a in db.scalars(
            select(AgenteImpresion)
            .where(AgenteImpresion.sede_id == ctx.sede_id)
            .order_by(AgenteImpresion.creado_en)
        )
    ]


def revocar_agente(db: Session, ctx: Contexto, agente_id: uuid.UUID) -> None:
    agente = db.get(AgenteImpresion, agente_id)
    if agente is None or agente.sede_id != ctx.sede_id:
        raise NoEncontrado("el programa de impresión", agente_id)
    if agente.revocado_en is None:
        agente.revocado_en = ahora()
        auditar(db, ctx, "revocar", "agente_impresion", agente.id)
    db.flush()


def agente_por_token(db: Session, token: str | None) -> AgenteImpresion:
    agente = (
        db.scalar(select(AgenteImpresion).where(AgenteImpresion.token_hash == hash_refresh(token)))
        if token
        else None
    )
    if agente is None or agente.revocado_en is not None:
        raise NoAutenticado("El programa de impresión no tiene un token válido.", "AGENTE_INVALIDO")
    return agente


def tomar_siguiente(db: Session, agente: AgenteImpresion) -> TrabajoImpresion | None:
    """El trabajo más antiguo listo para imprimir; dos consultas a la vez nunca reciben el mismo."""
    momento = ahora()
    agente.ultimo_contacto = momento
    db.execute(
        update(TrabajoImpresion)
        .where(
            TrabajoImpresion.sede_id == agente.sede_id,
            TrabajoImpresion.estado == "pendiente",
            TrabajoImpresion.disponible_desde < momento - VENCE_EN_COLA,
        )
        .values(estado="fallido", ultimo_error="Venció en la cola: no se imprimió a tiempo.")
    )
    # Un trabajo tomado que nunca se informó (el programa se cayó) vuelve a la cola, contando
    # el intento: si tumba el programa cada vez, al tercero queda fallido en vez de girar sin fin.
    colgados = and_(
        TrabajoImpresion.sede_id == agente.sede_id,
        TrabajoImpresion.estado == "imprimiendo",
        TrabajoImpresion.tomado_en < momento - TRABAJO_COLGADO,
    )
    db.execute(
        update(TrabajoImpresion)
        .where(colgados)
        .values(
            intentos=TrabajoImpresion.intentos + 1,
            estado=case(
                (TrabajoImpresion.intentos + 1 >= INTENTOS_MAXIMOS, "fallido"),
                else_="pendiente",
            ),
            ultimo_error="El programa de impresión dejó de responder mientras imprimía.",
            disponible_desde=momento,
        )
    )
    trabajo = db.scalar(
        select(TrabajoImpresion)
        .where(
            TrabajoImpresion.sede_id == agente.sede_id,
            TrabajoImpresion.estado == "pendiente",
            TrabajoImpresion.disponible_desde <= momento,
        )
        .order_by(TrabajoImpresion.creado_en)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if trabajo is not None:
        trabajo.estado, trabajo.tomado_en, trabajo.agente_id = "imprimiendo", momento, agente.id
    db.flush()
    return trabajo


def informar(
    db: Session, agente: AgenteImpresion, trabajo_id: uuid.UUID, ok: bool, error: str | None
) -> TrabajoImpresion:
    agente.ultimo_contacto = ahora()
    trabajo = db.scalar(
        select(TrabajoImpresion).where(TrabajoImpresion.id == trabajo_id).with_for_update()
    )
    if trabajo is None or trabajo.sede_id != agente.sede_id:
        raise NoEncontrado("el trabajo de impresión", trabajo_id)
    if trabajo.estado != "imprimiendo" or trabajo.agente_id != agente.id:
        raise Conflicto("NO_TOMADO", "Este programa no tiene ese trabajo en impresión.")
    if ok:
        trabajo.estado, trabajo.impreso_en = "impreso", ahora()
    else:
        trabajo.intentos += 1
        trabajo.ultimo_error = (error or "Error sin detalle")[:200]
        if trabajo.intentos >= INTENTOS_MAXIMOS:
            trabajo.estado = "fallido"
        else:
            trabajo.estado = "pendiente"
            trabajo.disponible_desde = ahora() + ESPERA_TRAS_ERROR
    db.flush()
    return trabajo


# --- Limpieza nocturna -----------------------------------------------------------------------

GUARDAR_CONTENIDO = timedelta(days=30)


def purgar_contenido_viejo(db: Session) -> int:
    """Quita los bytes de los tickets terminados hace más de un mes; el registro se conserva."""
    resultado = db.execute(
        update(TrabajoImpresion)
        .where(
            TrabajoImpresion.estado.in_(("impreso", "fallido")),
            TrabajoImpresion.creado_en < ahora() - GUARDAR_CONTENIDO,
            TrabajoImpresion.contenido != b"",
        )
        .values(contenido=b"")
    )
    return resultado.rowcount or 0

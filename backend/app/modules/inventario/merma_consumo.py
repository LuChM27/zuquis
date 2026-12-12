"""Qué pasa con lo que ya salió del inventario cuando se cancela algo (spec 2026-12-12, §1b).

Al quitar un producto de un pedido, cancelar un pedido o un encargo en producción, o anular una
venta, quien cancela decide por cada insumo (o producto por lote) cuánto se perdió. Lo perdido
queda como merma; el resto vuelve:

- primero se anula lo que salió como faltante (nunca salió de un lote);
- luego regresa a los lotes de donde salió, con su costo original, empezando por el lote más
  reciente.

La merma toma lo demás, con el costo de lo consumido; su parte de faltante sigue abierta (eso sí
se usó y el próximo lote lo descuenta).
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core.deps import Contexto
from app.modules.auditoria.service import auditar
from app.modules.carta.models import Producto
from app.modules.inventario import motor
from app.modules.inventario.models import (
    FaltanteInventario,
    Insumo,
    Lote,
    Merma,
    MovimientoInventario,
)
from app.modules.inventario.schemas import ConsumoFila
from app.shared.dinero import costo_linea
from app.shared.errores import ErrorNegocio
from app.shared.fechas import ahora

Clave = tuple[str, uuid.UUID]
Referencia = tuple[str, uuid.UUID]


@dataclass
class _Salida:
    """Lo que salió de un lote por una referencia (neto de devoluciones anteriores)."""

    lote: Lote
    referencia: Referencia
    cantidad: Decimal = Decimal(0)


@dataclass
class _Grupo:
    salidas: list[_Salida] = field(default_factory=list)
    faltantes: list[FaltanteInventario] = field(default_factory=list)
    costo_lotes: int = 0

    @property
    def de_lotes(self) -> Decimal:
        return sum((s.cantidad for s in self.salidas), Decimal(0))

    @property
    def de_faltantes(self) -> Decimal:
        return sum((f.cantidad_pendiente for f in self.faltantes), Decimal(0))

    @property
    def salido(self) -> Decimal:
        return self.de_lotes + self.de_faltantes


def _de(columna_tipo, columna_id, referencias: list[Referencia]):
    return or_(*(and_(columna_tipo == t, columna_id == i) for t, i in referencias))


def _grupos(db: Session, referencias: list[Referencia], bloquear: bool) -> dict[Clave, _Grupo]:
    grupos: dict[Clave, _Grupo] = defaultdict(_Grupo)
    if not referencias:
        return grupos
    # Los faltantes van primero y bloqueados, en el mismo orden que `motor._regularizar_faltantes`:
    # si una compra los está regularizando, se espera a que termine y los movimientos que dejó
    # con estas referencias se leen abajo (no se pierde lo que tomó del lote nuevo).
    consulta_faltantes = (
        select(FaltanteInventario)
        .where(
            _de(FaltanteInventario.referencia_tipo, FaltanteInventario.referencia_id, referencias),
            FaltanteInventario.estado == "abierto",
        )
        .order_by(FaltanteInventario.creado_en, FaltanteInventario.id)
    )
    faltantes = db.scalars(
        consulta_faltantes.with_for_update() if bloquear else consulta_faltantes
    ).all()
    movimientos = db.scalars(
        select(MovimientoInventario).where(
            _de(
                MovimientoInventario.referencia_tipo,
                MovimientoInventario.referencia_id,
                referencias,
            )
        )
    ).all()
    consulta = select(Lote).where(Lote.id.in_({m.lote_id for m in movimientos})).order_by(Lote.id)
    lotes = {
        lote.id: lote for lote in db.scalars(consulta.with_for_update() if bloquear else consulta)
    }
    salidas: dict[tuple[uuid.UUID, Referencia], _Salida] = {}
    for m in movimientos:
        clave = (m.tipo_item, m.item_id)
        grupo = grupos[clave]
        grupo.costo_lotes -= m.costo_total
        referencia = (m.referencia_tipo, m.referencia_id)
        salida = salidas.get((m.lote_id, referencia))
        if salida is None:
            salida = salidas[(m.lote_id, referencia)] = _Salida(lotes[m.lote_id], referencia)
            grupo.salidas.append(salida)
        salida.cantidad -= m.cantidad
    for f in faltantes:
        grupos[(f.tipo_item, f.item_id)].faltantes.append(f)
    for grupo in grupos.values():
        grupo.salidas = [s for s in grupo.salidas if s.cantidad > 0]
        # Vuelve primero al lote más reciente: el más antiguo sigue saliendo primero (PEPS).
        grupo.salidas.sort(key=lambda s: (s.lote.fecha_ingreso, s.lote.id), reverse=True)
    return {clave: g for clave, g in grupos.items() if g.salido > 0}


def _costo_faltante(db: Session, sede_id: uuid.UUID, clave: Clave, cantidad: Decimal) -> int:
    ultimo = motor.ultimo_costo(db, sede_id, clave[0], clave[1]) or 0
    return costo_linea(cantidad, Decimal(ultimo))


def consumo(db: Session, sede_id: uuid.UUID, referencias: list[Referencia]) -> list[ConsumoFila]:
    """Lo que salió por esas referencias, sumado por insumo o producto, para la ventana."""
    filas = []
    for (tipo_item, item_id), grupo in _grupos(db, referencias, bloquear=False).items():
        if tipo_item == "insumo":
            insumo = db.get(Insumo, item_id)
            nombre, unidad = insumo.nombre, insumo.unidad_base
        else:
            nombre, unidad = db.get(Producto, item_id).nombre, "und"
        costo = grupo.costo_lotes + _costo_faltante(
            db, sede_id, (tipo_item, item_id), grupo.de_faltantes
        )
        filas.append(
            ConsumoFila(
                tipo_item=tipo_item,
                item_id=item_id,
                nombre=nombre,
                unidad=unidad,
                cantidad=grupo.salido,
                costo_total=costo,
            )
        )
    return sorted(filas, key=lambda f: f.nombre.lower())


def resolver_consumo(
    db: Session,
    ctx: Contexto,
    referencias: list[Referencia],
    merma: dict[Clave, Decimal],
    motivo: str,
    nota: str,
) -> None:
    """Deja como merma lo indicado en ``merma`` (por insumo o producto) y devuelve el resto."""
    grupos = _grupos(db, referencias, bloquear=True)
    for clave, cantidad in merma.items():
        salido = grupos[clave].salido if clave in grupos else Decimal(0)
        if cantidad < 0 or cantidad > salido:
            raise ErrorNegocio(
                "MERMA_INVALIDA",
                "La merma de cada insumo va de cero a lo que salió del inventario.",
                {"tipo_item": clave[0], "item_id": str(clave[1]), "salio": str(salido)},
                status=422,
            )
    for clave, grupo in grupos.items():
        perdido = merma.get(clave, Decimal(0))
        vuelve = grupo.salido - perdido
        costo_total = grupo.costo_lotes + _costo_faltante(
            db, ctx.sede_id, clave, grupo.de_faltantes
        )
        costo_devuelto = 0
        for f in grupo.faltantes:
            parte = min(vuelve, f.cantidad_pendiente)
            if parte <= 0:
                break
            costo_devuelto += _costo_faltante(db, ctx.sede_id, clave, parte)
            f.cantidad_pendiente -= parte
            if f.cantidad_pendiente == 0:
                f.estado = "anulado"
            vuelve -= parte
        for s in grupo.salidas:
            parte = min(vuelve, s.cantidad)
            if parte <= 0:
                break
            costo = costo_linea(parte, s.lote.costo_unitario)
            s.lote.cantidad_disponible += parte
            motor._movimiento(
                db, ctx, s.lote, "reverso_anulacion", parte, costo, s.referencia[0], s.referencia[1]
            )
            costo_devuelto += costo
            vuelve -= parte
        if perdido > 0:
            _merma(db, ctx, clave, perdido, costo_total - costo_devuelto, motivo, nota)
    db.flush()


def _merma(
    db: Session, ctx: Contexto, clave: Clave, cantidad: Decimal, costo: int, motivo: str, nota: str
) -> None:
    registro = Merma(
        id=uuid.uuid4(),
        sede_id=ctx.sede_id,
        tipo_item=clave[0],
        item_id=clave[1],
        cantidad=cantidad,
        motivo=motivo,
        nota=nota[:200],
        costo_total=costo,
        usuario_id=ctx.usuario_id,
        fecha=ahora(),
    )
    db.add(registro)
    db.flush()
    auditar(
        db,
        ctx,
        "crear",
        "mermas",
        registro.id,
        despues={"cantidad": str(cantidad), "motivo": motivo, "nota": registro.nota},
    )


def todo(db: Session, referencias: list[Referencia]) -> dict[Clave, Decimal]:
    """Atajo «todo es merma»: lo que salió de cada insumo o producto."""
    return {c: g.salido for c, g in _grupos(db, referencias, bloquear=False).items()}


def desde_entrada(filas) -> dict[Clave, Decimal]:
    """Convierte la lista recibida (``MermaEntrada``) en el diccionario que usa este módulo;
    un insumo repetido suma."""
    merma: dict[Clave, Decimal] = defaultdict(Decimal)
    for f in filas:
        merma[(f.tipo_item, f.item_id)] += f.cantidad
    return dict(merma)

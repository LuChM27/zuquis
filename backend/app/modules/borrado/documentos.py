"""Borrar con todo su historial (Entrega 3b): qué documentos se van y el resumen.

Cada tipo tiene su regla escrita (no se siguen las llaves foráneas a ciegas): REGLAS_TODO dice
qué documentos se van completos por él y `reunir` cierra las cadenas (un documento compartido
se va entero). `resumen` cuenta lo que se iría. El borrado y el recálculo de los libros viven
en `libros.py`.
"""

import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, fields
from datetime import datetime

from sqlalchemy import (
    ARRAY,
    Table,
    and_,
    any_,
    bindparam,
    false,
    func,
    literal,
    or_,
    select,
)
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ClauseElement, ColumnElement

from app.core.modelo import Base
from app.shared.fechas import a_local


def _t(nombre: str) -> Table:
    return Base.metadata.tables[nombre]


def en(columna: ColumnElement, ids) -> ColumnElement:
    """`columna IN ids` sin el tope de 65.535 parámetros de PostgreSQL: una colección de Python
    viaja como UN solo arreglo (`= ANY(:arreglo)`), de cualquier tamaño; una subconsulta
    se deja tal cual. Cualquier iterable (p. ej. `dict.keys()`, un generador) cuenta como
    colección; lo que no lo es (una consulta o subconsulta de SQLAlchemy) va con IN."""
    if isinstance(ids, ClauseElement) or not isinstance(ids, Iterable):
        return columna.in_(ids)
    return columna == any_(bindparam(None, list(ids), type_=ARRAY(columna.type)))


def _ids(db: Session, consulta) -> set[uuid.UUID]:
    return {i for i in db.scalars(consulta) if i is not None}


@dataclass
class Conjunto:
    """Ids por documento, ya cerrado por cadenas."""

    ventas: set[uuid.UUID] = field(default_factory=set)
    pedidos: set[uuid.UUID] = field(default_factory=set)
    encargos: set[uuid.UUID] = field(default_factory=set)
    compras: set[uuid.UUID] = field(default_factory=set)
    producciones: set[uuid.UUID] = field(default_factory=set)
    gastos: set[uuid.UUID] = field(default_factory=set)
    compuestos: set[uuid.UUID] = field(default_factory=set)

    def tamano(self) -> int:
        return sum(len(getattr(self, f.name)) for f in fields(self))


# --- Reglas por tipo: documentos que se van completos ----------------------------------------


def _por_insumo(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Conjunto:
    ci, mi = _t("compra_items"), _t("movimientos_inventario")
    return Conjunto(
        compras=_ids(db, select(ci.c.compra_id).where(ci.c.insumo_id == id_)),
        producciones=_ids(
            db,
            select(mi.c.referencia_id).where(
                mi.c.sede_id == sede_id,
                mi.c.referencia_tipo == "produccion",
                mi.c.tipo_item == "insumo",
                mi.c.item_id == id_,
            ),
        ),
    )


def _por_producto(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Conjunto:
    vi, pi, ei, pr = _t("venta_items"), _t("pedido_items"), _t("encargo_items"), _t("producciones")
    return Conjunto(
        ventas=_ids(db, select(vi.c.venta_id).where(vi.c.producto_id == id_)),
        pedidos=_ids(db, select(pi.c.pedido_id).where(pi.c.producto_id == id_)),
        encargos=_ids(db, select(ei.c.encargo_id).where(ei.c.producto_id == id_)),
        producciones=_ids(db, select(pr.c.id).where(pr.c.producto_id == id_)),
    )


def _por_adicion(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Conjunto:
    vi, vim = _t("venta_items"), _t("venta_item_modificadores")
    pi, pim = _t("pedido_items"), _t("pedido_item_modificadores")
    return Conjunto(
        ventas=_ids(
            db,
            select(vi.c.venta_id)
            .join(vim, vim.c.venta_item_id == vi.c.id)
            .where(vim.c.modificador_id == id_),
        ),
        pedidos=_ids(
            db,
            select(pi.c.pedido_id)
            .join(pim, pim.c.pedido_item_id == pi.c.id)
            .where(pim.c.modificador_id == id_),
        ),
    )


def _por_proveedor(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Conjunto:
    co = _t("compras")
    return Conjunto(compras=_ids(db, select(co.c.id).where(co.c.proveedor_id == id_)))


def _por_cliente(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Conjunto:
    enc = _t("encargos")
    return Conjunto(encargos=_ids(db, select(enc.c.id).where(enc.c.cliente_id == id_)))


def _por_domiciliario(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Conjunto:
    return Conjunto()  # sus domicilios son lo propio; las ventas quedan


def _por_metodo(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Conjunto:
    vp, ab, pc, ga, cm = (
        _t("venta_pagos"),
        _t("encargo_abonos"),
        _t("pagos_compra"),
        _t("gastos"),
        _t("caja_movimientos"),
    )

    def en_caja(referencia: str):
        return select(cm.c.referencia_id).where(
            cm.c.metodo_pago_id == id_, cm.c.referencia_tipo == referencia
        )

    return Conjunto(
        ventas=_ids(db, select(vp.c.venta_id).where(vp.c.metodo_pago_id == id_))
        | _ids(db, en_caja("venta")),
        encargos=_ids(db, select(ab.c.encargo_id).where(ab.c.metodo_pago_id == id_))
        | _ids(db, en_caja("encargo")),
        compras=_ids(db, select(pc.c.compra_id).where(pc.c.metodo_pago_id == id_))
        | _ids(db, en_caja("compra")),
        gastos=_ids(db, select(ga.c.id).where(ga.c.metodo_pago_id == id_)),
    )


def _por_categoria_gasto(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Conjunto:
    ga, gc = _t("gastos"), _t("gastos_compuestos")
    return Conjunto(
        gastos=_ids(db, select(ga.c.id).where(ga.c.categoria_id == id_)),
        compuestos=_ids(db, select(gc.c.id).where(gc.c.categoria_id == id_)),
    )


REGLAS_TODO: dict[str, Callable[[Session, uuid.UUID, uuid.UUID], Conjunto]] = {
    "insumos": _por_insumo,
    "productos": _por_producto,
    "adiciones": _por_adicion,
    "proveedores": _por_proveedor,
    "clientes": _por_cliente,
    "domiciliarios": _por_domiciliario,
    "metodos-pago": _por_metodo,
    "categorias-gasto": _por_categoria_gasto,
}


def reunir(db: Session, sede_id: uuid.UUID, tipo: str, id_: uuid.UUID) -> Conjunto:
    """La regla del tipo más las cadenas, hasta que no aparece nada nuevo."""
    c = REGLAS_TODO[tipo](db, sede_id, id_)
    pe, en_, ga, cu = _t("pedidos"), _t("encargos"), _t("gastos"), _t("cuotas_gasto")
    while True:
        antes = c.tamano()
        # venta ⇒ su pedido y su encargo; pedido y encargo ⇒ su venta.
        c.pedidos |= _ids(db, select(pe.c.id).where(en(pe.c.venta_id, c.ventas)))
        c.encargos |= _ids(db, select(en_.c.id).where(en(en_.c.venta_id, c.ventas)))
        c.ventas |= _ids(db, select(pe.c.venta_id).where(en(pe.c.id, c.pedidos)))
        c.ventas |= _ids(db, select(en_.c.venta_id).where(en(en_.c.id, c.encargos)))
        # encargo ⇒ sus gastos (decoración); compuesto ⇒ sus gastos (también los de sus cuotas).
        cuotas = select(cu.c.id).where(en(cu.c.compuesto_id, c.compuestos))
        c.gastos |= _ids(
            db,
            select(ga.c.id).where(
                or_(
                    en(ga.c.encargo_id, c.encargos),
                    en(ga.c.compuesto_id, c.compuestos),
                    ga.c.cuota_id.in_(cuotas),
                )
            ),
        )
        if c.tamano() == antes:
            return c


# --- Qué toca cada conjunto en los libros -----------------------------------------------------


def _ref(tabla: Table, tipo: str, ids) -> ColumnElement:
    return and_(tabla.c.referencia_tipo == tipo, en(tabla.c.referencia_id, ids))


def _items_pedido(c: Conjunto):
    pi = _t("pedido_items")
    return select(pi.c.id).where(en(pi.c.pedido_id, c.pedidos))


def _items_encargo(c: Conjunto):
    ei = _t("encargo_items")
    return select(ei.c.id).where(en(ei.c.encargo_id, c.encargos))


def _abonos(c: Conjunto):
    ab = _t("encargo_abonos")
    return select(ab.c.id).where(en(ab.c.encargo_id, c.encargos))


def _lotes(db: Session, c: Conjunto) -> set[uuid.UUID]:
    """Lotes que nacieron de los documentos: los de sus compras y los de sus producciones."""
    ci, pr = _t("compra_items"), _t("producciones")
    return _ids(db, select(ci.c.lote_id).where(en(ci.c.compra_id, c.compras))) | _ids(
        db, select(pr.c.lote_resultante_id).where(en(pr.c.id, c.producciones))
    )


def _inventario(c: Conjunto, lotes: set[uuid.UUID]) -> ColumnElement:
    mi = _t("movimientos_inventario")
    return or_(
        _ref(mi, "venta", c.ventas),
        _ref(mi, "pedido_item", _items_pedido(c)),
        _ref(mi, "encargo_item", _items_encargo(c)),
        _ref(mi, "compra", c.compras),
        _ref(mi, "produccion", c.producciones),
        en(mi.c.lote_id, lotes),
    )


def _caja(c: Conjunto) -> ColumnElement:
    cm = _t("caja_movimientos")
    return or_(
        _ref(cm, "venta", c.ventas),
        _ref(cm, "encargo_abono", _abonos(c)),
        _ref(cm, "encargo", c.encargos),
        _ref(cm, "compra", c.compras),
        _ref(cm, "gasto", c.gastos),
    )


def caja_propia(tipo: str, id_: uuid.UUID) -> ColumnElement:
    """Movimientos de caja que se van por ser del registro (no de un documento). Un
    domiciliario no se lleva dinero: el cobro del domicilio, sus reversos y lo que se le pagó
    se quedan en la caja."""
    cm = _t("caja_movimientos")
    if tipo == "metodos-pago":
        return cm.c.metodo_pago_id == id_
    return false()


def _tipo_item(tipo: str | None) -> str | None:
    return {"insumos": "insumo", "productos": "producto"}.get(tipo or "")


# --- Resumen ----------------------------------------------------------------------------------

ETIQUETAS_DOC = {
    "ventas": "ventas",
    "pedidos": "pedidos",
    "encargos": "encargos",
    "compras": "compras",
    "producciones": "producciones",
    "gastos": "gastos",
    "compuestos": "gastos compuestos",
}


_CON_NUMERO = {"ventas", "pedidos", "encargos", "compras"}

# La tabla de cada tipo de documento cuando no se llama igual.
TABLAS_DOC = {"compuestos": "gastos_compuestos"}


def _consulta_ejemplos(tipo: str, ids):
    """(numero, descripcion, fecha, total) de cada documento."""
    nada = literal(None)
    if tipo == "ventas":
        t = _t("ventas")
        return select(t.c.numero, nada, t.c.fecha, t.c.total).where(en(t.c.id, ids))
    if tipo == "pedidos":
        t, pi = _t("pedidos"), _t("pedido_items")
        total = (
            select(func.coalesce(func.sum(pi.c.bruto - pi.c.descuento), 0))
            .where(pi.c.pedido_id == t.c.id, pi.c.estado == "activo")
            .scalar_subquery()
        )
        return select(t.c.numero, t.c.identificacion, t.c.fecha, total).where(en(t.c.id, ids))
    if tipo == "encargos":
        t = _t("encargos")
        return select(t.c.numero, t.c.descripcion, t.c.creado_en, t.c.total).where(en(t.c.id, ids))
    if tipo == "compras":
        t = _t("compras")
        return select(t.c.numero_factura_proveedor, nada, t.c.fecha, t.c.total).where(
            en(t.c.id, ids)
        )
    if tipo == "producciones":
        t, p = _t("producciones"), _t("productos")
        return (
            select(nada, p.c.nombre, t.c.fecha, t.c.costo_total)
            .join(p, p.c.id == t.c.producto_id)
            .where(en(t.c.id, ids))
        )
    if tipo == "gastos":
        t = _t("gastos")
        return select(nada, t.c.descripcion, t.c.fecha, t.c.monto).where(en(t.c.id, ids))
    t = _t("gastos_compuestos")
    return select(nada, t.c.descripcion, t.c.desde, t.c.total).where(en(t.c.id, ids))


def _fecha(valor) -> str | None:
    if isinstance(valor, datetime):
        return a_local(valor).date().isoformat()
    return valor.isoformat() if valor is not None else None


def _documentos(db: Session, conjunto: Conjunto) -> list[dict]:
    documentos = []
    for nombre, etiqueta in ETIQUETAS_DOC.items():
        ids = getattr(conjunto, nombre)
        if not ids:
            continue
        consulta = _consulta_ejemplos(nombre, ids)
        columnas = consulta.selected_columns
        fecha = columnas[2]
        # Desempate estable: a igual fecha, el número (o el id si el documento no tiene) mayor.
        tabla = _t(TABLAS_DOC.get(nombre, nombre))
        desempate = columnas[0] if nombre in _CON_NUMERO else tabla.c.id
        orden = (fecha.desc(), desempate.desc().nulls_last(), tabla.c.id.desc())
        filas = db.execute(consulta.order_by(*orden).limit(5)).all()
        documentos.append(
            {
                "tipo": nombre,
                "etiqueta": etiqueta,
                "cantidad": len(ids),
                "ejemplos": [
                    {
                        "numero": None if numero is None else str(numero),
                        "descripcion": descripcion,
                        "fecha": _fecha(fecha_),
                        "total": None if total is None else int(total),
                    }
                    for numero, descripcion, fecha_, total in filas
                ],
            }
        )
    return documentos


def _cierres(db: Session, condicion: ColumnElement) -> list[dict]:
    """Cada caja (cerrada o la de hoy) que cambia, en cuánto: −Σ lo que se borra de ella."""
    cm, cs = _t("caja_movimientos"), _t("caja_sesiones")
    filas = db.execute(
        select(cs.c.id, cs.c.abierta_en, cs.c.estado, cm.c.metodo_pago_id, func.sum(cm.c.monto))
        .join(cs, cs.c.id == cm.c.caja_sesion_id)
        .where(condicion)
        .group_by(cs.c.id, cs.c.abierta_en, cs.c.estado, cm.c.metodo_pago_id)
        .order_by(cs.c.abierta_en, cs.c.id)
    ).all()
    nombres = dict(db.execute(select(_t("metodos_pago").c.id, _t("metodos_pago").c.nombre)).all())
    cierres: dict[uuid.UUID, dict] = {}
    for sesion, abierta_en, estado, metodo, suma in filas:
        cierre = cierres.setdefault(
            sesion,
            {
                "caja_sesion_id": str(sesion),
                "fecha": _fecha(abierta_en),
                "abierta": estado == "abierta",
                "cambio": 0,
                "metodos": [],
            },
        )
        cierre["cambio"] -= int(suma)
        if suma:  # solo los métodos que cambian; la caja aparece aunque su neto sea 0
            cierre["metodos"].append({"metodo": nombres.get(metodo, ""), "cambio": -int(suma)})
    return list(cierres.values())


def resumen(
    db: Session, conjunto: Conjunto, tipo: str | None = None, id_: uuid.UUID | None = None
) -> dict:
    """Documentos que se van (hasta 5 ejemplos, los más recientes primero), cajas que cambian y
    si las existencias se recalculan. Con tipo e id cuenta también lo propio del registro."""
    condicion = _caja(conjunto)
    if tipo is not None and id_ is not None:
        condicion = or_(condicion, caja_propia(tipo, id_))
    mi, lo = _t("movimientos_inventario"), _t("lotes")
    existencias = bool(_lotes(db, conjunto)) or bool(
        db.scalar(select(func.count()).select_from(mi).where(_inventario(conjunto, set())))
    )
    tipo_item = _tipo_item(tipo)
    if tipo_item and not existencias:
        propios = (
            select(func.count())
            .select_from(lo)
            .where(lo.c.tipo_item == tipo_item, lo.c.item_id == id_)
        )
        existencias = bool(db.scalar(propios))
    return {
        "documentos": _documentos(db, conjunto),
        "cierres": _cierres(db, condicion),
        "existencias": existencias,
    }

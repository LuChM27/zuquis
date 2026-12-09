"""Borrar con todo su historial (Entrega 3b): qué documentos se van, el resumen y el borrado.

Cada tipo tiene su regla escrita (no se siguen las llaves foráneas a ciegas): REGLAS_TODO dice
qué documentos se van completos por él, `reunir` cierra las cadenas (un documento compartido se
va entero) y `borrar_documentos` los borra con todas sus partes. Los libros (movimientos de
inventario y de caja) que se van dejan rastro en `Libros`, y al final se recalculan los lotes
tocados (disponible = Σ movimientos que le quedan) y los arqueos de las cajas cerradas. Nada
aquí confirma la transacción ni enciende la marca que deja borrar libros: eso es del servicio.
"""

import uuid
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    ARRAY,
    Table,
    and_,
    any_,
    bindparam,
    delete,
    false,
    func,
    literal,
    or_,
    select,
    tuple_,
    update,
)
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.core.modelo import Base
from app.shared.fechas import a_local


def _t(nombre: str) -> Table:
    return Base.metadata.tables[nombre]


TAMANO_LOTE = 10_000  # tuplas por consulta donde no cabe un arreglo (ver _reabrir_faltantes)


def en(columna: ColumnElement, ids) -> ColumnElement:
    """`columna IN ids` sin el tope de 65.535 parámetros de PostgreSQL: una colección de Python
    viaja como UN solo arreglo (`= ANY(:arreglo)`), de cualquier tamaño; una subconsulta
    se deja tal cual."""
    if isinstance(ids, set | frozenset | list | tuple):
        return columna == any_(bindparam(None, list(ids), type_=ARRAY(columna.type)))
    return columna.in_(ids)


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


@dataclass
class Libros:
    """Lo que el borrado le quitó a los libros, para recalcular al final."""

    lotes: set[uuid.UUID] = field(default_factory=set)  # lotes que perdieron movimientos
    caja: Counter = field(default_factory=Counter)  # (caja_sesion_id, metodo_pago_id) → monto
    conteos: Counter = field(default_factory=Counter)  # tabla → filas borradas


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
        fecha = consulta.selected_columns[2]
        filas = db.execute(consulta.order_by(fecha.desc()).limit(5)).all()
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
        select(cs.c.id, cs.c.abierta_en, cs.c.estado, func.sum(cm.c.monto))
        .join(cs, cs.c.id == cm.c.caja_sesion_id)
        .where(condicion)
        .group_by(cs.c.id, cs.c.abierta_en, cs.c.estado)
        .order_by(cs.c.abierta_en)
    ).all()
    return [
        {
            "caja_sesion_id": str(sesion),
            "fecha": _fecha(abierta_en),
            "abierta": estado == "abierta",
            "cambio": -int(suma),
        }
        for sesion, abierta_en, estado, suma in filas
        if suma
    ]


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


# --- Borrado ----------------------------------------------------------------------------------


def _borrar(db: Session, libros: Libros, tabla: str, condicion: ColumnElement) -> None:
    n = db.execute(delete(_t(tabla)).where(condicion)).rowcount
    if n:
        libros.conteos[tabla] += n


def _reabrir_faltantes(db: Session, filas) -> None:
    """Un faltante regularizado con movimientos que se borran vuelve a quedar abierto por lo
    que esos movimientos regularizaron. Regla: un movimiento borrado cuenta como
    regularización cuando la fecha_ingreso de su lote es posterior al creado_en del faltante
    (el consumo original solo usó lotes que ya existían). Se cuenta neto: si la venta se
    anuló, su reverso en el mismo lote también se va."""
    fa = _t("faltantes_inventario")
    clave = (fa.c.referencia_tipo, fa.c.referencia_id, fa.c.tipo_item, fa.c.item_id)
    claves = {(f.referencia_tipo, f.referencia_id, f.tipo_item, f.item_id) for f in filas}
    lista = list(claves)
    faltantes = []
    for i in range(0, len(lista), TAMANO_LOTE):  # cada tupla son 4 parámetros: por lotes
        faltantes += db.execute(
            select(fa.c.id, *clave, fa.c.creado_en).where(
                tuple_(*clave).in_(lista[i : i + TAMANO_LOTE]), fa.c.estado != "anulado"
            )
        ).all()
    for f in faltantes:
        propia = (f.referencia_tipo, f.referencia_id, f.tipo_item, f.item_id)
        devuelto = -sum(
            (
                m.cantidad
                for m in filas
                if (m.referencia_tipo, m.referencia_id, m.tipo_item, m.item_id) == propia
                and m.fecha_ingreso > f.creado_en
            ),
            Decimal(0),
        )
        if devuelto > 0:
            db.execute(
                update(fa)
                .where(fa.c.id == f.id)
                .values(
                    estado="abierto",
                    cantidad_pendiente=fa.c.cantidad_pendiente + devuelto,
                    regularizado_por_mov_id=None,
                )
            )
    ids = [f.id for f in filas]
    db.execute(
        update(fa).where(en(fa.c.regularizado_por_mov_id, ids)).values(regularizado_por_mov_id=None)
    )


def borrar_movimientos(db: Session, libros: Libros, condicion: ColumnElement) -> None:
    """Borra movimientos de inventario anotando sus lotes y reabriendo faltantes."""
    mi, lo = _t("movimientos_inventario"), _t("lotes")
    filas = db.execute(
        select(
            mi.c.id,
            mi.c.lote_id,
            mi.c.cantidad,
            mi.c.referencia_tipo,
            mi.c.referencia_id,
            mi.c.tipo_item,
            mi.c.item_id,
            lo.c.fecha_ingreso,
        )
        .join(lo, lo.c.id == mi.c.lote_id)
        .where(condicion)
    ).all()
    if not filas:
        return
    libros.lotes |= {f.lote_id for f in filas}
    _reabrir_faltantes(db, filas)
    _borrar(db, libros, "movimientos_inventario", en(mi.c.id, [f.id for f in filas]))


def borrar_caja(db: Session, libros: Libros, condicion: ColumnElement) -> None:
    """Borra movimientos de caja anotando cuánto se le quita a cada método de cada caja."""
    cm = _t("caja_movimientos")
    for sesion, metodo, suma in db.execute(
        select(cm.c.caja_sesion_id, cm.c.metodo_pago_id, func.sum(cm.c.monto))
        .where(condicion)
        .group_by(cm.c.caja_sesion_id, cm.c.metodo_pago_id)
    ):
        libros.caja[(sesion, metodo)] += int(suma)
    _borrar(db, libros, "caja_movimientos", condicion)


def _borrar_partes(db: Session, libros: Libros, c: Conjunto) -> None:
    t = _t
    vi, do = t("venta_items"), t("domicilios")
    items_venta = select(vi.c.id).where(en(vi.c.venta_id, c.ventas))
    partes = [
        ("venta_item_modificadores", t("venta_item_modificadores").c.venta_item_id, items_venta),
        ("venta_items", vi.c.venta_id, c.ventas),
        ("venta_pagos", t("venta_pagos").c.venta_id, c.ventas),
        ("domicilios", do.c.venta_id, c.ventas),
        ("domicilios", do.c.encargo_id, c.encargos),
        (
            "pedido_item_modificadores",
            t("pedido_item_modificadores").c.pedido_item_id,
            _items_pedido(c),
        ),
        ("pedido_items", t("pedido_items").c.pedido_id, c.pedidos),
        ("comandas", t("comandas").c.pedido_id, c.pedidos),
        ("encargo_items", t("encargo_items").c.encargo_id, c.encargos),
        ("encargo_abonos", t("encargo_abonos").c.encargo_id, c.encargos),
        ("compra_items", t("compra_items").c.compra_id, c.compras),
        ("pagos_compra", t("pagos_compra").c.compra_id, c.compras),
        ("gastos", t("gastos").c.id, c.gastos),
        ("cuotas_gasto", t("cuotas_gasto").c.compuesto_id, c.compuestos),
    ]
    for tabla, columna, ids in partes:
        _borrar(db, libros, tabla, en(columna, ids))


def borrar_documentos(db: Session, conjunto: Conjunto, libros: Libros | None = None) -> dict:
    """Borra los documentos con todas sus partes y devuelve cuántas filas se fueron por tabla.
    Sin `libros` recalcula lotes y arqueos al terminar; con `libros` el recálculo queda para
    quien llama (que todavía borra lo propio del registro)."""
    propio = libros is None
    libros = libros if libros is not None else Libros()
    c, t = conjunto, _t
    lotes = _lotes(db, c)

    # Libros de inventario: faltantes de los documentos, sus movimientos y los de sus lotes,
    # y las mermas de esos lotes. Libro de caja: lo que movieron (con sus reversos).
    fa = t("faltantes_inventario")
    condicion = or_(_ref(fa, "venta", c.ventas), _ref(fa, "pedido_item", _items_pedido(c)))
    _borrar(db, libros, "faltantes_inventario", condicion)
    borrar_movimientos(db, libros, _inventario(c, lotes))
    _borrar(db, libros, "mermas", en(t("mermas").c.lote_id, lotes))
    borrar_caja(db, libros, _caja(c))

    _borrar_partes(db, libros, c)

    # Los documentos, en el orden de sus llaves.
    gc = t("gastos_compuestos")
    db.execute(update(gc).where(en(gc.c.anterior_id, c.compuestos)).values(anterior_id=None))
    for tabla, ids in (
        ("gastos_compuestos", c.compuestos),
        ("pedidos", c.pedidos),
        ("encargos", c.encargos),
        ("ventas", c.ventas),
        ("compras", c.compras),
        ("producciones", c.producciones),
        ("lotes", lotes),
    ):
        _borrar(db, libros, tabla, en(t(tabla).c.id, ids))

    if propio:
        recalcular(db, libros)
    return dict(libros.conteos)


def borrar_lo_propio(db: Session, tipo: str, id_: uuid.UUID, libros: Libros) -> None:
    """Lo que se va por ser del registro y lo que solo se suelta (tabla de Global Constraints).
    Las tablas propias de la 3a (presentaciones, recetas, precios…) las borra el servicio."""
    t = _t
    tipo_item = _tipo_item(tipo)
    if tipo_item:
        lo = t("lotes")

        def del_item(tabla: str) -> ColumnElement:
            return and_(t(tabla).c.tipo_item == tipo_item, t(tabla).c.item_id == id_)

        _borrar(db, libros, "faltantes_inventario", del_item("faltantes_inventario"))
        lotes = select(lo.c.id).where(del_item("lotes"))
        borrar_movimientos(db, libros, en(t("movimientos_inventario").c.lote_id, lotes))
        for tabla in ("mermas", "ajustes_inventario", "lotes"):
            _borrar(db, libros, tabla, del_item(tabla))
    if tipo == "insumos":
        _borrar(db, libros, "receta_items", t("receta_items").c.insumo_id == id_)
        _borrar(db, libros, "proveedor_insumos", t("proveedor_insumos").c.insumo_id == id_)
    elif tipo == "domiciliarios":
        # Solo sus domicilios (nada apunta a ellos). Las ventas quedan como estaban, con su
        # valor de domicilio, y el dinero no se toca: ni cierres ni arqueos cambian.
        _borrar(db, libros, "domicilios", t("domicilios").c.domiciliario_id == id_)
    elif tipo == "metodos-pago":
        borrar_caja(db, libros, caja_propia(tipo, id_))
        _borrar(db, libros, "caja_arqueos", t("caja_arqueos").c.metodo_pago_id == id_)
    elif tipo == "proveedores":
        for tabla in (t("gastos"), t("gastos_compuestos")):
            db.execute(update(tabla).where(tabla.c.proveedor_id == id_).values(proveedor_id=None))
    elif tipo == "clientes":
        for tabla in (t("ventas"), t("domicilios")):
            db.execute(update(tabla).where(tabla.c.cliente_id == id_).values(cliente_id=None))


# --- Recálculo --------------------------------------------------------------------------------


def recalcular_lotes(db: Session, libros: Libros) -> None:
    """Cada lote que perdió movimientos queda con lo que suman los que le quedan (RN-09)."""
    if not libros.lotes:
        return
    lo, mi = _t("lotes"), _t("movimientos_inventario")
    suma = (
        select(func.coalesce(func.sum(mi.c.cantidad), 0))
        .where(mi.c.lote_id == lo.c.id)
        .scalar_subquery()
    )
    db.execute(update(lo).where(en(lo.c.id, libros.lotes)).values(cantidad_disponible=suma))


def recalcular_arqueos(db: Session, libros: Libros) -> None:
    """En cada caja cerrada, lo esperado de cada método baja en lo borrado; lo contado no
    cambia y la diferencia se recalcula. La caja abierta todavía no tiene arqueo."""
    ar = _t("caja_arqueos")
    for (sesion, metodo), monto in libros.caja.items():
        if monto:
            db.execute(
                update(ar)
                .where(ar.c.caja_sesion_id == sesion, ar.c.metodo_pago_id == metodo)
                .values(
                    esperado=ar.c.esperado - monto,
                    diferencia=ar.c.contado - (ar.c.esperado - monto),
                )
            )


def recalcular(db: Session, libros: Libros) -> None:
    recalcular_lotes(db, libros)
    recalcular_arqueos(db, libros)

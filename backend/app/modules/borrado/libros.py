"""Borrar con todo su historial (Entrega 3b): el borrado y el recálculo de los libros.

`borrar_documentos` borra los documentos de un `Conjunto` (ver `documentos.py`) con todas sus
partes. Los libros (movimientos de inventario y de caja) que se van dejan rastro en `Libros`, y
al final se recalculan los lotes tocados (disponible = Σ movimientos que le quedan) y los
arqueos de las cajas cerradas. Nada aquí confirma la transacción ni enciende la marca que deja
borrar libros: eso es del servicio.
"""

import uuid
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import and_, delete, func, or_, select, tuple_, update
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.modules.borrado.documentos import (
    Conjunto,
    _caja,
    _inventario,
    _items_encargo,
    _items_pedido,
    _lotes,
    _ref,
    _t,
    _tipo_item,
    caja_propia,
    en,
)

TAMANO_LOTE = 10_000  # tuplas por consulta donde no cabe un arreglo (ver _reabrir_faltantes)


@dataclass
class Libros:
    """Lo que el borrado le quitó a los libros, para recalcular al final."""

    lotes: set[uuid.UUID] = field(default_factory=set)  # lotes que perdieron movimientos
    caja: Counter = field(default_factory=Counter)  # (caja_sesion_id, metodo_pago_id) → monto
    conteos: Counter = field(default_factory=Counter)  # tabla → filas borradas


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
    condicion = or_(
        _ref(fa, "venta", c.ventas),
        _ref(fa, "pedido_item", _items_pedido(c)),
        _ref(fa, "encargo_item", _items_encargo(c)),
    )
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

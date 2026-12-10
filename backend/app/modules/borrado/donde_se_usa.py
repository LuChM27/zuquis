"""«Ver dónde se usa» (Entrega 3c): los documentos donde se usa un registro, por grupo y paginados.

Cada tipo tiene su regla escrita de uso directo (lo que lo usa a él, no las cadenas). Con
`modo="todo"` los grupos son exactamente el conjunto de `documentos.reunir`, así la lista coincide
con el aviso de borrar con todo. Lo que no es un documento (movimientos de inventario, lotes,
auditoría) queda como conteo, sin lista.
"""

import uuid
from collections.abc import Callable

from sqlalchemy import case, func, literal, not_, or_, select
from sqlalchemy.orm import Session

from app.modules.borrado import documentos as docs
from app.modules.borrado.documentos import _ids, _t, en

TAMANO = 20

GRUPOS = (
    "ventas",
    "pedidos",
    "encargos",
    "compras",
    "producciones",
    "gastos",
    "compuestos",
    "recetas",
    "productos",
    "cierres",
)

ETIQUETAS = docs.ETIQUETAS_DOC | {
    "recetas": "recetas",
    "productos": "productos",
    "cierres": "cierres de caja",
}

# Usos que no son documentos: salen como número.
SIN_LISTA = {"movimientos de inventario", "lotes", "acciones registradas"}

# Referencias de caja que ya son documentos listados (el resto son movimientos sueltos).
_DOCUMENTOS_DE_CAJA = ("venta", "encargo", "encargo_abono", "compra", "gasto")

Grupos = dict[str, set[uuid.UUID]]


def _conjunto(c: docs.Conjunto) -> Grupos:
    return {nombre: getattr(c, nombre) for nombre in docs.ETIQUETAS_DOC}


def _abiertos(db: Session, pedidos: set[uuid.UUID]) -> set[uuid.UUID]:
    """Solo los pedidos abiertos: uno cobrado se ve como su venta y uno cancelado no tiene
    pantalla donde abrirlo."""
    pe = _t("pedidos")
    return _ids(db, select(pe.c.id).where(en(pe.c.id, pedidos), pe.c.estado == "abierto"))


# --- Reglas de uso directo --------------------------------------------------------------------


def _insumo(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Grupos:
    re, ri = _t("recetas"), _t("receta_items")
    g = _conjunto(docs._por_insumo(db, sede_id, id_))
    g["recetas"] = _ids(
        db,
        select(re.c.id)
        .join(ri, ri.c.receta_id == re.c.id)
        .where(re.c.vigente, ri.c.insumo_id == id_),
    )
    return g


def _producto(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Grupos:
    g = _conjunto(docs._por_producto(db, sede_id, id_))
    g["pedidos"] = _abiertos(db, g["pedidos"])
    return g


def _adicion(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Grupos:
    g = _conjunto(docs._por_adicion(db, sede_id, id_))
    g["pedidos"] = _abiertos(db, g["pedidos"])
    return g


def _proveedor(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Grupos:
    ga, gc = _t("gastos"), _t("gastos_compuestos")
    g = _conjunto(docs._por_proveedor(db, sede_id, id_))
    g["gastos"] = _ids(db, select(ga.c.id).where(ga.c.proveedor_id == id_))
    g["compuestos"] = _ids(db, select(gc.c.id).where(gc.c.proveedor_id == id_))
    return g


def _cliente(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Grupos:
    ve = _t("ventas")
    g = _conjunto(docs._por_cliente(db, sede_id, id_))
    g["ventas"] = _ids(db, select(ve.c.id).where(ve.c.cliente_id == id_))
    return g


def _domiciliario(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Grupos:
    do = _t("domicilios")
    return {"ventas": _ids(db, select(do.c.venta_id).where(do.c.domiciliario_id == id_))}


def _metodo(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Grupos:
    cm = _t("caja_movimientos")
    g = _conjunto(docs._por_metodo(db, sede_id, id_))
    sueltos = or_(
        cm.c.referencia_tipo.is_(None), not_(cm.c.referencia_tipo.in_(_DOCUMENTOS_DE_CAJA))
    )
    g["cierres"] = _ids(db, select(cm.c.caja_sesion_id).where(cm.c.metodo_pago_id == id_, sueltos))
    return g


def _categoria_gasto(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Grupos:
    return _conjunto(docs._por_categoria_gasto(db, sede_id, id_))


def _categoria(db: Session, sede_id: uuid.UUID, id_: uuid.UUID) -> Grupos:
    pr = _t("productos")
    return {
        "productos": _ids(
            db, select(pr.c.id).where(pr.c.categoria_id == id_, pr.c.borrado_en.is_(None))
        )
    }


REGLAS_USO: dict[str, Callable[[Session, uuid.UUID, uuid.UUID], Grupos]] = {
    "insumos": _insumo,
    "productos": _producto,
    "adiciones": _adicion,
    "proveedores": _proveedor,
    "clientes": _cliente,
    "domiciliarios": _domiciliario,
    "metodos-pago": _metodo,
    "categorias-gasto": _categoria_gasto,
    "categorias": _categoria,
}


def grupos(db: Session, sede_id: uuid.UUID, tipo: str, id_: uuid.UUID, modo: str) -> Grupos:
    """Los ids de cada grupo no vacío, en el orden de GRUPOS."""
    if modo == "todo":
        encontrados = _conjunto(docs.reunir(db, sede_id, tipo, id_))
    elif (regla := REGLAS_USO.get(tipo)) is None:
        return {}
    else:
        encontrados = regla(db, sede_id, id_)
    return {g: encontrados[g] for g in GRUPOS if encontrados.get(g)}


# --- Filas ------------------------------------------------------------------------------------


def _fila(**valores) -> dict:
    base = dict.fromkeys(
        ("numero", "descripcion", "fecha", "total", "dia", "venta_numero", "abierto", "de")
    )
    return base | valores


def _pagina_documentos(db: Session, nombre: str, ids, desde: int) -> list[dict]:
    consulta = docs._consulta_ejemplos(nombre, ids)
    tabla = _t(docs.TABLAS_DOC.get(nombre, nombre))
    numero, _, fecha, _ = consulta.selected_columns
    extra = []
    if nombre == "encargos":
        extra = [tabla.c.fecha_entrega]
    elif nombre == "pedidos":
        ve = _t("ventas")
        venta = select(ve.c.numero).where(ve.c.id == tabla.c.venta_id).scalar_subquery()
        extra = [tabla.c.estado, venta]
    consulta = consulta.add_columns(tabla.c.id, *extra)
    desempate = numero if nombre in docs._CON_NUMERO else tabla.c.id
    filas = db.execute(
        consulta.order_by(fecha.desc(), desempate.desc().nulls_last(), tabla.c.id.desc())
        .offset(desde)
        .limit(TAMANO)
    ).all()
    salida = []
    for numero_, descripcion, fecha_, total, id_, *resto in filas:
        fila = _fila(
            id=str(id_),
            numero=None if numero_ is None else str(numero_),
            descripcion=descripcion,
            fecha=docs._fecha(fecha_),
            total=None if total is None else int(total),
        )
        if nombre == "encargos":
            fila["dia"] = docs._fecha(resto[0])
        elif nombre == "pedidos":
            estado, venta_numero = resto
            fila["abierto"] = estado == "abierto"
            fila["venta_numero"] = None if venta_numero is None else str(venta_numero)
        salida.append(fila)
    return salida


def _pagina_recetas(db: Session, ids, desde: int) -> list[dict]:
    re, pr, mo = _t("recetas"), _t("productos"), _t("modificadores")
    nombre = func.coalesce(pr.c.nombre, mo.c.nombre)
    filas = db.execute(
        select(
            func.coalesce(re.c.producto_id, re.c.modificador_id),
            nombre,
            case((re.c.producto_id.is_not(None), literal("producto")), else_=literal("adicion")),
        )
        .outerjoin(pr, pr.c.id == re.c.producto_id)
        .outerjoin(mo, mo.c.id == re.c.modificador_id)
        .where(en(re.c.id, ids))
        .order_by(nombre, re.c.id)
        .offset(desde)
        .limit(TAMANO)
    ).all()
    return [_fila(id=str(i), descripcion=n, de=de) for i, n, de in filas]


def _pagina_productos(db: Session, ids, desde: int) -> list[dict]:
    pr = _t("productos")
    filas = db.execute(
        select(pr.c.id, pr.c.nombre)
        .where(en(pr.c.id, ids))
        .order_by(pr.c.nombre, pr.c.id)
        .offset(desde)
        .limit(TAMANO)
    ).all()
    return [_fila(id=str(i), descripcion=n) for i, n in filas]


def _pagina_cierres(db: Session, ids, desde: int) -> list[dict]:
    cs = _t("caja_sesiones")
    filas = db.execute(
        select(cs.c.id, cs.c.abierta_en)
        .where(en(cs.c.id, ids))
        .order_by(cs.c.abierta_en.desc(), cs.c.id.desc())
        .offset(desde)
        .limit(TAMANO)
    ).all()
    return [_fila(id=str(i), fecha=docs._fecha(a)) for i, a in filas]


def pagina(db: Session, grupo: str, ids, page: int) -> list[dict]:
    """Las filas de la página `page` (desde 1) de un grupo, las más recientes primero."""
    desde = (page - 1) * TAMANO
    if grupo == "recetas":
        return _pagina_recetas(db, ids, desde)
    if grupo == "productos":
        return _pagina_productos(db, ids, desde)
    if grupo == "cierres":
        return _pagina_cierres(db, ids, desde)
    return _pagina_documentos(db, grupo, ids, desde)

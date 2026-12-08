"""Borrar registros (Entrega 3a): definitivo si nunca se usaron, o manteniendo el historial.

Los usos se cuentan solos: toda tabla con una llave foránea hacia el registro cuenta como uso, más
los lotes y movimientos de inventario, que se enlazan por (tipo_item, item_id). Así un uso nuevo
en el futuro no se escapa. Las tablas "propias" (presentaciones de un insumo, recetas y precios de
un producto…) no son usos: se borran junto con el registro.
"""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import Table, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import Contexto
from app.core.modelo import Base
from app.modules.auditoria.service import auditar
from app.modules.auth.models import SesionRefresh, Usuario
from app.modules.auth.service import revocar_familia
from app.modules.carta.models import Categoria, Modificador, Producto
from app.modules.clientes.models import Cliente
from app.modules.compras.models import Proveedor
from app.modules.configuracion.models import MetodoPago, Sede
from app.modules.domicilios.models import Domiciliario
from app.modules.gastos.models import CategoriaGasto
from app.modules.inventario.models import Insumo, Lote, MovimientoInventario
from app.modules.usuarios.service import verificar_queda_administrador
from app.shared.errores import Conflicto, ErrorNegocio
from app.shared.fechas import ahora


@dataclass(frozen=True)
class Tipo:
    modelo: type
    campo_activo: str
    tipo_item: str | None = None  # para lotes y movimientos de inventario
    propias: tuple[str, ...] = field(default_factory=tuple)  # tablas que se borran con él


TIPOS: dict[str, Tipo] = {
    "insumos": Tipo(Insumo, "activo", "insumo", ("presentaciones",)),
    "productos": Tipo(
        Producto,
        "activo",
        "producto",
        ("precios_historial", "receta_items", "recetas", "producto_modificadores"),
    ),
    "categorias": Tipo(Categoria, "activa"),
    "adiciones": Tipo(
        Modificador, "activo", None, ("receta_items", "recetas", "producto_modificadores")
    ),
    "proveedores": Tipo(Proveedor, "activo", None, ("proveedor_insumos",)),
    "clientes": Tipo(Cliente, "activo"),
    "domiciliarios": Tipo(Domiciliario, "activo"),
    "metodos-pago": Tipo(MetodoPago, "activo"),
    "categorias-gasto": Tipo(CategoriaGasto, "activa"),
    "sedes": Tipo(Sede, "activa"),
    "usuarios": Tipo(Usuario, "activo", None, ("usuario_roles", "sesiones_refresh")),
}

# Cómo se le dice a cada tabla en el aviso.
ETIQUETAS = {
    "receta_items": "recetas",
    "compra_items": "compras",
    "compras": "compras",
    "venta_items": "ventas",
    "ventas": "ventas",
    "pedido_items": "pedidos",
    "encargo_items": "encargos",
    "encargos": "encargos",
    "producciones": "producciones",
    "productos": "productos",
    "proveedor_insumos": "proveedores que lo suministran",
    "domicilios": "domicilios",
    "gastos": "gastos",
    "gastos_compuestos": "gastos compuestos",
    "pagos_venta": "pagos de ventas",
    "pagos_compra": "pagos de compras",
    "abonos": "abonos",
    "caja_movimientos": "movimientos de caja",
    "movimientos_inventario": "movimientos de inventario",
    "lotes": "lotes",
    "auditoria": "acciones registradas",
}


def _tipo(nombre: str) -> Tipo:
    if nombre not in TIPOS:
        raise ErrorNegocio("TIPO_DESCONOCIDO", "Ese tipo de registro no se borra.", status=404)
    return TIPOS[nombre]


def _registro(db: Session, ctx: Contexto, tipo: Tipo, id_: uuid.UUID):
    obj = db.get(tipo.modelo, id_)
    sede = getattr(obj, "sede_id", None)
    if (
        obj is None
        or getattr(obj, "borrado_en", None) is not None
        or (sede is not None and sede != ctx.sede_id)
    ):
        raise ErrorNegocio("NO_EXISTE", "Ese registro ya no existe.", status=404)
    return obj


def usos(db: Session, tipo: Tipo, id_: uuid.UUID) -> list[dict]:
    tabla_propia = tipo.modelo.__tablename__
    cuentas: dict[str, int] = {}
    for tabla in Base.metadata.tables.values():
        if tabla.name in tipo.propias:
            continue
        for fk in tabla.foreign_keys:
            if fk.column.table.name == tabla_propia and tabla.name != tabla_propia:
                n = db.scalar(select(func.count()).select_from(tabla).where(fk.parent == id_)) or 0
                if n:
                    etiqueta = ETIQUETAS.get(tabla.name, tabla.name.replace("_", " "))
                    cuentas[etiqueta] = cuentas.get(etiqueta, 0) + n
    if tipo.tipo_item:
        for modelo in (MovimientoInventario, Lote):
            n = (
                db.scalar(
                    select(func.count())
                    .select_from(modelo)
                    .where(modelo.tipo_item == tipo.tipo_item, modelo.item_id == id_)
                )
                or 0
            )
            if n:
                etiqueta = ETIQUETAS[modelo.__tablename__]
                cuentas[etiqueta] = cuentas.get(etiqueta, 0) + n
    return [{"etiqueta": e, "cantidad": n} for e, n in sorted(cuentas.items(), key=lambda x: -x[1])]


def _no_se_puede(mensaje: str) -> Conflicto:
    return Conflicto("NO_SE_PUEDE_BORRAR", mensaje)


PERMISO_EXTRA = {
    "usuarios": "usuarios.gestionar",
    "sedes": "config.editar",
    "metodos-pago": "config.editar",
}


def _reglas(db: Session, ctx: Contexto, nombre: str, obj) -> None:
    extra = PERMISO_EXTRA.get(nombre)
    if extra and extra not in ctx.permisos:
        raise ErrorNegocio(
            "SIN_PERMISO", "Para borrar esto también necesitas poder administrarlo.", status=403
        )
    if nombre == "usuarios" and obj.id == ctx.usuario_id:
        raise _no_se_puede("No puedes borrar tu propio usuario.")
    if nombre == "sedes" and obj.id == ctx.sede_id:
        raise _no_se_puede("No puedes borrar la sede en la que estás trabajando.")
    if nombre == "categorias-gasto" and obj.sistema:
        raise _no_se_puede("Esta categoría la usa el sistema (gastos de decoración).")
    if nombre == "metodos-pago" and obj.es_efectivo:
        otros = db.scalar(
            select(func.count())
            .select_from(MetodoPago)
            .where(
                MetodoPago.sede_id == obj.sede_id,
                MetodoPago.es_efectivo,
                MetodoPago.activo,
                MetodoPago.id != obj.id,
            )
        )
        if not otros:
            raise _no_se_puede("Es el único método de efectivo: el arqueo de la caja lo necesita.")


def impacto(db: Session, ctx: Contexto, nombre: str, id_: uuid.UUID) -> dict:
    tipo = _tipo(nombre)
    obj = _registro(db, ctx, tipo, id_)
    lista = usos(db, tipo, id_)
    return {"nombre": obj.nombre, "usos": lista, "en_uso": bool(lista)}


def borrar(db: Session, ctx: Contexto, nombre: str, id_: uuid.UUID, modo: str) -> None:
    tipo = _tipo(nombre)
    obj = _registro(db, ctx, tipo, id_)
    _reglas(db, ctx, nombre, obj)
    etiqueta = obj.nombre
    if modo == "mantener":
        obj.borrado_en = ahora()
        setattr(obj, tipo.campo_activo, False)
        # Libera el nombre (y el correo): se puede crear otro igual; la historia lo muestra marcado.
        marca = f" (borrado {str(obj.id)[:4]})"
        largo = type(obj).nombre.property.columns[0].type.length or 120
        obj.nombre = obj.nombre[: largo - len(marca)] + marca
        if nombre == "usuarios":
            obj.email = f"borrado-{obj.id}@zuquis.invalid"
            db.flush()
            verificar_queda_administrador(db)
            # Quien queda oculto no sigue con sesiones abiertas en otros equipos.
            familias = db.scalars(
                select(SesionRefresh.familia_id)
                .where(SesionRefresh.usuario_id == obj.id)
                .distinct()
            )
            for familia in familias:
                revocar_familia(db, familia)
        auditar(
            db,
            ctx,
            "borrar",
            tipo.modelo.__tablename__,
            obj.id,
            antes={"nombre": etiqueta, "modo": modo},
        )
        db.commit()
        return
    lista = usos(db, tipo, id_)
    if lista:
        raise Conflicto("EN_USO", f"{etiqueta} se usa: no se borra para siempre.", {"usos": lista})
    try:
        _borrar_propias(db, tipo, id_)
        db.delete(obj)
        auditar(
            db,
            ctx,
            "borrar",
            tipo.modelo.__tablename__,
            id_,
            antes={"nombre": etiqueta, "modo": modo},
        )
        db.commit()
    except IntegrityError as e:
        # Red de seguridad: un uso que el conteo no vio. No se borra nada.
        db.rollback()
        raise Conflicto(
            "EN_USO", f"{etiqueta} se usa: no se borra para siempre.", {"usos": []}
        ) from e


def _borrar_propias(db: Session, tipo: Tipo, id_: uuid.UUID) -> None:
    tabla_propia = tipo.modelo.__tablename__
    tablas: dict[str, Table] = dict(Base.metadata.tables)
    for nombre in tipo.propias:
        tabla = tablas[nombre]
        if nombre == "receta_items":
            recetas = tablas["recetas"]
            col = "producto_id" if tabla_propia == "productos" else "modificador_id"
            ids = select(recetas.c.id).where(recetas.c[col] == id_)
            db.execute(delete(tabla).where(tabla.c.receta_id.in_(ids)))
            continue
        for fk in tabla.foreign_keys:
            if fk.column.table.name == tabla_propia:
                db.execute(delete(tabla).where(fk.parent == id_))

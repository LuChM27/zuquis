"""Borrar registros (Entrega 3a): definitivo si nunca se usaron, o manteniendo el historial.

Los usos se cuentan solos: toda tabla con una llave foránea hacia el registro cuenta como uso, más
los lotes y movimientos de inventario, que se enlazan por (tipo_item, item_id). Así un uso nuevo
en el futuro no se escapa. Las tablas "propias" (presentaciones de un insumo, recetas y precios de
un producto…) no son usos: se borran junto con el registro.
"""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import Table, delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import Contexto
from app.core.modelo import Base
from app.modules.auditoria.service import auditar
from app.modules.auth.models import SesionRefresh, Usuario
from app.modules.auth.service import revocar_familia
from app.modules.borrado import documentos
from app.modules.borrado import donde_se_usa as donde_mod
from app.modules.borrado import libros as libros_mod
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
    return {
        "nombre": obj.nombre,
        "usos": _usos_por_documento(db, ctx, nombre, obj.id, lista),
        "en_uso": bool(lista),
    }


def _usos_por_documento(
    db: Session, ctx: Contexto, nombre: str, id_: uuid.UUID, lista: list[dict]
) -> list[dict]:
    """Para el aviso: documentos (como «Ver dónde se usa») en vez de líneas, más lo que no es
    documento. Así el número del aviso y el de la lista coinciden."""
    if nombre not in donde_mod.REGLAS_USO:
        return lista
    grupos = donde_mod.grupos(db, ctx.sede_id, nombre, id_, "directo")
    por_documento = [
        {"etiqueta": donde_mod.ETIQUETAS[g], "cantidad": len(ids)} for g, ids in grupos.items()
    ] + [u for u in lista if u["etiqueta"] in donde_mod.SIN_LISTA]
    return sorted(por_documento, key=lambda u: -u["cantidad"]) or lista


def _con_todo(nombre: str) -> None:
    if nombre not in documentos.REGLAS_TODO:
        raise _no_se_puede(
            "Esto no se borra con todo su historial: desactívalo o bórralo manteniendo el "
            "historial."
        )


def impacto_todo(db: Session, ctx: Contexto, nombre: str, id_: uuid.UUID) -> dict:
    """Qué se borra con todo su historial: documentos completos, cierres que cambian y si las
    existencias se recalculan. No borra nada."""
    tipo = _tipo(nombre)
    obj = _registro(db, ctx, tipo, id_)
    _con_todo(nombre)
    conjunto = documentos.reunir(db, ctx.sede_id, nombre, obj.id)
    return {"nombre": obj.nombre} | documentos.resumen(db, conjunto, nombre, obj.id)


def _grupos_de(db: Session, ctx: Contexto, nombre: str, id_: uuid.UUID, modo: str):
    tipo = _tipo(nombre)
    obj = _registro(db, ctx, tipo, id_)
    if modo == "todo":
        _con_todo(nombre)
    return tipo, obj, donde_mod.grupos(db, ctx.sede_id, nombre, obj.id, modo)


def donde_se_usa(db: Session, ctx: Contexto, nombre: str, id_: uuid.UUID, modo: str) -> dict:
    """Los documentos donde se usa, por grupo (la primera página de cada uno) y los conteos de lo
    que no es documento."""
    tipo, obj, grupos = _grupos_de(db, ctx, nombre, id_, modo)
    if modo == "todo":
        conteos = []
    elif nombre in donde_mod.REGLAS_USO:
        conteos = [u for u in usos(db, tipo, obj.id) if u["etiqueta"] in donde_mod.SIN_LISTA]
    else:
        conteos = usos(db, tipo, obj.id)
    return {
        "nombre": obj.nombre,
        "grupos": [
            {
                "grupo": g,
                "etiqueta": donde_mod.ETIQUETAS[g],
                "cantidad": len(ids),
                "filas": donde_mod.pagina(db, g, ids, 1),
            }
            for g, ids in grupos.items()
        ],
        "conteos": conteos,
    }


def donde_se_usa_grupo(
    db: Session, ctx: Contexto, nombre: str, id_: uuid.UUID, modo: str, grupo: str, page: int
) -> dict:
    _, _, grupos = _grupos_de(db, ctx, nombre, id_, modo)
    if grupo not in donde_mod.GRUPOS:
        raise ErrorNegocio("GRUPO_DESCONOCIDO", "Ese grupo no existe.", status=404)
    ids = grupos.get(grupo, set())
    return {
        "filas": donde_mod.pagina(db, grupo, ids, page) if ids else [],
        "cantidad": len(ids),
        "page": page,
    }


def _marca(db: Session, valor: str) -> None:
    """La marca de la transacción que deja borrar los libros (migración 0015)."""
    db.execute(text("SELECT set_config('zuquis.borrado_total', :v, true)"), {"v": valor})


def _borrar_todo(db: Session, ctx: Contexto, nombre: str, tipo: Tipo, obj) -> None:
    etiqueta, id_ = obj.nombre, obj.id
    tabla = tipo.modelo.__tablename__
    libros = libros_mod.Libros()
    try:
        conjunto = documentos.reunir(db, ctx.sede_id, nombre, id_)
        _marca(db, "on")
        libros_mod.borrar_documentos(db, conjunto, libros)
        libros_mod.borrar_lo_propio(db, nombre, id_, libros)
        _borrar_propias(db, tipo, id_)
        db.execute(delete(tipo.modelo.__table__).where(tipo.modelo.__table__.c.id == id_))
        libros.conteos[tabla] += 1
        libros_mod.recalcular(db, libros)
        _marca(db, "off")
    except IntegrityError as e:
        # Algo que las reglas no conocen todavía lo usa. No se borra nada.
        db.rollback()
        raise _no_se_puede(
            f"{etiqueta} no se pudo borrar con todo su historial: algo más lo usa. "
            "No se borró nada."
        ) from e
    except Exception:
        db.rollback()  # la marca se apaga sola con la transacción
        raise
    db.expunge(obj)
    db.expire_all()  # lo que la sesión tenía en memoria pudo cambiar o irse
    # La auditoría se inserta DESPUÉS de apagar la marca: la marca solo habilita borrar libros y
    # la auditoría nunca se borra, así que no debe escribirse con ella encendida. Va en la misma
    # transacción: o se borra todo y queda el rastro, o no pasa nada.
    auditar(
        db,
        ctx,
        "borrar",
        tabla,
        id_,
        antes={"nombre": etiqueta, "modo": "todo", "registros": dict(libros.conteos)},
    )
    db.commit()


def borrar(
    db: Session,
    ctx: Contexto,
    nombre: str,
    id_: uuid.UUID,
    modo: str,
    confirmacion: str | None = None,
) -> None:
    tipo = _tipo(nombre)
    obj = _registro(db, ctx, tipo, id_)
    if modo == "todo":
        _con_todo(nombre)
    # Las reglas van ANTES de la confirmación: un error de permiso o de «no se puede borrar» se
    # dice antes que un nombre mal escrito (no tiene sentido pedir confirmar algo que no se puede).
    _reglas(db, ctx, nombre, obj)
    etiqueta = obj.nombre
    if modo == "todo":
        if confirmacion != etiqueta:
            raise Conflicto("CONFIRMACION", "Escribe el nombre exacto para confirmar.")
        _borrar_todo(db, ctx, nombre, tipo, obj)
        return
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

"""Aplica un plan revisado sin errores, en el orden de `HOJAS` y dentro de la transacción de la
petición: los servicios de siempre hacen flush, nunca commit, así que o entra todo o nada.

Se usan los mismos servicios que las pantallas para que valgan sus reglas, el historial de
precios, la auditoría y las versiones de receta.
"""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.deps import Contexto
from app.modules.auditoria.service import auditar
from app.modules.carta import service as carta
from app.modules.carta.schemas import (
    CategoriaCrear,
    ModificadorCrear,
    ModificadorEditar,
    ProductoCrear,
    ProductoEditar,
    RecetaEntrada,
    RecetaItemEntrada,
)
from app.modules.clientes import service as clientes
from app.modules.clientes.schemas import ClienteCrear, ClienteEditar
from app.modules.compras import service as compras
from app.modules.compras.schemas import ProveedorCrear, ProveedorEditar
from app.modules.importar.revision import Operacion, Plan, Ref, normalizar
from app.modules.importar.schemas import ResumenHoja
from app.modules.inventario import service as inventario
from app.modules.inventario.schemas import (
    InsumoCrear,
    InsumoEditar,
    PresentacionCrear,
    PresentacionEditar,
)


class Aplicacion:
    def __init__(self, db: Session, ctx: Contexto) -> None:
        self.db = db
        self.ctx = ctx
        self.creados: dict[tuple[str, str], uuid.UUID] = {}

    def id(self, ref: Ref) -> uuid.UUID:
        return ref.id if ref.id is not None else self.creados[(ref.tipo, ref.clave)]

    def ids(self, refs: list[Ref]) -> list[uuid.UUID]:
        return [self.id(r) for r in refs]

    def nuevo(self, tipo: str, nombre: str, id_: uuid.UUID) -> None:
        self.creados[(tipo, normalizar(nombre))] = id_

    # --- por hoja ---------------------------------------------------------------------------

    def categorias(self, op: Operacion) -> None:
        c = carta.crear_categoria(self.db, self.ctx, CategoriaCrear(nombre=op.datos["nombre"]))
        self.nuevo("categoria", c.nombre, c.id)

    def insumos(self, op: Operacion) -> None:
        d = dict(op.datos)
        if op.objeto is not None:
            inventario.editar_insumo(self.db, self.ctx, op.objeto.id, InsumoEditar(**d))
            return
        activo = d.pop("activo", True)
        insumo = inventario.crear_insumo(self.db, self.ctx, InsumoCrear(**d))
        if not activo:
            inventario.editar_insumo(self.db, self.ctx, insumo.id, InsumoEditar(activo=False))
        self.nuevo("insumo", insumo.nombre, insumo.id)

    def presentaciones(self, op: Operacion) -> None:
        d = op.datos
        if op.objeto is not None:
            p = op.objeto
            inventario.editar_presentacion(
                self.db, self.ctx, p.insumo_id, p.id, PresentacionEditar(factor=d["factor"])
            )
            return
        inventario.crear_presentacion(
            self.db,
            self.ctx,
            self.id(d["insumo"]),
            PresentacionCrear(nombre=d["nombre"], factor=d["factor"]),
        )

    def proveedores(self, op: Operacion) -> None:
        d = dict(op.datos)
        if "insumos" in d:
            d["insumo_ids"] = self.ids(d.pop("insumos"))
        if op.objeto is not None:
            compras.editar_proveedor(self.db, self.ctx, op.objeto.id, ProveedorEditar(**d))
        else:
            compras.crear_proveedor(self.db, self.ctx, ProveedorCrear(**d))

    def adiciones(self, op: Operacion) -> None:
        if op.objeto is not None:
            carta.editar_modificador(self.db, self.ctx, op.objeto.id, ModificadorEditar(**op.datos))
            return
        m = carta.crear_modificador(self.db, self.ctx, ModificadorCrear(**op.datos))
        self.nuevo("modificador", m.nombre, m.id)

    def productos(self, op: Operacion) -> None:
        d = dict(op.datos)
        if "categoria" in d:
            d["categoria_id"] = self.id(d.pop("categoria"))
        if "adiciones" in d:
            d["modificador_ids"] = self.ids(d.pop("adiciones"))
        if op.objeto is not None:
            carta.editar_producto(self.db, self.ctx, op.objeto.id, ProductoEditar(**d))
            return
        disponible = d.pop("disponible", True)
        p = carta.crear_producto(self.db, self.ctx, ProductoCrear(**d))
        if not disponible:
            carta.editar_producto(self.db, self.ctx, p.id, ProductoEditar(disponible=False))
        self.nuevo("producto", p.nombre, p.id)

    def recetas(self, op: Operacion) -> None:
        d = op.datos
        dueno: Ref = d["dueno"]
        clave = "producto_id" if dueno.tipo == "producto" else "modificador_id"
        entrada = RecetaEntrada(
            rendimiento=d["rendimiento"],
            items=[
                RecetaItemEntrada(insumo_id=self.id(ref), cantidad=cantidad)
                for ref, cantidad in d["items"]
            ],
        )
        carta.guardar_receta(self.db, self.ctx, entrada, **{clave: self.id(dueno)})

    def clientes(self, op: Operacion) -> None:
        d: dict[str, Any] = dict(op.datos) | {"permitir_telefono_repetido": True}
        if op.objeto is not None:
            clientes.editar(self.db, self.ctx, op.objeto.id, ClienteEditar(**d))
        else:
            clientes.crear(self.db, self.ctx, ClienteCrear(**d))


PASOS = {
    "Categorías": Aplicacion.categorias,
    "Insumos": Aplicacion.insumos,
    "Presentaciones": Aplicacion.presentaciones,
    "Proveedores": Aplicacion.proveedores,
    "Adiciones": Aplicacion.adiciones,
    "Productos": Aplicacion.productos,
    "Recetas": Aplicacion.recetas,
    "Clientes": Aplicacion.clientes,
}


def aplicar(db: Session, ctx: Contexto, plan: Plan) -> list[ResumenHoja]:
    """Aplica un plan sin errores. No confirma: lo hace quien llama."""
    assert not plan.errores, "solo se aplica un plan sin errores"
    aplicacion = Aplicacion(db, ctx)
    for hoja, paso in PASOS.items():
        for op in plan.operaciones[hoja]:
            if op.accion != "igual":
                paso(aplicacion, op)
    db.flush()
    auditar(
        db,
        ctx,
        "importar",
        "importar",
        None,
        despues={"resumen": [r.model_dump() for r in plan.resumen]},
    )
    return plan.resumen

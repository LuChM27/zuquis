"""Revisa lo leído contra la base, sin escribir nada: qué se crea, qué se actualiza, qué queda
igual y qué está mal (spec 2026-12-12, §4 «Orden y validación»).

Los nombres se resuelven contra lo que ya existe en la sede **más** lo que el mismo archivo crea,
en el orden de `HOJAS`, para que una receta pueda usar un insumo nuevo de la hoja Insumos.
"""

import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.deps import Contexto
from app.modules.carta.models import Categoria, Modificador, Producto
from app.modules.carta.service import receta_vigente
from app.modules.clientes.models import Cliente
from app.modules.clientes.service import normalizar_telefono
from app.modules.compras.models import Proveedor
from app.modules.configuracion.models import Unidad
from app.modules.importar.hojas import HOJAS, TIPOS_PRODUCTO, USOS_COSTO
from app.modules.importar.lector import Fila, _clave
from app.modules.importar.schemas import ErrorFila, ResumenHoja
from app.modules.inventario.models import Insumo
from app.modules.inventario.service import tiene_movimientos
from app.shared.errores import ErrorNegocio

Accion = Literal["crear", "actualizar", "igual"]
_AMBIGUO = object()


def _num(valor: Decimal) -> str:
    return f"{valor.normalize():f}".replace(".", ",")


def normalizar(nombre: str) -> str:
    """Minúsculas, sin tildes y con los espacios colapsados: «Café  en Grano» = «cafe en grano»."""
    return _clave(nombre)


@dataclass(frozen=True)
class Ref:
    """Algo nombrado en el archivo: ya existe (`id`) o lo crea una hoja anterior (`id` None)."""

    tipo: str
    clave: str
    id: uuid.UUID | None


@dataclass
class Operacion:
    fila: int
    accion: Accion
    objeto: Any | None
    datos: dict[str, Any]


@dataclass
class Plan:
    resumen: list[ResumenHoja]
    errores: list[ErrorFila]
    operaciones: dict[str, list[Operacion]] = field(default_factory=dict)


class Indice:
    """Nombres conocidos de un tipo: los de la base y los que crea el archivo."""

    def __init__(self, tipo: str, objetos: Iterable[Any]) -> None:
        self.tipo = tipo
        self.existentes: dict[str, Any] = {}
        for o in objetos:
            clave = normalizar(o.nombre)
            self.existentes[clave] = _AMBIGUO if clave in self.existentes else o
        self.nuevos: set[str] = set()

    def existente(self, nombre: str) -> Any | None:
        return self.existentes.get(normalizar(nombre))

    def agregar(self, nombre: str) -> None:
        self.nuevos.add(normalizar(nombre))

    def ref(self, nombre: str) -> Ref | None:
        clave = normalizar(nombre)
        o = self.existentes.get(clave)
        if o is not None and o is not _AMBIGUO:
            return Ref(self.tipo, clave, o.id)
        if clave in self.nuevos:
            return Ref(self.tipo, clave, None)
        return None


class Revision:
    def __init__(self, db: Session, ctx: Contexto, hojas: dict[str, list[Fila]]) -> None:
        self.db = db
        self.ctx = ctx
        self.hojas = hojas
        self.errores: list[ErrorFila] = []
        self.operaciones: dict[str, list[Operacion]] = {h.nombre: [] for h in HOJAS}
        sede = ctx.sede_id

        def vivos(modelo, *opciones):
            consulta = select(modelo).where(modelo.sede_id == sede, modelo.borrado_en.is_(None))
            return list(db.scalars(consulta.options(*opciones)))

        self.categorias = Indice("categoria", vivos(Categoria))
        self.insumos = Indice("insumo", vivos(Insumo, selectinload(Insumo.presentaciones)))
        self.proveedores = Indice("proveedor", vivos(Proveedor, selectinload(Proveedor.insumos)))
        self.adiciones = Indice("modificador", vivos(Modificador))
        self.productos = Indice("producto", vivos(Producto, selectinload(Producto.modificadores)))
        self.unidades = {u.lower(): u for u in db.scalars(select(Unidad.codigo))}

    # --- utilidades -------------------------------------------------------------------------

    def error(self, hoja: str, fila: int, mensaje: str) -> None:
        self.errores.append(ErrorFila(hoja=hoja, fila=fila, mensaje=mensaje))

    def filas(self, hoja: str) -> Iterable[Fila]:
        """Filas sin errores de lectura y con las obligatorias; las demás quedan como error."""
        definicion = next(h for h in HOJAS if h.nombre == hoja)
        for fila in self.hojas.get(hoja, []):
            for mensaje in fila.errores:
                self.error(hoja, fila.numero, mensaje)
            faltan = [
                c.titulo
                for c in definicion.columnas
                if c.obligatoria and fila.valores.get(c.titulo) in (None, "", [])
            ]
            for titulo in faltan:
                if not any(titulo in m for m in fila.errores):
                    self.error(hoja, fila.numero, f"Falta «{titulo}».")
            nombre = fila.valores.get("Nombre")
            minimo = 1 if hoja == "Presentaciones" else 2
            if nombre and len(nombre) < minimo:
                self.error(hoja, fila.numero, f"«Nombre» debe tener al menos {minimo} letras.")
                continue
            if fila.errores or faltan:
                continue
            yield fila

    def operacion(self, hoja: str, fila: Fila, objeto: Any | None, datos: dict) -> None:
        accion: Accion = "crear" if objeto is None else ("actualizar" if datos else "igual")
        self.operaciones[hoja].append(Operacion(fila.numero, accion, objeto, datos))

    def unico(self, hoja: str, fila: Fila, vistos: dict[Any, int], clave: Any, que: str) -> bool:
        if clave in vistos:
            self.error(hoja, fila.numero, f"{que} ya está en la fila {vistos[clave]}.")
            return False
        vistos[clave] = fila.numero
        return True

    def ambiguo(self, hoja: str, fila: Fila, que: str, nombre: str) -> None:
        self.error(
            hoja,
            fila.numero,
            f'Hay varios {que} que se llaman "{nombre}" (sin contar tildes ni mayúsculas): '
            "cambia el nombre de uno de ellos en Zuqui's antes de importar.",
        )

    def lista(
        self, hoja: str, fila: Fila, indice: Indice, nombres: list[str], que: str, donde: str
    ) -> list[Ref] | None:
        refs, faltan = [], []
        for nombre in nombres:
            ref = indice.ref(nombre)
            if ref is None:
                faltan.append(nombre)
            elif ref not in refs:
                refs.append(ref)
        for nombre in faltan:
            self.error(hoja, fila.numero, f'{que} "{nombre}" no existe ni está en la hoja {donde}.')
        return None if faltan else refs

    @staticmethod
    def cambios(objeto: Any | None, nuevos: dict[str, Any]) -> dict[str, Any]:
        """Solo lo escrito (None = celda vacía, se conserva) y, si ya existe, lo que cambia."""
        datos = {k: v for k, v in nuevos.items() if v is not None}
        if objeto is None:
            return datos
        return {k: v for k, v in datos.items() if getattr(objeto, k) != v}

    # --- hojas ------------------------------------------------------------------------------

    def categorias_(self) -> None:
        hoja, vistos = "Categorías", {}
        for fila in self.filas(hoja):
            nombre = fila.valores["Nombre"]
            if not self.unico(hoja, fila, vistos, normalizar(nombre), f'"{nombre}"'):
                continue
            existente = self.categorias.existente(nombre)
            if existente is _AMBIGUO:
                self.ambiguo(hoja, fila, "categorías", nombre)
                continue
            if existente is None:
                self.categorias.agregar(nombre)
            self.operacion(hoja, fila, existente, {"nombre": nombre} if existente is None else {})

    def insumos_(self) -> None:
        hoja, vistos = "Insumos", {}
        for fila in self.filas(hoja):
            v = fila.valores
            nombre = v["Nombre"]
            if not self.unico(hoja, fila, vistos, normalizar(nombre), f'"{nombre}"'):
                continue
            unidad = self.unidades.get(v["Unidad"].lower())
            if unidad is None:
                codigos = ", ".join(sorted(self.unidades.values()))
                self.error(
                    hoja, fila.numero, f'La unidad "{v["Unidad"]}" no existe: usa {codigos}.'
                )
                self.insumos.agregar(nombre)
                continue
            dias = v["Días de alerta de vencimiento"]
            if dias is not None and dias > 365:
                self.error(hoja, fila.numero, "«Días de alerta de vencimiento» va de 0 a 365.")
                continue
            existente = self.insumos.existente(nombre)
            if existente is _AMBIGUO:
                self.ambiguo(hoja, fila, "insumos", nombre)
                continue
            datos = self.cambios(
                existente,
                {
                    "unidad_base": unidad,
                    "stock_minimo": v["Stock mínimo"],
                    "dias_alerta_vencimiento": dias,
                    "activo": v["Activo"],
                },
            )
            if existente is None:
                self.insumos.agregar(nombre)
                datos["nombre"] = nombre
            elif "unidad_base" in datos and tiene_movimientos(self.db, "insumo", existente.id):
                self.error(
                    hoja,
                    fila.numero,
                    f'"{existente.nombre}" ya tiene movimientos: no se puede cambiar su unidad '
                    f"de {existente.unidad_base} a {unidad}.",
                )
                continue
            self.operacion(hoja, fila, existente, datos)

    def presentaciones_(self) -> None:
        hoja, vistos = "Presentaciones", {}
        for fila in self.filas(hoja):
            v = fila.valores
            ref = self.insumos.ref(v["Insumo"])
            if ref is None:
                self.error(
                    hoja,
                    fila.numero,
                    f'El insumo "{v["Insumo"]}" no existe ni está en la hoja Insumos.',
                )
                continue
            if not self.unico(
                hoja, fila, vistos, (ref.clave, normalizar(v["Nombre"])), f'"{v["Nombre"]}"'
            ):
                continue
            if v["Equivale a"] <= 0:
                self.error(hoja, fila.numero, "«Equivale a» debe ser mayor que 0.")
                continue
            existente = None
            if ref.id is not None:
                insumo = self.insumos.existente(v["Insumo"])
                existente = next(
                    (
                        p
                        for p in insumo.presentaciones
                        if normalizar(p.nombre) == normalizar(v["Nombre"])
                    ),
                    None,
                )
            datos = self.cambios(existente, {"factor": v["Equivale a"]})
            if existente is None:
                datos |= {"insumo": ref, "nombre": v["Nombre"]}
            self.operacion(hoja, fila, existente, datos)

    def proveedores_(self) -> None:
        hoja, vistos = "Proveedores", {}
        for fila in self.filas(hoja):
            v = fila.valores
            nombre = v["Nombre"]
            if not self.unico(hoja, fila, vistos, normalizar(nombre), f'"{nombre}"'):
                continue
            existente = self.proveedores.existente(nombre)
            if existente is _AMBIGUO:
                self.ambiguo(hoja, fila, "proveedores", nombre)
                continue
            insumos = None
            if v["Insumos que vende"] is not None:
                insumos = self.lista(
                    hoja, fila, self.insumos, v["Insumos que vende"], "El insumo", "Insumos"
                )
                if insumos is None:
                    continue
            datos = self.cambios(
                existente,
                {"nit_o_cedula": v["NIT o cédula"], "telefono": v["Teléfono"], "email": v["Email"]},
            )
            if insumos is not None and (
                existente is None or {r.id for r in insumos} != {i.id for i in existente.insumos}
            ):
                datos["insumos"] = insumos
            if existente is None:
                datos["nombre"] = nombre
            self.operacion(hoja, fila, existente, datos)

    def _costo(self, hoja: str, fila: Fila, existente: Any | None) -> dict[str, Any] | None:
        v = fila.valores
        usar = USOS_COSTO[v["Costo para las cuentas"]] if v["Costo para las cuentas"] else None
        aproximado = v["Costo aproximado"]
        final_usar = usar or (existente.usar_costo if existente is not None else "receta")
        final_aprox = (
            aproximado
            if aproximado is not None
            else (existente.costo_aproximado if existente is not None else None)
        )
        if final_usar == "aproximado" and final_aprox is None:
            self.error(
                hoja,
                fila.numero,
                "Para usar «Aproximado» en «Costo para las cuentas» escribe el costo aproximado.",
            )
            return None
        return {"costo_aproximado": aproximado, "usar_costo": usar}

    def adiciones_(self) -> None:
        hoja, vistos = "Adiciones", {}
        for fila in self.filas(hoja):
            v = fila.valores
            nombre = v["Nombre"]
            if not self.unico(hoja, fila, vistos, normalizar(nombre), f'"{nombre}"'):
                continue
            existente = self.adiciones.existente(nombre)
            if existente is _AMBIGUO:
                self.ambiguo(hoja, fila, "adiciones", nombre)
                continue
            if existente is None:
                self.adiciones.agregar(nombre)
            costo = self._costo(hoja, fila, existente)
            if costo is None:
                continue
            datos = self.cambios(existente, {"precio": v["Precio"]} | costo)
            if existente is None:
                datos["nombre"] = nombre
            self.operacion(hoja, fila, existente, datos)

    def productos_(self) -> None:
        hoja, vistos = "Productos", {}
        for fila in self.filas(hoja):
            v = fila.valores
            nombre = v["Nombre"]
            if not self.unico(hoja, fila, vistos, normalizar(nombre), f'"{nombre}"'):
                continue
            existente = self.productos.existente(nombre)
            if existente is _AMBIGUO:
                self.ambiguo(hoja, fila, "productos", nombre)
                continue
            if existente is None:
                self.productos.agregar(nombre)
            categoria = self.categorias.ref(v["Categoría"])
            if categoria is None:
                self.error(
                    hoja,
                    fila.numero,
                    f'La categoría "{v["Categoría"]}" no existe ni está en la hoja Categorías.',
                )
                continue
            costo = self._costo(hoja, fila, existente)
            if costo is None:
                continue
            if v["Días de vida útil"] is not None and v["Días de vida útil"] > 365:
                self.error(hoja, fila.numero, "«Días de vida útil» va de 0 a 365.")
                continue
            adiciones = None
            if v["Adiciones"] is not None:
                adiciones = self.lista(
                    hoja, fila, self.adiciones, v["Adiciones"], "La adición", "Adiciones"
                )
                if adiciones is None:
                    continue
            tipo = TIPOS_PRODUCTO[v["Tipo"]]
            datos = self.cambios(
                existente,
                {
                    "tipo": tipo,
                    "precio": v["Precio"],
                    "stock_minimo": v["Stock mínimo"],
                    "dias_vida_util": v["Días de vida útil"],
                    "disponible": v["Disponible"],
                }
                | costo,
            )
            if existente is None or categoria.id != existente.categoria_id:
                datos["categoria"] = categoria
            if adiciones is not None and (
                existente is None
                or {r.id for r in adiciones} != {m.id for m in existente.modificadores}
            ):
                datos["adiciones"] = adiciones
            if existente is None:
                datos["nombre"] = nombre
            elif "tipo" in datos and tiene_movimientos(self.db, "producto", existente.id):
                self.error(
                    hoja,
                    fila.numero,
                    f'"{existente.nombre}" ya tiene stock o ventas: no se puede cambiar su tipo.',
                )
                continue
            self.operacion(hoja, fila, existente, datos)

    def recetas_(self) -> None:
        hoja = "Recetas"
        grupos: dict[str, list[Fila]] = {}
        for fila in self.filas(hoja):
            grupos.setdefault(normalizar(fila.valores["Producto o adición"]), []).append(fila)
        for filas in grupos.values():
            self._receta(hoja, filas)

    def _receta(self, hoja: str, filas: list[Fila]) -> None:
        primera = filas[0]
        nombre = primera.valores["Producto o adición"]
        producto, adicion = self.productos.ref(nombre), self.adiciones.ref(nombre)
        if producto and adicion:
            self.error(
                hoja,
                primera.numero,
                f'Hay un producto y una adición que se llaman "{nombre}": cambia el nombre de '
                "uno de los dos para darle receta.",
            )
            return
        dueno = producto or adicion
        if dueno is None:
            self.error(
                hoja,
                primera.numero,
                f'"{nombre}" no existe ni está en las hojas Productos o Adiciones.',
            )
            return
        rinde: tuple[Decimal, int] | None = None
        items: dict[str, tuple[Ref, Decimal]] = {}
        vistos: dict[str, int] = {}
        ok = True
        for fila in filas:
            v = fila.valores
            if v["Rinde (unidades)"] is not None:
                if v["Rinde (unidades)"] <= 0:
                    self.error(hoja, fila.numero, "«Rinde (unidades)» debe ser mayor que 0.")
                    ok = False
                elif rinde is None:
                    rinde = (v["Rinde (unidades)"], fila.numero)
                elif rinde[0] != v["Rinde (unidades)"]:
                    self.error(
                        hoja,
                        fila.numero,
                        f"«Rinde» dice {_num(v['Rinde (unidades)'])} y en la fila {rinde[1]} dice "
                        f"{_num(rinde[0])}: una receta rinde una sola cantidad.",
                    )
                    ok = False
            insumo = self.insumos.ref(v["Insumo"])
            if insumo is None:
                self.error(
                    hoja,
                    fila.numero,
                    f'El insumo "{v["Insumo"]}" no existe ni está en la hoja Insumos.',
                )
                ok = False
                continue
            if not self.unico(
                hoja, fila, vistos, insumo.clave, f'El insumo "{v["Insumo"]}" de esta receta'
            ):
                ok = False
                continue
            if v["Cantidad"] <= 0:
                self.error(hoja, fila.numero, "«Cantidad» debe ser mayor que 0.")
                ok = False
                continue
            items[insumo.clave] = (insumo, v["Cantidad"])
        if not ok:
            return
        rendimiento = rinde[0] if rinde else Decimal(1)
        vigente = None
        if dueno.id is not None:
            filtro = {"producto_id" if dueno.tipo == "producto" else "modificador_id": dueno.id}
            vigente = receta_vigente(self.db, **filtro)
        datos = {"dueno": dueno, "rendimiento": rendimiento, "items": list(items.values())}
        if vigente is not None:
            actual = {i.insumo_id: i.cantidad for i in vigente.items}
            nueva = {r.id: c for r, c in items.values()}
            if vigente.rendimiento == rendimiento and actual == nueva:
                datos = {}
        self.operaciones[hoja].append(
            Operacion(
                primera.numero,
                "crear" if vigente is None else ("actualizar" if datos else "igual"),
                vigente,
                datos,
            )
        )

    def clientes_(self) -> None:
        hoja = "Clientes"
        filas = list(self.filas(hoja))
        if not filas:
            return
        todos = list(
            self.db.scalars(
                select(Cliente)
                .where(Cliente.sede_id == self.ctx.sede_id, Cliente.borrado_en.is_(None))
                .order_by(Cliente.creado_en)
            )
        )
        por_numero = {c.numero: c for c in todos}
        # Un teléfono puede ser de varias personas (se permite repetirlo): se guardan todas.
        por_telefono: dict[str, list[Cliente]] = {}
        por_nombre: dict[str, list[Cliente]] = {}
        for c in todos:
            if c.telefono and c.activo:
                por_telefono.setdefault(c.telefono, []).append(c)
            por_nombre.setdefault(normalizar(c.nombre), []).append(c)
        vistos: dict[Any, int] = {}
        for fila in filas:
            v = fila.valores
            try:
                telefono = normalizar_telefono(v["Teléfono"])
            except ErrorNegocio as exc:
                self.error(hoja, fila.numero, exc.mensaje)
                continue
            existente: Cliente | None = None
            if v["Número"] is not None:
                existente = por_numero.get(v["Número"])
                if existente is None:
                    self.error(
                        hoja,
                        fila.numero,
                        f"No hay un cliente con el número {v['Número']}. Deja el número vacío "
                        "para crearlo.",
                    )
                    continue
            elif telefono is not None and telefono in por_telefono:
                con_telefono = por_telefono[telefono]
                if len(con_telefono) > 1:
                    con_telefono = [
                        c for c in con_telefono if normalizar(c.nombre) == normalizar(v["Nombre"])
                    ]
                if len(con_telefono) != 1:
                    self.error(
                        hoja,
                        fila.numero,
                        f"Varios clientes tienen el teléfono {telefono}: escribe el número del "
                        "cliente para saber cuál es.",
                    )
                    continue
                existente = con_telefono[0]
            else:
                iguales = por_nombre.get(normalizar(v["Nombre"]), [])
                if telefono is not None:
                    # Con un teléfono que nadie tiene, el nombre solo reconoce a quien no tiene
                    # teléfono: otro teléfono con el mismo nombre suele ser otra persona.
                    iguales = [c for c in iguales if c.telefono is None]
                if len(iguales) > 1:
                    self.error(
                        hoja,
                        fila.numero,
                        f'Hay varios clientes llamados "{v["Nombre"]}": escribe su número o su '
                        "teléfono para saber cuál es.",
                    )
                    continue
                existente = iguales[0] if iguales else None
            if existente is not None:
                clave = ("id", existente.id)
            elif telefono is not None:
                clave = ("telefono", telefono)
            else:
                clave = ("nombre", normalizar(v["Nombre"]))
            if not self.unico(hoja, fila, vistos, clave, "Este cliente"):
                continue
            nombre = " ".join(v["Nombre"].split())
            datos = self.cambios(
                existente,
                {
                    "telefono": telefono,
                    "direccion": v["Dirección"],
                    "notas": v["Notas"],
                    "autoriza_datos": v["Autoriza datos"],
                },
            )
            if existente is None or normalizar(existente.nombre) != normalizar(nombre):
                datos["nombre"] = nombre
            self.operacion(hoja, fila, existente, datos)

    def plan(self) -> Plan:
        pasos: list[Callable[[], None]] = [
            self.categorias_,
            self.insumos_,
            self.presentaciones_,
            self.proveedores_,
            self.adiciones_,
            self.productos_,
            self.recetas_,
            self.clientes_,
        ]
        for paso in pasos:
            paso()
        resumen = []
        for h in HOJAS:
            r = ResumenHoja(hoja=h.nombre)
            for op in self.operaciones[h.nombre]:
                setattr(r, op.accion, getattr(r, op.accion) + 1)
            resumen.append(r)
        self.errores.sort(key=lambda e: ([h.nombre for h in HOJAS].index(e.hoja), e.fila))
        return Plan(resumen=resumen, errores=self.errores, operaciones=self.operaciones)


def revisar(db: Session, ctx: Contexto, hojas: dict[str, list[Fila]]) -> Plan:
    return Revision(db, ctx, hojas).plan()

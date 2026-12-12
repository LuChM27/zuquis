"""Registro de ventas (#29, RF-08 a RF-13, RF-16, RN-02, RN-04, RN-06, RN-08, RN-15).

Una venta se guarda en una sola transacción: cabecera, ítems con el precio del momento,
consumo de inventario por PEPS con su costo real, pagos y movimientos de caja. Si cualquier
parte falla (falta inventario, la caja está cerrada, los pagos no cuadran) no queda nada.
"""

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import String, case, cast, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app.core.deps import Contexto
from app.modules.auditoria.service import auditar
from app.modules.auth.models import Usuario
from app.modules.caja import service as caja
from app.modules.carta.models import Modificador, Producto
from app.modules.carta.service import costo_con_regla, receta_vigente
from app.modules.clientes import service as clientes
from app.modules.clientes.models import Cliente
from app.modules.configuracion import service as configuracion
from app.modules.configuracion.models import MetodoPago
from app.modules.domicilios import service as domicilios
from app.modules.domicilios.schemas import DomicilioEntrada
from app.modules.encargos.models import Encargo, EncargoItem
from app.modules.inventario import merma_consumo, motor
from app.modules.inventario.models import Insumo
from app.modules.pedidos.models import Pedido
from app.modules.produccion.service import cantidades_por_insumo
from app.modules.ventas import descuentos
from app.modules.ventas.models import (
    Consecutivo,
    Venta,
    VentaItem,
    VentaItemModificador,
    VentaPago,
)
from app.modules.ventas.schemas import (
    AutorizacionEntrada,
    DescuentoEntrada,
    ItemEntrada,
    ItemSalida,
    MetodoResumen,
    ModificadorSalida,
    PagoEntrada,
    PagoSalida,
    ProductoResumen,
    ResumenVentas,
    VentaCrear,
    VentaSalida,
)
from app.shared.dinero import aplicar_porcentaje, costo_linea
from app.shared.errores import Conflicto, ErrorNegocio, NoEncontrado
from app.shared.fechas import ahora, zona
from app.shared.listas import buscar, ordenar
from app.shared.paginacion import ParamsPagina, RangoFechas, paginar

if TYPE_CHECKING:
    from app.modules.pedidos.schemas import PedidoCobro

# Las líneas de decoración de un encargo (sin producto) empiezan así; el resumen las agrupa.
PREFIJO_DECORACION = "Decoración: "


def siguiente_numero(db: Session, sede_id: uuid.UUID, tipo: str) -> int:
    """RN-04: consecutivo por sede sin repetir. La fila se bloquea hasta el final de la
    transacción; si la venta falla, el número no se consume."""
    db.execute(
        insert(Consecutivo)
        .values(sede_id=sede_id, tipo=tipo, ultimo=0)
        .on_conflict_do_nothing(index_elements=["sede_id", "tipo"])
    )
    fila = db.scalar(
        select(Consecutivo)
        .where(Consecutivo.sede_id == sede_id, Consecutivo.tipo == tipo)
        .with_for_update()
    )
    fila.ultimo += 1
    return fila.ultimo


def proximo_numero(db: Session, sede_id: uuid.UUID, tipo: str) -> int:
    """El número que tomará la próxima venta, sin reservarlo (lo muestra el POS)."""
    ultimo = db.scalar(
        select(Consecutivo.ultimo).where(Consecutivo.sede_id == sede_id, Consecutivo.tipo == tipo)
    )
    return (ultimo or 0) + 1


def monto_descuento(base: int, descuento: DescuentoEntrada | None) -> int:
    """Pesos que descuenta sobre `base`, redondeado a peso (ROUND_HALF_UP)."""
    if descuento is None:
        return 0
    monto = (
        aplicar_porcentaje(base, descuento.valor)
        if descuento.tipo == "porcentaje"
        else int(descuento.valor)
    )
    if monto > base:
        raise ErrorNegocio(
            "DESCUENTO_INVALIDO",
            "El descuento es mayor que el valor al que se aplica.",
            {"base": base, "descuento": monto},
            status=422,
        )
    return monto


@dataclass
class _Linea:
    """Un ítem ya validado y con precios calculados. Sin producto es un detalle personalizado
    de un encargo: no descuenta inventario."""

    cantidad: Decimal
    precio_unitario: int
    producto: Producto | None
    modificadores: list[Modificador]
    precios_mods: list[int]
    bruto: int
    descuento: int
    nota: str | None = None
    descripcion: str | None = None
    costo: int = 0
    costos_mods: list[int] = field(default_factory=list)


def _productos(db: Session, ctx: Contexto, items: list[ItemEntrada]) -> dict[uuid.UUID, Producto]:
    ids = {i.producto_id for i in items}
    productos = {
        p.id: p
        for p in db.scalars(
            select(Producto)
            .where(Producto.id.in_(ids), Producto.sede_id == ctx.sede_id)
            .options(selectinload(Producto.modificadores))
        )
    }
    for pid in ids:
        p = productos.get(pid)
        if p is None or not p.activo:
            raise NoEncontrado("el producto", pid)
        if not p.disponible:
            raise ErrorNegocio(
                "PRODUCTO_AGOTADO",
                f"{p.nombre} está marcado como agotado.",
                {"producto_id": str(p.id)},
                status=409,
            )
    return productos


def lineas_de_items(db: Session, ctx: Contexto, items: list[ItemEntrada]) -> list[_Linea]:
    """Valida productos y adiciones y calcula precios. La usan las ventas y los pedidos."""
    productos = _productos(db, ctx, items)
    lineas = []
    for entrada in items:
        producto = productos[entrada.producto_id]
        permitidos = {m.id: m for m in producto.modificadores if m.activo}
        mods = []
        for mid in entrada.modificador_ids:
            if mid not in permitidos:
                raise ErrorNegocio(
                    "ADICION_NO_APLICA",
                    f"Esa adición no se ofrece en {producto.nombre}.",
                    {"producto_id": str(producto.id), "modificador_id": str(mid)},
                    status=422,
                )
            mods.append(permitidos[mid])
        # Las adiciones son por unidad: su precio se multiplica por la cantidad del ítem.
        precios_mods = [costo_linea(entrada.cantidad, Decimal(m.precio)) for m in mods]
        bruto = costo_linea(entrada.cantidad, Decimal(producto.precio)) + sum(precios_mods)
        lineas.append(
            _Linea(
                cantidad=entrada.cantidad,
                precio_unitario=producto.precio,
                nota=entrada.nota,
                producto=producto,
                modificadores=mods,
                precios_mods=precios_mods,
                bruto=bruto,
                descuento=monto_descuento(bruto, entrada.descuento),
            )
        )
    return lineas


def _validar_pagos(db: Session, ctx: Contexto, pagos: list[PagoEntrada], cobrado: int) -> dict:
    metodos = {
        m.id: m
        for m in db.scalars(
            select(MetodoPago).where(
                MetodoPago.id.in_([p.metodo_pago_id for p in pagos]),
                MetodoPago.sede_id == ctx.sede_id,
                MetodoPago.activo,
            )
        )
    }
    for p in pagos:
        metodo = metodos.get(p.metodo_pago_id)
        if metodo is None:
            raise NoEncontrado("el método de pago", p.metodo_pago_id)
        if p.recibido is not None and not metodo.es_efectivo:
            raise ErrorNegocio(
                "VALIDACION", "Solo en efectivo se indica con cuánto paga.", status=422
            )
        if p.recibido is not None and p.recibido < p.monto:
            raise ErrorNegocio(
                "VALIDACION",
                "Lo recibido en efectivo no alcanza para ese pago.",
                {"monto": p.monto, "recibido": p.recibido},
                status=422,
            )
    suma = sum(p.monto for p in pagos)
    if suma != cobrado:
        raise ErrorNegocio(
            "PAGOS_NO_CUADRAN",
            "Los pagos no suman lo que se cobra.",
            {"cobrado": cobrado, "pagos": suma, "diferencia": cobrado - suma},
            status=422,
        )
    return metodos


@dataclass(order=True)
class _Necesidad:
    """Lo que hay que sacar de inventario para una línea (o una adición de la línea)."""

    tipo_item: str
    item_id: uuid.UUID
    linea: int
    adicion: int  # -1: el producto; n: la adición n de la línea
    cantidad: Decimal = field(compare=False)


def _necesidades(db: Session, lineas: list[_Linea], exigir_receta: bool) -> list[_Necesidad]:
    necesidades = []
    for n, linea in enumerate(lineas):
        cantidad = linea.cantidad
        p = linea.producto
        if p is None:
            continue
        if p.tipo == "lote":
            # RN-08: unidades del lote terminado más antiguo.
            necesidades.append(_Necesidad("producto", p.id, n, -1, cantidad))
        else:
            # RN-06: los insumos de la receta vigente × cantidad vendida.
            receta = receta_vigente(db, producto_id=p.id)
            # Sin receta y con «Exigir receta para vender» apagado: se vende sin descontar
            # inventario y con costo $0 hasta que se registre la receta.
            if receta is None and exigir_receta:
                raise ErrorNegocio(
                    "SIN_RECETA",
                    f"{p.nombre} no tiene receta, así que no se sabe qué descontar del "
                    "inventario. Créala en la Carta antes de venderlo.",
                    {"producto_id": str(p.id)},
                    status=422,
                )
            if receta is not None:
                for insumo_id, c in cantidades_por_insumo(receta, cantidad):
                    necesidades.append(_Necesidad("insumo", insumo_id, n, -1, c))
        for a, m in enumerate(linea.modificadores):
            receta = receta_vigente(db, modificador_id=m.id)
            if receta is not None:  # una adición sin receta no descuenta inventario
                for insumo_id, c in cantidades_por_insumo(receta, cantidad):
                    necesidades.append(_Necesidad("insumo", insumo_id, n, a, c))
    # Siempre en el mismo orden de ítem: dos ventas simultáneas bloquean lotes sin cruzarse.
    return sorted(necesidades)


def consumir_lineas(
    db: Session,
    ctx: Contexto,
    lineas: list[_Linea],
    referencias: list[tuple[str, uuid.UUID]],
    permitir_faltante: bool,
) -> None:
    """Descuenta el inventario de cada línea con su propia referencia (la venta, o el ítem del
    pedido) y deja el costo en la línea y sus adiciones."""
    for linea in lineas:
        linea.costos_mods = [0] * len(linea.modificadores)
    exigir_receta = configuracion.valor(db, ctx.sede_id, "exigir_receta")
    # (línea, adición) con costo de inventario: tuvieron receta o lotes. Adición -1 = la línea.
    con_inventario: set[tuple[int, int]] = set()
    for nec in _necesidades(db, lineas, exigir_receta):
        linea = lineas[nec.linea]
        try:
            resultado = motor.consumir(
                db,
                ctx,
                tipo_item=nec.tipo_item,
                item_id=nec.item_id,
                cantidad=nec.cantidad,
                tipo_mov="venta",
                referencia_tipo=referencias[nec.linea][0],
                referencia_id=referencias[nec.linea][1],
                permitir_faltante=permitir_faltante,
            )
        except motor.StockInsuficiente as exc:
            nombre = (
                linea.producto.nombre
                if nec.tipo_item == "producto"
                else db.get(Insumo, nec.item_id).nombre
            )
            exc.detalle["nombre"] = nombre
            exc.detalle["producto"] = linea.producto.nombre
            exc.mensaje = (
                f"No hay suficiente {nombre} en vitrina."
                if nec.tipo_item == "producto"
                else f"No alcanza {nombre} para preparar {linea.producto.nombre}."
            )
            raise
        costo = resultado.costo_total
        sin_historial = False
        if resultado.faltante:
            # RF-16: lo vendido sin stock se costea al último costo de compra (estimado).
            estimado = motor.ultimo_costo(db, ctx.sede_id, nec.tipo_item, nec.item_id)
            # Un producto por lote que nunca tuvo lotes no tiene costo de inventario.
            sin_historial = estimado is None and nec.tipo_item == "producto"
            costo += costo_linea(resultado.faltante, Decimal(estimado or 0))
        if not sin_historial:
            con_inventario.add((nec.linea, nec.adicion))
        if nec.adicion < 0:
            linea.costo += costo
        else:
            linea.costos_mods[nec.adicion] += costo
    _aplicar_costo_aproximado(lineas, con_inventario)


def _aplicar_costo_aproximado(lineas: list[_Linea], con_inventario: set[tuple[int, int]]) -> None:
    """Spec 2026-12-12, §2: el inventario ya salió; aquí solo cambia la cifra del costo."""
    for n, linea in enumerate(lineas):
        if linea.producto is None:
            continue
        linea.costo = costo_con_regla(
            linea.producto, linea.cantidad, linea.costo, (n, -1) not in con_inventario
        )
        for a, m in enumerate(linea.modificadores):
            linea.costos_mods[a] = costo_con_regla(
                m, linea.cantidad, linea.costos_mods[a], (n, a) not in con_inventario
            )


def _movimientos_caja(
    db: Session, ctx: Contexto, venta: Venta, pagos: list[PagoEntrada], conceptos: dict[str, int]
) -> None:
    """Reparte los pagos, en el orden en que llegan, entre los conceptos (venta o saldo del
    encargo, propina por RN-15 y domicilio por RN-18): cada uno queda en su propio movimiento
    de caja por método."""
    pendientes = [[tipo, monto] for tipo, monto in conceptos.items()]
    totales: dict[tuple[str, uuid.UUID], int] = {}
    for pago in pagos:
        resto = pago.monto
        for concepto in pendientes:
            tomar = min(resto, concepto[1])
            if tomar:
                clave = (concepto[0], pago.metodo_pago_id)
                totales[clave] = totales.get(clave, 0) + tomar
                concepto[1] -= tomar
                resto -= tomar
    for (tipo, metodo_id), monto in totales.items():
        caja.registrar_movimiento(
            db,
            ctx,
            tipo=tipo,
            metodo_pago_id=metodo_id,
            monto=monto,
            referencia_tipo="venta",
            referencia_id=venta.id,
        )


def autorizar_descuentos(
    db: Session,
    ctx: Contexto,
    autorizacion: AutorizacionEntrada | None,
    lineas: list[_Linea],
    base_venta: int,
    descuento_venta: int,
) -> Usuario | None:
    """RN-16: cada descuento se compara con el tope del rol; si alguno lo supera, hace falta la
    credencial de quien autoriza. Devuelve el autorizador, o None si no hizo falta."""
    tope = descuentos.tope_del_usuario(db, ctx)
    aplicados = [(linea.descuento, linea.bruto) for linea in lineas] + [
        (descuento_venta, base_venta)
    ]
    if not any(descuentos.supera_tope(monto, base, tope) for monto, base in aplicados):
        return None
    if autorizacion is None:
        raise ErrorNegocio(
            "DESCUENTO_REQUIERE_AUTORIZACION",
            "El descuento supera el tope de tu rol: necesita la autorización de un administrador.",
            {"tope": format(tope.normalize(), "f")},
            status=403,
        )
    a = autorizacion
    if a.pin is not None:
        return descuentos.verificar_autorizador_pin(db, ctx, a.usuario_id, a.pin)
    return descuentos.verificar_autorizador(db, ctx, a.email, a.clave)


def _guardar(
    db: Session,
    ctx: Contexto,
    sesion,
    lineas: list[_Linea],
    pagos: list[PagoEntrada],
    consumir: bool = True,
    **cabecera,
) -> Venta:
    """Cabecera, consumo de inventario por PEPS, ítems con su costo real y pagos. Sin
    ``consumir`` (un pedido: su inventario ya salió) usa los costos que traen las líneas."""
    subtotal = sum(linea.bruto for linea in lineas)
    venta = Venta(
        id=uuid.uuid4(),
        sede_id=ctx.sede_id,
        numero=siguiente_numero(db, ctx.sede_id, "venta"),
        caja_sesion_id=sesion.id,
        subtotal=subtotal,
        total=subtotal - cabecera.get("descuento_total", 0),
        estado="pagada",
        usuario_id=ctx.usuario_id,
        fecha=ahora(),
        **cabecera,
    )
    db.add(venta)
    db.flush()

    if consumir:
        consumir_lineas(
            db,
            ctx,
            lineas,
            [("venta", venta.id)] * len(lineas),
            configuracion.valor(db, ctx.sede_id, "permitir_venta_sin_stock"),
        )

    for orden, linea in enumerate(lineas):
        item = VentaItem(
            id=uuid.uuid4(),
            sede_id=ctx.sede_id,
            venta_id=venta.id,
            producto_id=linea.producto.id if linea.producto else None,
            descripcion=linea.descripcion,
            cantidad=linea.cantidad,
            precio_unitario=linea.precio_unitario,
            bruto=linea.bruto,
            descuento=linea.descuento,
            subtotal=linea.bruto - linea.descuento,
            costo_total=linea.costo,
            nota=linea.nota,
            orden=orden,
        )
        item.modificadores = [
            VentaItemModificador(
                sede_id=ctx.sede_id,
                modificador_id=m.id,
                precio=precio,
                costo_total=costo,
                orden=a,
            )
            for a, (m, precio, costo) in enumerate(
                zip(linea.modificadores, linea.precios_mods, linea.costos_mods, strict=True)
            )
        ]
        venta.items.append(item)
    venta.pagos = [
        VentaPago(
            sede_id=ctx.sede_id,
            metodo_pago_id=p.metodo_pago_id,
            monto=p.monto,
            recibido=p.recibido,
            orden=orden,
        )
        for orden, p in enumerate(pagos)
    ]
    venta.costo_total = sum(linea.costo + sum(linea.costos_mods) for linea in lineas)
    db.flush()
    return venta


def crear(db: Session, ctx: Contexto, datos: VentaCrear) -> Venta:
    sesion = caja.requerir_caja(db, ctx, "vender")
    if datos.cliente_id:
        clientes.obtener(db, ctx, datos.cliente_id)
    lineas = lineas_de_items(db, ctx, datos.items)

    subtotal = sum(linea.bruto for linea in lineas)
    descuento_items = sum(linea.descuento for linea in lineas)
    descuento_venta = monto_descuento(subtotal - descuento_items, datos.descuento)
    descuento_total = descuento_items + descuento_venta
    total = subtotal - descuento_total
    cobrado = total + datos.propina + datos.valor_domicilio
    _validar_pagos(db, ctx, datos.pagos, cobrado)

    autorizador = autorizar_descuentos(
        db, ctx, datos.autorizacion, lineas, subtotal - descuento_items, descuento_venta
    )

    motivos = [d.motivo for d in [datos.descuento, *(i.descuento for i in datos.items)] if d]
    venta = _guardar(
        db,
        ctx,
        sesion,
        lineas,
        datos.pagos,
        tipo_servicio=datos.tipo_servicio,
        cliente_id=datos.cliente_id,
        descuento_total=descuento_total,
        valor_domicilio=datos.valor_domicilio,
        propina=datos.propina,
        descuento_motivo="; ".join(dict.fromkeys(motivos)) or None,
        descuento_autorizado_por=autorizador.id if autorizador else None,
    )
    _movimientos_caja(
        db,
        ctx,
        venta,
        datos.pagos,
        {"venta": total, "propina": venta.propina, "domicilio": venta.valor_domicilio},
    )
    if datos.domicilio is not None:
        domicilios.crear_para_venta(db, ctx, venta, datos.domicilio)
    if autorizador:
        descuentos.auditar_autorizacion(db, ctx, autorizador, venta.id, descuento_total)
    auditar(
        db,
        ctx,
        "crear",
        "ventas",
        venta.id,
        despues={
            "numero": venta.numero,
            "total": total,
            "propina": venta.propina,
            "descuento_total": descuento_total,
        },
    )
    return venta


def crear_de_encargo(
    db: Session,
    ctx: Contexto,
    encargo: Encargo,
    *,
    abonado: int,
    pagos: list[PagoEntrada],
    valor_domicilio: int,
    domicilio: DomicilioEntrada | None,
) -> Venta:
    """RN-21: al entregar se crea la venta con los ítems y precios pactados, se descuenta el
    inventario y solo se cobra el saldo: lo abonado antes queda aplicado a la venta. La venta
    cuenta en ventas y utilidad hoy, el día de la entrega (RN-20)."""
    sesion = caja.requerir_caja(db, ctx, "entregar el encargo")
    items: list[EncargoItem] = encargo.items
    productos = {
        p.id: p
        for p in db.scalars(
            select(Producto).where(Producto.id.in_({i.producto_id for i in items if i.producto_id}))
        )
    }
    lineas = []
    for i in items:
        lineas.append(
            _Linea(
                cantidad=i.cantidad,
                precio_unitario=i.precio,
                producto=productos.get(i.producto_id),
                modificadores=[],
                precios_mods=[],
                bruto=costo_linea(i.cantidad, Decimal(i.precio)),
                descuento=0,
                descripcion=i.descripcion,
                costo=i.costo_total or 0,
            )
        )
        # La decoración va en su propia línea, sin producto: se cobra pero no mueve inventario.
        if i.decoracion and i.decoracion_precio:
            lineas.append(
                _Linea(
                    cantidad=Decimal(1),
                    precio_unitario=i.decoracion_precio,
                    producto=None,
                    modificadores=[],
                    precios_mods=[],
                    bruto=i.decoracion_precio,
                    descuento=0,
                    descripcion=f"{PREFIJO_DECORACION}{i.decoracion}"[:200],
                )
            )
    saldo = encargo.total - abonado
    _validar_pagos(db, ctx, pagos, saldo + valor_domicilio)
    venta = _guardar(
        db,
        ctx,
        sesion,
        lineas,
        pagos,
        tipo_servicio="domicilio" if encargo.tipo_entrega == "domicilio" else "llevar",
        cliente_id=encargo.cliente_id,
        valor_domicilio=valor_domicilio,
        abonos_aplicados=abonado,
        # Lo de la carta ya salió al pasar a producción; los encargos anteriores a esa regla
        # (sin costo guardado) descuentan ahora.
        consumir=any(i.producto_id and i.costo_total is None for i in items),
    )
    _movimientos_caja(db, ctx, venta, pagos, {"saldo_encargo": saldo, "domicilio": valor_domicilio})
    if domicilio is not None:
        domicilios.crear_para_venta(db, ctx, venta, domicilio, encargo_id=encargo.id)
    auditar(
        db,
        ctx,
        "crear",
        "ventas",
        venta.id,
        despues={"numero": venta.numero, "total": venta.total, "encargo": encargo.numero},
    )
    return venta


def crear_de_pedido(db: Session, ctx: Contexto, pedido: "Pedido", datos: "PedidoCobro") -> Venta:
    """#64: cobrar un pedido. Sus productos ya descontaron el inventario al pedirse, así que la
    venta lleva los precios, descuentos y costos guardados y no vuelve a consumir. Pagos,
    propina, descuento de toda la cuenta y autorización funcionan igual que en una venta."""
    sesion = caja.requerir_caja(db, ctx, "cobrar el pedido")
    if datos.cliente_id:
        clientes.obtener(db, ctx, datos.cliente_id)
    activos = [i for i in pedido.items if i.estado == "activo"]
    productos = {
        p.id: p
        for p in db.scalars(
            select(Producto).where(Producto.id.in_({i.producto_id for i in activos}))
        )
    }
    mods = {
        m.id: m
        for m in db.scalars(
            select(Modificador).where(
                Modificador.id.in_({m.modificador_id for i in activos for m in i.modificadores})
            )
        )
    }
    lineas = [
        _Linea(
            cantidad=i.cantidad,
            precio_unitario=i.precio_unitario,
            producto=productos[i.producto_id],
            modificadores=[mods[m.modificador_id] for m in i.modificadores],
            precios_mods=[m.precio for m in i.modificadores],
            bruto=i.bruto,
            descuento=i.descuento,
            nota=i.nota,
            costo=i.costo_total,
            costos_mods=[m.costo_total for m in i.modificadores],
        )
        for i in activos
    ]
    subtotal = sum(linea.bruto for linea in lineas)
    descuento_items = sum(linea.descuento for linea in lineas)
    descuento_venta = monto_descuento(subtotal - descuento_items, datos.descuento)
    descuento_total = descuento_items + descuento_venta
    total = subtotal - descuento_total
    _validar_pagos(db, ctx, datos.pagos, total + datos.propina)
    autorizador = autorizar_descuentos(
        db, ctx, datos.autorizacion, lineas, subtotal - descuento_items, descuento_venta
    )
    motivos = [i.descuento_motivo for i in activos if i.descuento_motivo]
    if datos.descuento:
        motivos.append(datos.descuento.motivo)
    venta = _guardar(
        db,
        ctx,
        sesion,
        lineas,
        datos.pagos,
        consumir=False,
        tipo_servicio=pedido.tipo_servicio,
        cliente_id=datos.cliente_id,
        descuento_total=descuento_total,
        propina=datos.propina,
        descuento_motivo="; ".join(dict.fromkeys(motivos)) or None,
        descuento_autorizado_por=autorizador.id if autorizador else None,
    )
    _movimientos_caja(db, ctx, venta, datos.pagos, {"venta": total, "propina": venta.propina})
    if autorizador:
        descuentos.auditar_autorizacion(db, ctx, autorizador, venta.id, descuento_total)
    auditar(
        db,
        ctx,
        "crear",
        "ventas",
        venta.id,
        despues={"numero": venta.numero, "total": total, "pedido": pedido.numero},
    )
    return venta


def anular(db: Session, ctx: Contexto, venta_id: uuid.UUID, motivo: str, merma=None) -> Venta:
    """RF-15: la venta no se borra. El inventario vuelve a los mismos lotes con su costo original
    (RN-12) y el dinero sale de la caja abierta hoy, aunque la venta sea de una caja ya cerrada
    (RN-03). El número no se reutiliza (RN-04)."""
    venta = obtener(db, ctx, venta_id, bloquear=True)
    if venta.estado == "anulada":
        raise Conflicto("YA_ANULADO", "Esta venta ya se anuló.")
    caja.requerir_caja(db, ctx, "anular la venta (el dinero se devuelve desde la caja)")
    if merma is None:
        motor.reversar(db, ctx, "venta", venta.id)
    else:
        # Lo indicado como perdido queda de merma y el resto vuelve a sus lotes (spec §1b).
        merma_consumo.resolver_consumo(
            db,
            ctx,
            [("venta", venta.id)],
            merma_consumo.desde_entrada(merma),
            "venta_anulada",
            f"Venta {venta.numero} anulada: {motivo}",
        )
    caja.reversar(db, ctx, "venta", venta.id, f"Anulación de la venta {venta.numero}: {motivo}")
    domicilios.cancelar_de_venta(db, venta.id)
    # Si venía de un encargo, vuelve a estar listo para entregar; sus abonos siguen vigentes.
    encargo = db.scalar(select(Encargo).where(Encargo.venta_id == venta.id).with_for_update())
    if encargo is not None:
        encargo.estado = "listo"
        encargo.venta_id = None
        encargo.entregado_en = None
    # Si venía de un pedido, la comida ya salió: el inventario no vuelve y el pedido queda
    # abierto para cobrarlo bien o cancelarlo decidiendo qué pasa con cada producto.
    pedido = db.scalar(select(Pedido).where(Pedido.venta_id == venta.id).with_for_update())
    if pedido is not None:
        pedido.estado = "abierto"
        pedido.venta_id = None
        auditar(
            db,
            ctx,
            "reabrir",
            "pedidos",
            pedido.id,
            antes={"estado": "cobrado", "venta_id": str(venta.id)},
            despues={"estado": "abierto", "motivo": motivo},
        )
    venta.estado = "anulada"
    venta.motivo_anulacion = motivo
    venta.anulada_por = ctx.usuario_id
    venta.anulada_en = ahora()
    db.flush()
    auditar(
        db,
        ctx,
        "anular",
        "ventas",
        venta.id,
        antes={"estado": "pagada"},
        despues={"numero": venta.numero, "total": venta.total, "motivo": motivo},
    )
    return venta


# --- Consultas ------------------------------------------------------------------------------


def obtener(db: Session, ctx: Contexto, venta_id: uuid.UUID, bloquear: bool = False) -> Venta:
    consulta = select(Venta).where(Venta.id == venta_id, Venta.sede_id == ctx.sede_id)
    if bloquear:
        consulta = consulta.with_for_update()
    venta = db.scalar(consulta)
    if venta is None:
        raise NoEncontrado("la venta", venta_id)
    return venta


def salida(db: Session, v: Venta) -> VentaSalida:
    productos = dict(
        db.execute(
            select(Producto.id, Producto.nombre).where(
                Producto.id.in_({i.producto_id for i in v.items})
            )
        ).all()
    )
    mod_ids = {m.modificador_id for i in v.items for m in i.modificadores}
    mods = dict(
        db.execute(
            select(Modificador.id, Modificador.nombre).where(Modificador.id.in_(mod_ids))
        ).all()
    )
    metodos = dict(
        db.execute(
            select(MetodoPago.id, MetodoPago.nombre).where(
                MetodoPago.id.in_({p.metodo_pago_id for p in v.pagos})
            )
        ).all()
    )
    encargo = db.execute(select(Encargo.id, Encargo.numero).where(Encargo.venta_id == v.id)).first()
    pagos = [
        PagoSalida(
            metodo_pago_id=p.metodo_pago_id,
            metodo=metodos.get(p.metodo_pago_id, ""),
            monto=p.monto,
            recibido=p.recibido,
            cambio=(p.recibido - p.monto) if p.recibido is not None else 0,
        )
        for p in v.pagos
    ]
    return VentaSalida(
        id=v.id,
        numero=v.numero,
        fecha=v.fecha,
        caja_sesion_id=v.caja_sesion_id,
        tipo_servicio=v.tipo_servicio,
        cliente_id=v.cliente_id,
        cliente=db.scalar(select(Cliente.nombre).where(Cliente.id == v.cliente_id))
        if v.cliente_id
        else None,
        encargo_id=encargo.id if encargo else None,
        encargo_numero=encargo.numero if encargo else None,
        items=[
            ItemSalida(
                id=i.id,
                producto_id=i.producto_id,
                producto=productos.get(i.producto_id) or i.descripcion or "",
                cantidad=i.cantidad,
                precio_unitario=i.precio_unitario,
                modificadores=[
                    ModificadorSalida(
                        modificador_id=m.modificador_id,
                        nombre=mods.get(m.modificador_id, ""),
                        precio=m.precio,
                        costo_total=m.costo_total,
                    )
                    for m in i.modificadores
                ],
                bruto=i.bruto,
                descuento=i.descuento,
                subtotal=i.subtotal,
                costo_total=i.costo_total,
                nota=i.nota,
            )
            for i in v.items
        ],
        subtotal=v.subtotal,
        descuento_total=v.descuento_total,
        descuento_motivo=v.descuento_motivo,
        descuento_autorizado_por=v.descuento_autorizado_por,
        cortesia=v.subtotal > 0 and v.total == 0,
        total=v.total,
        propina=v.propina,
        valor_domicilio=v.valor_domicilio,
        abonos_aplicados=v.abonos_aplicados,
        cobrado=v.total + v.propina + v.valor_domicilio - v.abonos_aplicados,
        cambio=sum(p.cambio for p in pagos),
        costo_total=v.costo_total,
        pagos=pagos,
        estado=v.estado,
        cajero=db.scalar(select(Usuario.nombre).where(Usuario.id == v.usuario_id)),
        motivo_anulacion=v.motivo_anulacion,
        anulada_en=v.anulada_en,
    )


def listar(
    db: Session,
    ctx: Contexto,
    params: ParamsPagina,
    rango: RangoFechas,
    caja_sesion_id: uuid.UUID | None,
    estado: str | None,
    numero: int | None = None,
    *,
    q: str | None = None,
    orden: str | None = None,
) -> tuple[list[VentaSalida], int]:
    consulta = select(Venta).where(Venta.sede_id == ctx.sede_id)
    consulta = ordenar(
        consulta,
        orden,
        {"numero": Venta.numero, "fecha": Venta.fecha, "total": Venta.total},
        [Venta.numero.desc()],
    )
    if (condicion := buscar(q, cast(Venta.numero, String), Cliente.nombre)) is not None:
        consulta = consulta.outerjoin(Cliente, Cliente.id == Venta.cliente_id).where(condicion)
    if numero is not None:
        consulta = consulta.where(Venta.numero == numero)
    if caja_sesion_id:
        consulta = consulta.where(Venta.caja_sesion_id == caja_sesion_id)
    if estado:
        consulta = consulta.where(Venta.estado == estado)
    if rango.desde:
        consulta = consulta.where(
            Venta.fecha >= datetime.combine(rango.desde, time(), tzinfo=zona())
        )
    if rango.hasta:
        fin = datetime.combine(rango.hasta + timedelta(days=1), time(), tzinfo=zona())
        consulta = consulta.where(Venta.fecha < fin)
    filas, total = paginar(db, consulta, params)
    return [salida(db, v) for v in filas], total


def resumen(db: Session, ctx: Contexto, desde: date, hasta: date) -> ResumenVentas:
    """Totales del rango, lo cobrado por método y lo vendido por producto (sin anuladas)."""
    inicio = datetime.combine(desde, time(), tzinfo=zona())
    fin = datetime.combine(hasta + timedelta(days=1), time(), tzinfo=zona())
    del_rango = (Venta.sede_id == ctx.sede_id, Venta.fecha >= inicio, Venta.fecha < fin)
    pagada = (*del_rango, Venta.estado == "pagada")

    ventas, total, descuentos_, propinas, valor_domicilios = db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(Venta.total), 0),
            func.coalesce(func.sum(Venta.descuento_total), 0),
            func.coalesce(func.sum(Venta.propina), 0),
            func.coalesce(func.sum(Venta.valor_domicilio), 0),
        ).where(*pagada)
    ).one()
    anuladas = db.scalar(select(func.count()).where(*del_rango, Venta.estado == "anulada"))
    por_metodo = db.execute(
        select(MetodoPago.id, MetodoPago.nombre, func.sum(VentaPago.monto))
        .join(Venta, Venta.id == VentaPago.venta_id)
        .join(MetodoPago, MetodoPago.id == VentaPago.metodo_pago_id)
        .where(*pagada)
        .group_by(MetodoPago.id, MetodoPago.nombre, MetodoPago.orden)
        .order_by(MetodoPago.orden, MetodoPago.nombre)
    ).all()
    # Los ítems personalizados de un encargo no tienen producto: se agrupan por su descripción.
    # Las decoraciones, cada una con su referencia, van juntas como "Decoración".
    nombre = func.coalesce(
        Producto.nombre,
        case(
            (VentaItem.descripcion.startswith(PREFIJO_DECORACION), "Decoración"),
            else_=VentaItem.descripcion,
        ),
    )
    productos = db.execute(
        select(
            VentaItem.producto_id,
            nombre,
            func.sum(VentaItem.cantidad),
            func.sum(VentaItem.subtotal),
        )
        .join(Venta, Venta.id == VentaItem.venta_id)
        .outerjoin(Producto, Producto.id == VentaItem.producto_id)
        .where(*pagada)
        .group_by(VentaItem.producto_id, nombre)
        .order_by(func.sum(VentaItem.subtotal).desc(), nombre)
    ).all()
    retenido = db.scalar(
        select(func.coalesce(func.sum(Encargo.monto_retenido), 0)).where(
            Encargo.sede_id == ctx.sede_id,
            Encargo.estado == "cancelado",
            Encargo.cancelado_en >= inicio,
            Encargo.cancelado_en < fin,
        )
    )
    return ResumenVentas(
        desde=desde,
        hasta=hasta,
        ventas=ventas,
        anuladas=anuladas or 0,
        total=int(total),
        descuentos=int(descuentos_),
        propinas=int(propinas),
        domicilios=int(valor_domicilios),
        ingresos_cancelacion=int(retenido or 0),
        por_metodo=[
            MetodoResumen(metodo_pago_id=i, metodo=n, monto=int(m)) for i, n, m in por_metodo
        ],
        productos=[
            ProductoResumen(producto_id=i, producto=n, cantidad=c, valor=int(v))
            for i, n, c, v in productos
        ],
    )

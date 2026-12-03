"""Gastos compuestos (#66): un gasto que se paga por partes, como el arriendo por semanas.

La obligación tiene un total, un periodo y cuotas. Cada pago es un ``Gasto`` normal ligado a la
cuota (sale de su fuente y mueve la caja como siempre). Los reportes de utilidad no cuentan esos
pagos sino lo que corresponde al rango consultado (el devengado), así una liquidación cortada a
mitad de mes lleva la parte que le toca.
"""

import calendar
import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, selectinload

from app.core.deps import Contexto
from app.modules.auditoria.service import auditar
from app.modules.gastos.models import CategoriaGasto, CuotaGasto, Gasto, GastoCompuesto
from app.modules.gastos.schemas import (
    CompuestoCrear,
    CompuestoEditar,
    CompuestoSalida,
    CuotaPorPagar,
    CuotaSalida,
    CuotasEditar,
    GastoCrear,
    PagoCuota,
)
from app.shared.dinero import redondear_a_peso
from app.shared.errores import Conflicto, NoEncontrado
from app.shared.fechas import ahora, hoy

PASO_DIAS = {"diaria": 1, "semanal": 7}


def _sumar_meses(base: date, meses: int) -> date:
    """El mismo día ``meses`` después; en un mes más corto, su último día."""
    total = base.month - 1 + meses
    anio, mes = base.year + total // 12, total % 12 + 1
    return date(anio, mes, min(base.day, calendar.monthrange(anio, mes)[1]))


def fechas_cuotas(desde: date, hasta: date, frecuencia: str, cada_n: int | None) -> list[date]:
    if frecuencia == "mensual":
        fechas, n = [], 0
        while (f := _sumar_meses(desde, n)) <= hasta:
            fechas.append(f)
            n += 1
        return fechas
    if frecuencia == "quincenal":
        # El día de inicio y 15 días después, cada mes (el 1 y el 16): dos cuotas por mes.
        fechas, n = [], 0
        while (base := _sumar_meses(desde, n)) <= hasta:
            fechas += [f for f in (base, base + timedelta(15)) if f <= hasta]
            n += 1
        return fechas
    paso = cada_n if frecuencia == "cada_n_dias" else PASO_DIAS[frecuencia]
    if not paso or paso < 1:
        raise ValueError("La frecuencia necesita un número de días mayor que cero.")
    dias = (hasta - desde).days
    return [desde + timedelta(d) for d in range(0, dias + 1, paso)]


def generar_cuotas(
    total: int, desde: date, hasta: date, frecuencia: str, cada_n: int | None
) -> list[tuple[date, int]]:
    """Reparte el total en cuotas iguales en pesos enteros; el residuo va a la última."""
    fechas = fechas_cuotas(desde, hasta, frecuencia, cada_n)
    base, residuo = divmod(total, len(fechas))
    montos = [base] * len(fechas)
    montos[-1] += residuo
    # Con un total menor que el número de cuotas, las cuotas de 0 no tienen sentido: se juntan.
    pares = [(f, m) for f, m in zip(fechas, montos, strict=True) if m > 0]
    return pares or [(fechas[-1], total)]


def acumulado_dias(total: int, desde: date, hasta: date, corte: date) -> int:
    """Lo devengado desde el inicio del periodo hasta ``corte`` (inclusive), repartido por días.

    Se calcula acumulado y redondeado una vez, así ningún corte pierde ni gana un peso: lo de un
    rango es la resta de dos acumulados.
    """
    if corte < desde:
        return 0
    if corte >= hasta:
        return total
    dias_periodo = (hasta - desde).days + 1
    transcurridos = (corte - desde).days + 1
    return redondear_a_peso(Decimal(total) * transcurridos / dias_periodo)


def devengado_rango(compuesto, cuotas, r_desde: date, r_hasta: date) -> int:
    """Lo que le corresponde al rango [r_desde, r_hasta] según el reparto del compuesto."""
    if compuesto.estado != "vigente" or r_hasta < r_desde:
        return 0
    if compuesto.reparto == "cuotas":
        return sum(c.monto for c in cuotas if r_desde <= c.fecha <= r_hasta)
    t, d, h = compuesto.total, compuesto.desde, compuesto.hasta
    return acumulado_dias(t, d, h, r_hasta) - acumulado_dias(t, d, h, r_desde - timedelta(1))


def siguiente_periodo(desde: date, hasta: date) -> tuple[date, date]:
    """Si el periodo dura meses exactos (un mes, del 15 al 14, un semestre, un año), el
    siguiente dura los mismos meses: así no se corre unos días cada vez. Si no, la misma
    cantidad de días a continuación."""
    for meses in range(1, 25):
        if hasta == _sumar_meses(desde, meses) - timedelta(1):
            inicio = _sumar_meses(desde, meses)
            return inicio, _sumar_meses(desde, 2 * meses) - timedelta(1)
    dias = (hasta - desde).days
    inicio = hasta + timedelta(1)
    return inicio, inicio + timedelta(dias)


# --- Servicio ---------------------------------------------------------------------------------

PROXIMOS_DIAS = 30
# Tope de periodos que se crean de una vez: protege de un año mal escrito.
MAXIMO_POR_VEZ = 60


def obtener(
    db: Session, ctx: Contexto, compuesto_id: uuid.UUID, bloquear: bool = False
) -> GastoCompuesto:
    consulta = select(GastoCompuesto).where(
        GastoCompuesto.id == compuesto_id, GastoCompuesto.sede_id == ctx.sede_id
    )
    if bloquear:
        consulta = consulta.with_for_update()
    c = db.scalar(consulta)
    if c is None:
        raise NoEncontrado("el gasto compuesto", compuesto_id)
    return c


def _poner_cuotas(c: GastoCompuesto, pares: list[tuple[date, int]]) -> None:
    c.cuotas = [
        CuotaGasto(sede_id=c.sede_id, numero=n, fecha=f, monto=m)
        for n, (f, m) in enumerate(pares, start=1)
    ]
    c.total = sum(m for _, m in pares)


def crear(db: Session, ctx: Contexto, datos: CompuestoCrear) -> GastoCompuesto:
    categoria = db.get(CategoriaGasto, datos.categoria_id)
    if categoria is None or categoria.sede_id != ctx.sede_id:
        raise NoEncontrado("la categoría de gasto", datos.categoria_id)
    if not categoria.activa:
        raise Conflicto("CATEGORIA_INACTIVA", "Esa categoría de gasto está inactiva.")
    c = GastoCompuesto(
        id=uuid.uuid4(),
        sede_id=ctx.sede_id,
        categoria_id=categoria.id,
        descripcion=datos.descripcion.strip(),
        proveedor_id=datos.proveedor_id,
        total=datos.total,
        desde=datos.desde,
        hasta=datos.hasta,
        reparto=datos.reparto,
        frecuencia=datos.frecuencia,
        cada_n=datos.cada_n,
        repetir=datos.repetir,
        estado="vigente",
        usuario_id=ctx.usuario_id,
    )
    _poner_cuotas(
        c, generar_cuotas(datos.total, datos.desde, datos.hasta, datos.frecuencia, datos.cada_n)
    )
    db.add(c)
    db.flush()
    auditar(
        db,
        ctx,
        "crear",
        "gastos_compuestos",
        c.id,
        despues={"descripcion": c.descripcion, "total": c.total, "cuotas": len(c.cuotas)},
    )
    return c


def _pagado_por_cuota(db: Session, compuesto_id: uuid.UUID) -> dict[uuid.UUID, int]:
    return dict(
        db.execute(
            select(Gasto.cuota_id, func.sum(Gasto.monto))
            .where(Gasto.compuesto_id == compuesto_id, Gasto.estado == "registrado")
            .group_by(Gasto.cuota_id)
        ).all()
    )


def editar(
    db: Session, ctx: Contexto, compuesto_id: uuid.UUID, datos: CompuestoEditar
) -> GastoCompuesto:
    c = obtener(db, ctx, compuesto_id, bloquear=True)
    if c.estado != "vigente":
        raise Conflicto("ANULADO", "Este gasto compuesto está anulado.")
    cambios = datos.model_dump(exclude_unset=True)
    antes = {k: str(getattr(c, k)) for k in cambios}
    for k, v in cambios.items():
        setattr(c, k, v.strip() if isinstance(v, str) else v)
    if c.hasta < c.desde:
        raise Conflicto("PERIODO_INVALIDO", "El periodo termina antes de empezar.")
    db.flush()
    auditar(
        db,
        ctx,
        "editar",
        "gastos_compuestos",
        c.id,
        antes=antes,
        despues={k: str(v) for k, v in cambios.items()},
    )
    return c


def editar_cuotas(
    db: Session, ctx: Contexto, compuesto_id: uuid.UUID, datos: CuotasEditar
) -> GastoCompuesto:
    """Cambia, agrega o quita cuotas; las que tienen pagos se quedan como están. El total pasa
    a ser la suma de las cuotas."""
    c = obtener(db, ctx, compuesto_id, bloquear=True)
    if c.estado != "vigente":
        raise Conflicto("ANULADO", "Este gasto compuesto está anulado.")
    pagado = _pagado_por_cuota(db, c.id)
    actuales = {q.id: q for q in c.cuotas}
    enviadas = {e.id for e in datos.cuotas if e.id}
    # Con pagos vigentes la cuota no cambia ni se quita. Con pagos anulados se puede cambiar,
    # pero no quitar: el pago anulado la sigue nombrando (nada se borra).
    referenciadas = set(
        db.scalars(select(Gasto.cuota_id).where(Gasto.compuesto_id == c.id).distinct())
    )
    for q in c.cuotas:
        entrada = next((e for e in datos.cuotas if e.id == q.id), None)
        cambia = entrada is None or (entrada.fecha, entrada.monto) != (q.fecha, q.monto)
        if (pagado.get(q.id, 0) > 0 and cambia) or (q.id in referenciadas and entrada is None):
            raise Conflicto(
                "CUOTA_CON_PAGOS",
                f"La cuota {q.numero} ya tiene pagos: no se cambia ni se quita.",
                {"cuota_id": str(q.id)},
            )
    for e in datos.cuotas:
        if e.id and e.id not in actuales:
            raise NoEncontrado("la cuota", e.id)
    antes = {"total": c.total, "cuotas": len(c.cuotas)}
    # Se renumeran por fecha; las que sobran se quitan (sin pagos, ya revisado).
    ordenadas = sorted(datos.cuotas, key=lambda e: (e.fecha, str(e.id or "")))
    conservadas = []
    for n, e in enumerate(ordenadas, start=1):
        q = actuales.get(e.id) if e.id else None
        if q is None:
            q = CuotaGasto(sede_id=c.sede_id, compuesto_id=c.id)
        q.fecha, q.monto = e.fecha, e.monto
        q.numero = -n  # evita chocar con la restricción única mientras se renumera
        conservadas.append(q)
    for q in c.cuotas:
        if q.id not in enviadas:
            db.delete(q)
    db.flush()
    c.cuotas = conservadas
    db.flush()
    for q in conservadas:
        q.numero = -q.numero
    c.total = sum(q.monto for q in conservadas)
    db.flush()
    auditar(
        db,
        ctx,
        "editar_cuotas",
        "gastos_compuestos",
        c.id,
        antes=antes,
        despues={"total": c.total, "cuotas": len(conservadas)},
    )
    return c


def anular(db: Session, ctx: Contexto, compuesto_id: uuid.UUID, motivo: str) -> GastoCompuesto:
    c = obtener(db, ctx, compuesto_id, bloquear=True)
    if c.estado == "anulado":
        raise Conflicto("YA_ANULADO", "Este gasto compuesto ya se anuló.")
    if sum(_pagado_por_cuota(db, c.id).values()):
        raise Conflicto("TIENE_PAGOS", "Tiene pagos registrados: anúlalos primero en Gastos.")
    c.estado, c.motivo_anulacion = "anulado", motivo
    c.anulado_por, c.anulado_en = ctx.usuario_id, ahora()
    c.repetir = False
    db.flush()
    auditar(db, ctx, "anular", "gastos_compuestos", c.id, despues={"motivo": motivo})
    return c


def _cuota_bloqueada(
    db: Session, ctx: Contexto, cuota_id: uuid.UUID
) -> tuple[CuotaGasto, GastoCompuesto]:
    """La cuota, leída otra vez después de bloquear su gasto compuesto: así una edición de
    cuotas al mismo tiempo no deja un monto viejo."""
    cuota = db.get(CuotaGasto, cuota_id)
    if cuota is None or cuota.sede_id != ctx.sede_id:
        raise NoEncontrado("la cuota", cuota_id)
    c = obtener(db, ctx, cuota.compuesto_id, bloquear=True)
    cuota = db.get(CuotaGasto, cuota_id, populate_existing=True)
    if cuota is None:
        raise NoEncontrado("la cuota", cuota_id)
    if c.estado != "vigente":
        raise Conflicto("ANULADO", "Este gasto compuesto está anulado.")
    return cuota, c


def ligables(db: Session, ctx: Contexto, cuota_id: uuid.UUID) -> list[Gasto]:
    """Gastos sueltos ya registrados que podrían ser el pago de esta cuota: misma categoría,
    sin ligar, de los últimos 90 días y que no pasen de lo pendiente."""
    cuota = db.get(CuotaGasto, cuota_id)
    if cuota is None or cuota.sede_id != ctx.sede_id:
        raise NoEncontrado("la cuota", cuota_id)
    c = obtener(db, ctx, cuota.compuesto_id)
    pendiente = cuota.monto - _pagado_por_cuota(db, c.id).get(cuota.id, 0)
    return list(
        db.scalars(
            select(Gasto)
            .where(
                Gasto.sede_id == ctx.sede_id,
                Gasto.estado == "registrado",
                Gasto.compuesto_id.is_(None),
                Gasto.encargo_id.is_(None),
                Gasto.categoria_id == c.categoria_id,
                Gasto.monto <= pendiente,
                Gasto.fecha >= hoy() - timedelta(90),
            )
            .order_by(Gasto.fecha.desc())
            .limit(20)
        )
    )


def ligar_gasto(db: Session, ctx: Contexto, cuota_id: uuid.UUID, gasto_id: uuid.UUID) -> Gasto:
    """Un gasto que se registró suelto (antes de crear el compuesto) pasa a ser el pago de la
    cuota: deja de contar solo y cuenta lo que corresponde al rango, sin duplicar."""
    cuota, c = _cuota_bloqueada(db, ctx, cuota_id)
    gasto = db.get(Gasto, gasto_id, with_for_update=True)
    if gasto is None or gasto.sede_id != ctx.sede_id:
        raise NoEncontrado("el gasto", gasto_id)
    if gasto.estado != "registrado" or gasto.compuesto_id or gasto.encargo_id:
        raise Conflicto("NO_LIGABLE", "Ese gasto está anulado o ya está ligado a otra cosa.")
    pendiente = cuota.monto - _pagado_por_cuota(db, c.id).get(cuota.id, 0)
    if gasto.monto > pendiente:
        raise Conflicto(
            "MONTO_SUPERA_PENDIENTE",
            f"Ese gasto es mayor que lo que le falta a la cuota ({pendiente:,}).".replace(",", "."),
            {"pendiente": pendiente},
        )
    gasto.compuesto_id, gasto.cuota_id = c.id, cuota.id
    db.flush()
    auditar(
        db,
        ctx,
        "ligar",
        "gastos",
        gasto.id,
        despues={"compuesto": str(c.id), "cuota": cuota.numero, "monto": gasto.monto},
    )
    return gasto


def pagar_cuota(db: Session, ctx: Contexto, cuota_id: uuid.UUID, datos: PagoCuota) -> Gasto:
    from app.modules.gastos import service as gastos

    cuota, c = _cuota_bloqueada(db, ctx, cuota_id)
    pendiente = cuota.monto - _pagado_por_cuota(db, c.id).get(cuota.id, 0)
    if datos.monto > pendiente:
        raise Conflicto(
            "MONTO_SUPERA_PENDIENTE",
            f"A la cuota {cuota.numero} solo le faltan ${pendiente:,}.".replace(",", "."),
            {"pendiente": pendiente},
        )
    descripcion = f"{c.descripcion} · cuota {cuota.numero} de {len(c.cuotas)}"[:200]
    return gastos.crear(
        db,
        ctx,
        GastoCrear(
            fecha=datos.fecha,
            categoria_id=c.categoria_id,
            descripcion=descripcion,
            monto=datos.monto,
            metodo_pago_id=datos.metodo_pago_id,
            fuente=datos.fuente,
            proveedor_id=c.proveedor_id,
            soporte_url=datos.soporte_url,
        ),
        compuesto_id=c.id,
        cuota_id=cuota.id,
    )


def repetir_vencidos(db: Session, sede_id: uuid.UUID | None, dia: date) -> int:
    """Crea los periodos siguientes de los compuestos que se repiten y ya terminaron. Pone al
    día varios periodos si el PC estuvo apagado; con el bloqueo nunca se crea uno dos veces."""
    db.execute(text("SELECT pg_advisory_xact_lock(727066)"))
    creados = 0
    while creados < MAXIMO_POR_VEZ:
        consulta = select(GastoCompuesto).where(
            GastoCompuesto.estado == "vigente",
            GastoCompuesto.repetir.is_(True),
            # Con anticipación: el periodo siguiente existe 30 días antes de empezar, así su
            # primera cuota ya sale en «Por pagar».
            GastoCompuesto.hasta < dia + timedelta(PROXIMOS_DIAS),
            ~GastoCompuesto.id.in_(
                select(GastoCompuesto.anterior_id).where(GastoCompuesto.anterior_id.isnot(None))
            ),
        )
        if sede_id is not None:
            consulta = consulta.where(GastoCompuesto.sede_id == sede_id)
        pendientes = db.scalars(consulta).all()
        if not pendientes:
            return creados
        for previo in pendientes:
            desde, hasta = siguiente_periodo(previo.desde, previo.hasta)
            nuevo = GastoCompuesto(
                id=uuid.uuid4(),
                sede_id=previo.sede_id,
                categoria_id=previo.categoria_id,
                descripcion=previo.descripcion,
                proveedor_id=previo.proveedor_id,
                total=previo.total,
                desde=desde,
                hasta=hasta,
                reparto=previo.reparto,
                frecuencia=previo.frecuencia,
                cada_n=previo.cada_n,
                repetir=True,
                anterior_id=previo.id,
                estado="vigente",
                usuario_id=previo.usuario_id,
            )
            _poner_cuotas(
                nuevo, generar_cuotas(previo.total, desde, hasta, previo.frecuencia, previo.cada_n)
            )
            # El anterior deja de repetirse: la cadena sigue desde el nuevo.
            previo.repetir = False
            db.add(nuevo)
            db.flush()
            auditar(
                db,
                None,
                "repetir",
                "gastos_compuestos",
                nuevo.id,
                despues={"anterior": str(previo.id), "desde": str(desde), "hasta": str(hasta)},
                sede_id=previo.sede_id,
            )
            creados += 1
    return creados


def por_pagar(db: Session, ctx: Contexto) -> list[CuotaPorPagar]:
    dia = hoy()
    repetir_vencidos(db, ctx.sede_id, dia)
    limite = dia + timedelta(PROXIMOS_DIAS)
    filas = []
    pagado = dict(
        db.execute(
            select(Gasto.cuota_id, func.sum(Gasto.monto))
            .where(
                Gasto.sede_id == ctx.sede_id,
                Gasto.cuota_id.isnot(None),
                Gasto.estado == "registrado",
            )
            .group_by(Gasto.cuota_id)
        ).all()
    )
    for c in db.scalars(
        select(GastoCompuesto)
        .where(GastoCompuesto.sede_id == ctx.sede_id, GastoCompuesto.estado == "vigente")
        .options(selectinload(GastoCompuesto.cuotas))
    ):
        for q in c.cuotas:
            pendiente = q.monto - pagado.get(q.id, 0)
            if pendiente > 0 and q.fecha <= limite:
                filas.append(
                    CuotaPorPagar(
                        cuota_id=q.id,
                        compuesto_id=c.id,
                        descripcion=c.descripcion,
                        numero=q.numero,
                        de=len(c.cuotas),
                        fecha=q.fecha,
                        pendiente=pendiente,
                        vencida=q.fecha < dia,
                    )
                )
    return sorted(filas, key=lambda f: (f.fecha, f.descripcion, f.numero))


def listar(db: Session, ctx: Contexto, estado: str) -> list[CompuestoSalida]:
    return [
        salida(db, c, con_pagos=False)
        for c in db.scalars(
            select(GastoCompuesto)
            .where(GastoCompuesto.sede_id == ctx.sede_id, GastoCompuesto.estado == estado)
            .order_by(GastoCompuesto.desde.desc(), GastoCompuesto.descripcion)
        )
    ]


def salida(db: Session, c: GastoCompuesto, con_pagos: bool = True) -> CompuestoSalida:
    from app.modules.gastos import service as gastos

    pagado = _pagado_por_cuota(db, c.id)
    total_pagado = sum(pagado.values())
    pagos = (
        [
            gastos.salida(db, g)
            for g in db.scalars(
                select(Gasto)
                .where(Gasto.compuesto_id == c.id)
                .order_by(Gasto.fecha, Gasto.creado_en)
            )
        ]
        if con_pagos
        else []
    )
    return CompuestoSalida(
        id=c.id,
        categoria_id=c.categoria_id,
        categoria=db.scalar(
            select(CategoriaGasto.nombre).where(CategoriaGasto.id == c.categoria_id)
        )
        or "",
        descripcion=c.descripcion,
        proveedor_id=c.proveedor_id,
        total=c.total,
        desde=c.desde,
        hasta=c.hasta,
        reparto=c.reparto,
        frecuencia=c.frecuencia,
        cada_n=c.cada_n,
        repetir=c.repetir,
        estado=c.estado,
        pagado=total_pagado,
        pendiente=max(0, c.total - total_pagado),
        devengado_hoy=devengado_rango(c, c.cuotas, c.desde, hoy()),
        cuotas=[
            CuotaSalida(
                id=q.id,
                numero=q.numero,
                fecha=q.fecha,
                monto=q.monto,
                pagado=pagado.get(q.id, 0),
                pendiente=max(0, q.monto - pagado.get(q.id, 0)),
                tiene_pagos=pagado.get(q.id, 0) > 0,
            )
            for q in c.cuotas
        ],
        pagos=pagos,
    )


# --- Para los reportes ------------------------------------------------------------------------


def _meses(desde: date, hasta: date) -> list[tuple[date, date]]:
    """El rango partido por meses calendario: el reporte de gastos los muestra por mes."""
    tramos, inicio = [], desde
    while inicio <= hasta:
        fin_mes = date(inicio.year, inicio.month, calendar.monthrange(inicio.year, inicio.month)[1])
        tramos.append((inicio, min(fin_mes, hasta)))
        inicio = fin_mes + timedelta(1)
    return tramos


def _vigentes(db: Session, sede_id: uuid.UUID, desde: date, hasta: date) -> list[GastoCompuesto]:
    """Los compuestos vigentes que pueden tocar el rango, con sus cuotas en una sola consulta."""
    # Antes de contar, los periodos que se repiten y ya debían existir: un reporte abierto
    # antes que «Por pagar» (o sin la tarea nocturna) también los cuenta.
    repetir_vencidos(db, sede_id, hoy())
    return list(
        db.scalars(
            select(GastoCompuesto)
            .where(
                GastoCompuesto.sede_id == sede_id,
                GastoCompuesto.estado == "vigente",
                # Por cuotas, una cuota puede caer fuera del periodo: esos se revisan todos.
                (GastoCompuesto.reparto == "cuotas")
                | ((GastoCompuesto.desde <= hasta) & (GastoCompuesto.hasta >= desde)),
            )
            .options(selectinload(GastoCompuesto.cuotas))
        )
    )


def devengado_por_mes(
    db: Session, sede_id: uuid.UUID, desde: date, hasta: date
) -> list[tuple[GastoCompuesto, str, int]]:
    """(compuesto, "AAAA-MM", monto) de lo que le corresponde a cada mes del rango."""
    filas = []
    for c in _vigentes(db, sede_id, desde, hasta):
        for ini, fin in _meses(desde, hasta):
            monto = devengado_rango(c, c.cuotas, ini, fin)
            if monto:
                filas.append((c, f"{ini:%Y-%m}", monto))
    return filas


def devengado_total(db: Session, sede_id: uuid.UUID, desde: date, hasta: date) -> tuple[int, int]:
    """(monto, cuántos compuestos aportan) en el rango."""
    montos = [
        devengado_rango(c, c.cuotas, desde, hasta) for c in _vigentes(db, sede_id, desde, hasta)
    ]
    return sum(montos), sum(1 for m in montos if m)


def resumen_rango(db: Session, sede_id: uuid.UUID, desde: date, hasta: date) -> list[dict]:
    """Una fila por compuesto que toca el rango: lo que le corresponde, lo pagado hasta el
    final del rango y lo que falta."""
    filas = []
    for c in sorted(_vigentes(db, sede_id, desde, hasta), key=lambda x: (x.desde, x.descripcion)):
        devengado = devengado_rango(c, c.cuotas, desde, hasta)
        if not devengado and (c.hasta < desde or c.desde > hasta):
            continue
        pagado = int(
            db.scalar(
                select(func.coalesce(func.sum(Gasto.monto), 0)).where(
                    Gasto.compuesto_id == c.id,
                    Gasto.estado == "registrado",
                    Gasto.fecha <= hasta,
                )
            )
        )
        filas.append(
            {
                "descripcion": c.descripcion,
                "periodo": f"{c.desde:%d/%m/%Y} – {c.hasta:%d/%m/%Y}",
                "total": c.total,
                "devengado": devengado,
                "pagado": pagado,
                "pendiente": max(0, c.total - pagado),
            }
        )
    return filas


def tarea_repetir(db: Session) -> int:
    """Tarea nocturna: crea los periodos siguientes de todas las sedes."""
    return repetir_vencidos(db, None, hoy())

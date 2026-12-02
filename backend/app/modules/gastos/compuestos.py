"""Gastos compuestos (#66): un gasto que se paga por partes, como el arriendo por semanas.

La obligación tiene un total, un periodo y cuotas. Cada pago es un ``Gasto`` normal ligado a la
cuota (sale de su fuente y mueve la caja como siempre). Los reportes de utilidad no cuentan esos
pagos sino lo que corresponde al rango consultado (el devengado), así una liquidación cortada a
mitad de mes lleva la parte que le toca.
"""

import calendar
from datetime import date, timedelta
from decimal import Decimal

from app.shared.dinero import redondear_a_peso

PASO_DIAS = {"diaria": 1, "semanal": 7, "quincenal": 15}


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
    """Si el periodo es un mes calendario completo, el mes siguiente; si no, la misma cantidad
    de días a continuación."""
    if desde.day == 1 and hasta == date(
        desde.year, desde.month, calendar.monthrange(desde.year, desde.month)[1]
    ):
        nuevo = _sumar_meses(desde, 1)
        return nuevo, date(nuevo.year, nuevo.month, calendar.monthrange(nuevo.year, nuevo.month)[1])
    dias = (hasta - desde).days
    inicio = hasta + timedelta(1)
    return inicio, inicio + timedelta(dias)

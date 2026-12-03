"""Cuotas y devengado de los gastos compuestos (#66): lógica pura, sin base de datos."""

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.modules.gastos.compuestos import (
    acumulado_dias,
    devengado_rango,
    generar_cuotas,
    siguiente_periodo,
)

DIC_1, DIC_31 = date(2026, 12, 1), date(2026, 12, 31)


def test_semanal_reparte_en_cuotas_iguales():
    cuotas = generar_cuotas(1_200_000, DIC_1, DIC_31, "semanal", None)
    assert [f.day for f, _ in cuotas] == [1, 8, 15, 22, 29]
    assert [m for _, m in cuotas] == [240_000] * 5


def test_el_residuo_va_a_la_ultima_cuota():
    cuotas = generar_cuotas(1_000_000, DIC_1, DIC_31, "semanal", None)
    montos = [m for _, m in cuotas]
    assert sum(montos) == 1_000_000
    assert montos[:-1] == [200_000] * 4 and montos[-1] == 200_000
    cuotas = generar_cuotas(1_000_001, DIC_1, DIC_31, "semanal", None)
    assert sum(m for _, m in cuotas) == 1_000_001
    assert cuotas[-1][1] == 200_001


def test_mensual_desde_el_31_cae_en_el_ultimo_dia_de_meses_cortos():
    cuotas = generar_cuotas(400_000, date(2026, 1, 31), date(2026, 4, 30), "mensual", None)
    assert [f for f, _ in cuotas] == [
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 31),
        date(2026, 4, 30),
    ]


def test_cada_n_dias_y_quincenal_y_diaria():
    assert [f.day for f, _ in generar_cuotas(300, DIC_1, DIC_31, "cada_n_dias", 10)] == [
        1,
        11,
        21,
        31,
    ]
    # Quincenal: el día de inicio y 15 días después, cada mes (el 1 y el 16).
    assert [f.day for f, _ in generar_cuotas(300, DIC_1, DIC_31, "quincenal", None)] == [1, 16]
    febrero = generar_cuotas(1000, date(2027, 1, 1), date(2027, 2, 28), "quincenal", None)
    assert [f"{f:%m-%d}" for f, _ in febrero] == ["01-01", "01-16", "02-01", "02-16"]
    desde_el_20 = generar_cuotas(1000, date(2026, 12, 20), date(2027, 1, 19), "quincenal", None)
    assert [f"{f:%m-%d}" for f, _ in desde_el_20] == ["12-20", "01-04"]
    assert len(generar_cuotas(31_000, DIC_1, DIC_31, "diaria", None)) == 31


def test_acumulado_por_dias_al_15():
    assert acumulado_dias(1_200_000, DIC_1, DIC_31, date(2026, 12, 15)) == 580_645
    assert acumulado_dias(1_200_000, DIC_1, DIC_31, DIC_31) == 1_200_000
    assert acumulado_dias(1_200_000, DIC_1, DIC_31, date(2026, 11, 30)) == 0
    assert acumulado_dias(1_200_000, DIC_1, DIC_31, date(2027, 3, 1)) == 1_200_000


def _compuesto(total, desde, hasta, reparto="dias"):
    return SimpleNamespace(total=total, desde=desde, hasta=hasta, reparto=reparto, estado="vigente")


@pytest.mark.parametrize("total", [1, 999_999, 1_200_000])
@pytest.mark.parametrize(
    "desde,hasta",
    [
        (date(2026, 2, 1), date(2026, 2, 28)),
        (date(2026, 11, 1), date(2026, 11, 30)),
        (DIC_1, DIC_31),
    ],
)
def test_por_dias_nunca_se_pierde_un_peso(total, desde, hasta):
    c = _compuesto(total, desde, hasta)
    dias = (hasta - desde).days + 1
    por_dia = [
        devengado_rango(c, [], desde + timedelta(d), desde + timedelta(d)) for d in range(dias)
    ]
    assert sum(por_dia) == total
    corte = desde + timedelta(dias // 2)
    assert (
        devengado_rango(c, [], desde, corte) + devengado_rango(c, [], corte + timedelta(1), hasta)
        == total
    )
    # Un rango más ancho que el periodo cuenta solo el periodo.
    assert devengado_rango(c, [], desde - timedelta(40), hasta + timedelta(40)) == total


def test_por_cuotas_cuentan_las_del_rango():
    c = _compuesto(1_200_000, DIC_1, DIC_31, "cuotas")
    cuotas = [
        SimpleNamespace(fecha=f, monto=m)
        for f, m in generar_cuotas(1_200_000, DIC_1, DIC_31, "semanal", None)
    ]
    assert devengado_rango(c, cuotas, DIC_1, date(2026, 12, 15)) == 720_000
    assert devengado_rango(c, cuotas, date(2026, 12, 16), DIC_31) == 480_000


def test_anulado_no_devenga():
    c = _compuesto(1_200_000, DIC_1, DIC_31)
    c.estado = "anulado"
    assert devengado_rango(c, [], DIC_1, DIC_31) == 0


def test_siguiente_periodo():
    assert siguiente_periodo(DIC_1, DIC_31) == (date(2027, 1, 1), date(2027, 1, 31))
    assert siguiente_periodo(date(2026, 1, 1), date(2026, 1, 31)) == (
        date(2026, 2, 1),
        date(2026, 2, 28),
    )
    assert siguiente_periodo(date(2026, 12, 5), date(2026, 12, 18)) == (
        date(2026, 12, 19),
        date(2027, 1, 1),
    )


def test_siguiente_periodo_de_varios_meses_y_a_mitad_de_mes():
    # Semestre, año (también bisiesto) y arriendo del 15 al 14: no se corren.
    assert siguiente_periodo(date(2026, 1, 1), date(2026, 6, 30)) == (
        date(2026, 7, 1),
        date(2026, 12, 31),
    )
    assert siguiente_periodo(date(2027, 1, 1), date(2027, 12, 31)) == (
        date(2028, 1, 1),
        date(2028, 12, 31),
    )
    assert siguiente_periodo(date(2026, 12, 15), date(2027, 1, 14)) == (
        date(2027, 1, 15),
        date(2027, 2, 14),
    )
    assert siguiente_periodo(date(2027, 1, 15), date(2027, 2, 14)) == (
        date(2027, 2, 15),
        date(2027, 3, 14),
    )

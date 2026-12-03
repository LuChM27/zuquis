"""Reportes con gastos compuestos (#66): la utilidad y la tabla de gastos cuentan lo que le
corresponde al rango; el flujo de dinero cuenta lo pagado."""

from datetime import date

from app.modules.reportes.cifras import totales
from app.modules.reportes.dinero import flujo, gastos_por
from app.modules.reportes.periodo import Periodo
from app.tareas import ejecutar
from tests.conftest import SEDE_PRINCIPAL
from tests.fixtures_compuestos import crear_compuesto, pagar
from tests.fixtures_reportes import reporte, seccion
from tests.fixtures_ventas import API, post

DIC_1, DIC_15, DIC_16, DIC_31 = (date(2026, 12, d) for d in (1, 15, 16, 31))


def _periodo(desde, hasta):
    return Periodo(sede_id=SEDE_PRINCIPAL, desde=desde, hasta=hasta)


def test_utilidad_cuenta_lo_que_corresponde_al_rango(cliente, admin, db, arriendo_cat, metodos):
    c = crear_compuesto(cliente, admin, arriendo_cat, frecuencia="cada_n_dias", cada_n=8).json()
    assert [q["monto"] for q in c["cuotas"]] == [300_000] * 4
    for cuota in c["cuotas"][:2]:
        pagar(
            cliente,
            admin,
            cuota["id"],
            300_000,
            metodos["Bancolombia"],
            "banco",
            fecha="2026-12-02",
        )
    db.expire_all()
    assert totales(db, _periodo(DIC_1, DIC_15)).gastos == 580_645
    # Cortar en dos da exactamente el mes completo.
    assert (
        totales(db, _periodo(DIC_1, DIC_15)).gastos + totales(db, _periodo(DIC_16, DIC_31)).gastos
        == 1_200_000
    )
    # El flujo de dinero sí muestra lo pagado.
    assert sum(f.sale for f in flujo(db, _periodo(DIC_1, DIC_31)) if f.tipo == "gasto") == 600_000


def test_reporte_de_gastos_con_seccion_de_compuestos(cliente, admin, db, arriendo_cat, metodos):
    c = crear_compuesto(cliente, admin, arriendo_cat, frecuencia="cada_n_dias", cada_n=8).json()
    for cuota in c["cuotas"][:2]:
        pagar(
            cliente,
            admin,
            cuota["id"],
            300_000,
            metodos["Bancolombia"],
            "banco",
            fecha="2026-12-02",
        )
    filas = gastos_por(db, _periodo(DIC_1, DIC_15))
    assert [(f.categoria, f.fuente, f.monto) for f in filas] == [
        ("Arriendo del local", "compuesto", 580_645)
    ]
    r = reporte(cliente, admin, "gastos", DIC_1, DIC_15).json()
    assert seccion(r, "Por categoría")["totales"]["monto"] == 580_645
    compuestos = seccion(r, "Gastos compuestos")
    assert compuestos["filas"] == [
        {
            "descripcion": "Arriendo diciembre",
            "periodo": "01/12/2026 – 31/12/2026",
            "total": 1_200_000,
            "devengado": 580_645,
            "pagado": 600_000,
            "pendiente": 600_000,
        }
    ]


def test_gasto_suelto_sigue_sumando(cliente, admin, db, arriendo_cat, metodos):
    crear_compuesto(cliente, admin, arriendo_cat)
    post(
        cliente,
        admin,
        "/gastos",
        {
            "fecha": "2026-12-10",
            "categoria_id": arriendo_cat,
            "descripcion": "Reparación del local",
            "monto": 50_000,
            "metodo_pago_id": metodos["Bancolombia"],
            "fuente": "banco",
        },
    )
    assert totales(db, _periodo(DIC_1, DIC_15)).gastos == 580_645 + 50_000


def test_reparto_por_cuotas(cliente, admin, db, arriendo_cat):
    crear_compuesto(cliente, admin, arriendo_cat, reparto="cuotas")  # 5 de 240.000 (1,8,15,22,29)
    assert totales(db, _periodo(DIC_1, DIC_15)).gastos == 720_000


def test_anulado_no_cuenta(cliente, admin, db, arriendo_cat):
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    cliente.post(
        f"{API}/gastos-compuestos/{c['id']}/anular",
        headers=admin,
        json={"motivo": "Se canceló el contrato"},
    )
    assert totales(db, _periodo(DIC_1, DIC_31)).gastos == 0


def test_la_tarea_nocturna_crea_el_siguiente_periodo(
    cliente, admin, db, arriendo_cat, reloj, monkeypatch
):
    from app import tareas

    crear_compuesto(cliente, admin, arriendo_cat, repetir=True)
    db.commit()
    reloj("2027-01-02T02:00:00-05:00")

    class Sesion:
        def __enter__(self):
            return db

        def __exit__(self, *_):
            return False

    monkeypatch.setattr(tareas, "SesionLocal", Sesion)
    ejecutar()
    assert any(
        f.categoria == "Arriendo del local"
        for f in gastos_por(db, _periodo(date(2027, 1, 1), date(2027, 1, 31)))
    )


def test_el_reporte_incluye_el_periodo_siguiente_aunque_nadie_abra_por_pagar(
    cliente, admin, db, arriendo_cat, reloj
):
    reloj("2026-12-10T10:00:00-05:00")
    crear_compuesto(cliente, admin, arriendo_cat, repetir=True)
    # Pasó la fiesta de fin de año con el PC apagado: lo primero que se abre es el reporte.
    reloj("2027-01-20T10:00:00-05:00")
    assert totales(db, _periodo(date(2027, 1, 1), date(2027, 1, 31))).gastos == 1_200_000


def test_el_reporte_no_escribe_nada(cliente, admin, db, arriendo_cat, reloj):
    from sqlalchemy import func, select

    from app.modules.auditoria.models import Auditoria
    from app.modules.gastos.models import GastoCompuesto

    reloj("2026-12-10T10:00:00-05:00")
    crear_compuesto(cliente, admin, arriendo_cat, repetir=True)
    reloj("2027-03-20T10:00:00-05:00")
    contar = (
        lambda: db.scalar(select(func.count()).select_from(GastoCompuesto)),
        lambda: db.scalar(select(func.count()).select_from(Auditoria)),
    )
    antes = [f() for f in contar]
    # Enero, febrero y marzo se cuentan aunque todavía no estén guardados.
    p = _periodo(date(2027, 1, 1), date(2027, 3, 31))
    assert totales(db, p).gastos == 3 * 1_200_000
    assert [f() for f in contar] == antes

"""Gastos compuestos (#66): obligación con cuotas, pagos ligados y repetición."""

from datetime import date

from sqlalchemy import select

from app.modules.auditoria.models import Auditoria
from app.modules.gastos import compuestos
from app.modules.gastos.models import GastoCompuesto
from tests.conftest import SEDE_PRINCIPAL
from tests.fixtures_compuestos import crear_compuesto, pagar
from tests.fixtures_ventas import API, esperado


def test_crear_genera_las_cuotas(cliente, admin, arriendo_cat):
    r = crear_compuesto(cliente, admin, arriendo_cat)
    assert r.status_code == 201, r.text
    c = r.json()
    assert [(q["fecha"], q["monto"]) for q in c["cuotas"]] == [
        (f"2026-12-{d:02d}", 240_000) for d in (1, 8, 15, 22, 29)
    ]
    assert (c["total"], c["pagado"], c["pendiente"]) == (1_200_000, 0, 1_200_000)


def test_pagar_parcial_y_el_resto(cliente, admin, arriendo_cat, metodos, caja_abierta):
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    cuota = c["cuotas"][0]["id"]
    antes = esperado(cliente, admin)["Efectivo"]
    r = pagar(cliente, admin, cuota, 100_000, metodos["Efectivo"])
    assert r.status_code == 201, r.text
    assert r.json()["descripcion"] == "Arriendo diciembre · cuota 1 de 5"
    assert r.json()["categoria_id"] == arriendo_cat
    assert esperado(cliente, admin)["Efectivo"] == antes - 100_000
    pagar(cliente, admin, cuota, 140_000, metodos["Efectivo"])
    detalle = cliente.get(f"{API}/gastos-compuestos/{c['id']}", headers=admin).json()
    q = detalle["cuotas"][0]
    assert (q["pagado"], q["pendiente"], q["tiene_pagos"]) == (240_000, 0, True)
    assert (detalle["pagado"], detalle["pendiente"]) == (240_000, 960_000)


def test_no_se_paga_de_mas(cliente, admin, arriendo_cat, metodos):
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    r = pagar(cliente, admin, c["cuotas"][0]["id"], 240_001, metodos["Nequi"], "banco")
    assert (r.status_code, r.json()["codigo"]) == (409, "MONTO_SUPERA_PENDIENTE")


def test_cajero_solo_paga_desde_la_caja(
    cliente,
    admin,
    arriendo_cat,
    metodos,
    caja_abierta,
    crear_usuario,
    login,
):
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    cajero = login(crear_usuario("cajero"))
    cuota = c["cuotas"][0]["id"]
    assert pagar(cliente, cajero, cuota, 1000, metodos["Nequi"], "banco").status_code == 403
    assert pagar(cliente, cajero, cuota, 1000, metodos["Efectivo"]).status_code == 201


def test_anular_el_pago_devuelve_la_cuota(cliente, admin, arriendo_cat, metodos):
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    g = pagar(cliente, admin, c["cuotas"][0]["id"], 240_000, metodos["Nequi"], "banco").json()
    cliente.post(f"{API}/gastos/{g['id']}/anular", headers=admin, json={"motivo": "Error"})
    q = cliente.get(f"{API}/gastos-compuestos/{c['id']}", headers=admin).json()["cuotas"][0]
    assert (q["pagado"], q["pendiente"], q["tiene_pagos"]) == (0, 240_000, False)


def test_editar_cuotas_cambia_el_total_y_se_audita(cliente, admin, db, arriendo_cat, metodos):
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    cuotas = [{"id": q["id"], "fecha": q["fecha"], "monto": q["monto"]} for q in c["cuotas"]]
    cuotas[4]["monto"] = 300_000
    url = f"{API}/gastos-compuestos/{c['id']}/cuotas"
    r = cliente.put(url, headers=admin, json={"cuotas": cuotas})
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 1_260_000
    assert db.scalar(
        select(Auditoria).where(
            Auditoria.entidad == "gastos_compuestos", Auditoria.accion == "editar_cuotas"
        )
    )
    # Una cuota con pagos no se cambia.
    pagar(cliente, admin, cuotas[0]["id"], 1000, metodos["Nequi"], "banco")
    cuotas[0]["monto"] = 500_000
    r = cliente.put(url, headers=admin, json={"cuotas": cuotas})
    assert (r.status_code, r.json()["codigo"]) == (409, "CUOTA_CON_PAGOS")


def test_anular_con_pagos_se_rechaza(cliente, admin, arriendo_cat, metodos):
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    pagar(cliente, admin, c["cuotas"][0]["id"], 1000, metodos["Nequi"], "banco")
    url = f"{API}/gastos-compuestos/{c['id']}/anular"
    r = cliente.post(url, headers=admin, json={"motivo": "Se canceló"})
    assert (r.status_code, r.json()["codigo"]) == (409, "TIENE_PAGOS")


def test_anular_sin_pagos_sale_de_por_pagar(cliente, admin, arriendo_cat, reloj):
    reloj("2026-12-10T10:00:00-05:00")
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    por_pagar = cliente.get(f"{API}/gastos-compuestos/por-pagar", headers=admin).json()
    assert len(por_pagar) == 5
    r = cliente.post(
        f"{API}/gastos-compuestos/{c['id']}/anular", headers=admin, json={"motivo": "Error"}
    )
    assert r.status_code == 200, r.text
    assert cliente.get(f"{API}/gastos-compuestos/por-pagar", headers=admin).json() == []


def test_por_pagar_vencidas_primero(cliente, admin, arriendo_cat, reloj):
    reloj("2026-12-10T10:00:00-05:00")
    crear_compuesto(cliente, admin, arriendo_cat)
    filas = cliente.get(f"{API}/gastos-compuestos/por-pagar", headers=admin).json()
    assert [(f["fecha"], f["vencida"]) for f in filas[:3]] == [
        ("2026-12-01", True),
        ("2026-12-08", True),
        ("2026-12-15", False),
    ]
    assert (filas[0]["numero"], filas[0]["de"], filas[0]["pendiente"]) == (1, 5, 240_000)


def test_repetir_pone_al_dia_y_no_duplica(cliente, admin, db, arriendo_cat):
    crear_compuesto(cliente, admin, arriendo_cat, repetir=True)
    crear_compuesto(cliente, admin, arriendo_cat, descripcion="Internet")  # no repite
    # Con 30 días de anticipación: al 15 de marzo ya existe el de abril.
    creados = compuestos.repetir_vencidos(db, SEDE_PRINCIPAL, date(2027, 3, 15))
    assert creados == 4
    assert compuestos.repetir_vencidos(db, SEDE_PRINCIPAL, date(2027, 3, 15)) == 0
    periodos = sorted(
        (g.desde, g.hasta)
        for g in db.scalars(
            select(GastoCompuesto).where(GastoCompuesto.descripcion.like("Arriendo%"))
        )
    )
    assert periodos == [
        (date(2026, 12, 1), date(2026, 12, 31)),
        (date(2027, 1, 1), date(2027, 1, 31)),
        (date(2027, 2, 1), date(2027, 2, 28)),
        (date(2027, 3, 1), date(2027, 3, 31)),
        (date(2027, 4, 1), date(2027, 4, 30)),
    ]


def test_detener_la_repeticion(cliente, admin, db, arriendo_cat):
    c = crear_compuesto(cliente, admin, arriendo_cat, repetir=True).json()
    r = cliente.patch(f"{API}/gastos-compuestos/{c['id']}", headers=admin, json={"repetir": False})
    assert r.status_code == 200, r.text
    assert compuestos.repetir_vencidos(db, SEDE_PRINCIPAL, date(2027, 3, 15)) == 0


def test_permisos(cliente, arriendo_cat, crear_usuario, login):
    mesero = login(crear_usuario("mesero"))
    assert crear_compuesto(cliente, mesero, arriendo_cat).status_code == 403
    assert cliente.get(f"{API}/gastos-compuestos", headers=mesero).status_code == 403


def test_limites_contra_errores_de_digitacion(cliente, admin, arriendo_cat, reloj):
    reloj("2026-12-10T10:00:00-05:00")
    # Un periodo de más de un año (p. ej. 2126 en vez de 2026) no se acepta.
    r = crear_compuesto(cliente, admin, arriendo_cat, hasta="2126-12-31", frecuencia="diaria")
    assert r.status_code == 422
    # Repetir desde hace años (2016 en vez de 2026) tampoco: crearía decenas de periodos.
    r = crear_compuesto(
        cliente, admin, arriendo_cat, desde="2016-12-01", hasta="2016-12-31", repetir=True
    )
    assert r.status_code == 422
    # Sin repetir, un gasto viejo sí se puede registrar.
    r = crear_compuesto(cliente, admin, arriendo_cat, desde="2016-12-01", hasta="2016-12-31")
    assert r.status_code == 201, r.text


def test_cuotas_repetidas_en_la_edicion_se_rechazan(cliente, admin, arriendo_cat):
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    q = c["cuotas"][0]
    cuotas = [{"id": q["id"], "fecha": q["fecha"], "monto": q["monto"]}] * 2
    r = cliente.put(
        f"{API}/gastos-compuestos/{c['id']}/cuotas", headers=admin, json={"cuotas": cuotas}
    )
    assert r.status_code == 422


def test_el_siguiente_aparece_en_por_pagar_antes_de_empezar(cliente, admin, arriendo_cat, reloj):
    reloj("2026-12-20T10:00:00-05:00")
    crear_compuesto(cliente, admin, arriendo_cat, repetir=True)
    fechas = [
        f["fecha"] for f in cliente.get(f"{API}/gastos-compuestos/por-pagar", headers=admin).json()
    ]
    assert "2027-01-01" in fechas


def test_ligar_un_gasto_ya_registrado(cliente, admin, db, arriendo_cat, metodos):
    from app.modules.reportes.cifras import totales
    from app.modules.reportes.periodo import Periodo

    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    suelto = cliente.post(
        f"{API}/gastos",
        headers=admin,
        json={
            "fecha": "2026-12-02",
            "categoria_id": arriendo_cat,
            "descripcion": "Arriendo semana 1",
            "monto": 240_000,
            "metodo_pago_id": metodos["Bancolombia"],
            "fuente": "banco",
        },
    ).json()
    cuota = c["cuotas"][0]["id"]
    url = f"{API}/gastos-compuestos/cuotas/{cuota}/ligar"
    r = cliente.post(url, headers=admin, json={"gasto_id": suelto["id"]})
    assert r.status_code == 200, r.text
    assert (r.json()["compuesto_id"], r.json()["cuota_id"]) == (c["id"], cuota)
    q = cliente.get(f"{API}/gastos-compuestos/{c['id']}", headers=admin).json()["cuotas"][0]
    assert q["pendiente"] == 0
    # Ya no cuenta dos veces: solo lo que corresponde al mes.
    p = Periodo(sede_id=SEDE_PRINCIPAL, desde=date(2026, 12, 1), hasta=date(2026, 12, 31))
    assert totales(db, p).gastos == 1_200_000
    # Uno ya ligado, o más grande que lo pendiente, no se liga.
    assert cliente.post(url, headers=admin, json={"gasto_id": suelto["id"]}).status_code == 409


def test_candidatos_para_ligar(cliente, admin, arriendo_cat, metodos):
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    for monto in (200_000, 500_000):
        cliente.post(
            f"{API}/gastos",
            headers=admin,
            json={
                "fecha": "2026-12-02",
                "categoria_id": arriendo_cat,
                "descripcion": f"Arriendo {monto}",
                "monto": monto,
                "metodo_pago_id": metodos["Bancolombia"],
                "fuente": "banco",
            },
        )
    cuota = c["cuotas"][0]["id"]
    r = cliente.get(f"{API}/gastos-compuestos/cuotas/{cuota}/ligables", headers=admin)
    assert [g["monto"] for g in r.json()] == [200_000]


# --- Revisión del PR #71 ----------------------------------------------------------------------


def _url(c):
    return f"{API}/gastos-compuestos/{c['id']}"


def test_editar_aplica_los_mismos_limites_que_crear(cliente, admin, arriendo_cat, reloj):
    reloj("2026-12-10T10:00:00-05:00")
    c = crear_compuesto(cliente, admin, arriendo_cat, repetir=True).json()
    # 2016 en vez de 2026 en un gasto que se repite.
    r = cliente.patch(_url(c), headers=admin, json={"desde": "2016-12-01"})
    assert (r.status_code, r.json()["codigo"]) == (409, "PERIODO_INVALIDO")
    r = cliente.patch(_url(c), headers=admin, json={"hasta": "2126-12-31"})
    assert (r.status_code, r.json()["codigo"]) == (409, "PERIODO_INVALIDO")
    # Prender la repetición en un gasto viejo tampoco.
    viejo = crear_compuesto(
        cliente, admin, arriendo_cat, desde="2016-12-01", hasta="2016-12-31"
    ).json()
    r = cliente.patch(_url(viejo), headers=admin, json={"repetir": True})
    assert (r.status_code, r.json()["codigo"]) == (409, "PERIODO_INVALIDO")
    # Cambiar solo la descripción del viejo sí se puede.
    r = cliente.patch(_url(viejo), headers=admin, json={"descripcion": "Arriendo 2016"})
    assert r.status_code == 200, r.text


def test_editar_no_pisa_el_periodo_siguiente_ni_el_anterior(cliente, admin, db, arriendo_cat):
    c = crear_compuesto(cliente, admin, arriendo_cat, repetir=True).json()
    compuestos.repetir_vencidos(db, SEDE_PRINCIPAL, date(2026, 12, 15))
    db.commit()  # un 409 revierte lo que no se guardó
    enero = db.scalar(select(GastoCompuesto).where(GastoCompuesto.desde == date(2027, 1, 1)))
    r = cliente.patch(_url(c), headers=admin, json={"hasta": "2027-01-15"})
    assert (r.status_code, r.json()["codigo"]) == (409, "SE_CRUZA_CON_OTRO_PERIODO")
    r = cliente.patch(
        f"{API}/gastos-compuestos/{enero.id}", headers=admin, json={"desde": "2026-12-20"}
    )
    assert (r.status_code, r.json()["codigo"]) == (409, "SE_CRUZA_CON_OTRO_PERIODO")


def test_cambiar_el_periodo_sin_pagos_recalcula_las_cuotas(cliente, admin, arriendo_cat):
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    r = cliente.patch(_url(c), headers=admin, json={"hasta": "2026-12-14"})
    assert r.status_code == 200, r.text
    assert [(q["numero"], q["fecha"], q["monto"]) for q in r.json()["cuotas"]] == [
        (1, "2026-12-01", 600_000),
        (2, "2026-12-08", 600_000),
    ]
    assert r.json()["total"] == 1_200_000


def test_cambiar_el_periodo_con_pagos_no_deja_cuotas_por_fuera(
    cliente, admin, arriendo_cat, metodos
):
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    pagar(cliente, admin, c["cuotas"][0]["id"], 1000, metodos["Nequi"], "banco")
    r = cliente.patch(_url(c), headers=admin, json={"hasta": "2026-12-14"})
    assert (r.status_code, r.json()["codigo"]) == (409, "CUOTA_FUERA_DEL_PERIODO")
    # Alargarlo sí: las cuotas se quedan como están.
    r = cliente.patch(_url(c), headers=admin, json={"hasta": "2027-01-05"})
    assert r.status_code == 200, r.text
    assert len(r.json()["cuotas"]) == 5


def test_ligar_exige_la_misma_categoria(cliente, admin, arriendo_cat, metodos):
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    cats = cliente.get(f"{API}/categorias-gasto", headers=admin).json()
    otra = next(x["id"] for x in cats if x["id"] != arriendo_cat and x["activa"])
    suelto = cliente.post(
        f"{API}/gastos",
        headers=admin,
        json={
            "fecha": "2026-12-02",
            "categoria_id": otra,
            "descripcion": "Servicios",
            "monto": 1000,
            "metodo_pago_id": metodos["Bancolombia"],
            "fuente": "banco",
        },
    ).json()
    url = f"{API}/gastos-compuestos/cuotas/{c['cuotas'][0]['id']}/ligar"
    r = cliente.post(url, headers=admin, json={"gasto_id": suelto["id"]})
    assert (r.status_code, r.json()["codigo"]) == (409, "NO_LIGABLE")


def test_categoria_inactiva_se_sigue_pagando_y_no_se_desactiva_si_se_repite(
    cliente, admin, arriendo_cat, metodos
):
    url_cat = f"{API}/categorias-gasto/{arriendo_cat}"
    rep = crear_compuesto(cliente, admin, arriendo_cat, repetir=True).json()
    r = cliente.patch(url_cat, headers=admin, json={"activa": False})
    assert (r.status_code, r.json()["codigo"]) == (409, "CATEGORIA_CON_REPETICION")
    cliente.patch(_url(rep), headers=admin, json={"repetir": False})
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    assert cliente.patch(url_cat, headers=admin, json={"activa": False}).status_code == 200
    r = pagar(cliente, admin, c["cuotas"][0]["id"], 1000, metodos["Nequi"], "banco")
    assert r.status_code == 201, r.text


def test_cuota_con_pago_anulado_no_se_puede_quitar(cliente, admin, arriendo_cat, metodos):
    c = crear_compuesto(cliente, admin, arriendo_cat).json()
    assert all(q["se_puede_quitar"] for q in c["cuotas"])
    g = pagar(cliente, admin, c["cuotas"][0]["id"], 1000, metodos["Nequi"], "banco").json()
    cliente.post(f"{API}/gastos/{g['id']}/anular", headers=admin, json={"motivo": "Error"})
    q = cliente.get(_url(c), headers=admin).json()["cuotas"][0]
    assert (q["tiene_pagos"], q["se_puede_quitar"]) == (False, False)
    resto = [{"id": x["id"], "fecha": x["fecha"], "monto": x["monto"]} for x in c["cuotas"][1:]]
    r = cliente.put(f"{_url(c)}/cuotas", headers=admin, json={"cuotas": resto})
    assert r.status_code == 409 and "anularon" in r.json()["mensaje"]

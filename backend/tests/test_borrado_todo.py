"""Los libros solo se borran dentro de un «borrar todo»; la auditoría nunca."""

import uuid

import pytest
from sqlalchemy import text

from app.modules.borrado import documentos
from app.modules.inventario import motor
from tests.conftest import SEDE_PRINCIPAL
from tests.fixtures_compuestos import crear_compuesto, pagar
from tests.fixtures_encargos import abonar, alistar, cerrar_cuadrada, crear_encargo, entregar, torta
from tests.fixtures_ventas import API, lote, post, stock, vender, venta_mockup

LIBROS = ["caja_movimientos", "movimientos_inventario"]


def contar(db, tabla: str) -> int:
    return db.execute(text(f"SELECT count(*) FROM {tabla}")).scalar_one()  # noqa: S608


def marca(db, valor: str) -> None:
    db.execute(text("SELECT set_config('zuquis.borrado_total', :v, true)"), {"v": valor})


@pytest.mark.parametrize("tabla", LIBROS)
def test_libros_no_se_borran_sin_la_marca(cliente, admin, carta, metodos, caja_abierta, db, tabla):
    vender(cliente, admin, venta_mockup(carta, metodos))
    antes = contar(db, tabla)
    assert antes > 0
    with pytest.raises(Exception, match="no se puede"), db.begin_nested():
        db.execute(text(f"DELETE FROM {tabla}"))  # noqa: S608
    assert contar(db, tabla) == antes


@pytest.mark.parametrize("tabla", LIBROS)
def test_libros_se_borran_con_la_marca(cliente, admin, carta, metodos, caja_abierta, db, tabla):
    vender(cliente, admin, venta_mockup(carta, metodos))
    assert contar(db, tabla) > 0
    marca(db, "on")
    db.execute(text(f"DELETE FROM {tabla}"))  # noqa: S608
    assert contar(db, tabla) == 0


def test_auditoria_no_se_borra_ni_con_la_marca(cliente, admin, carta, metodos, caja_abierta, db):
    vender(cliente, admin, venta_mockup(carta, metodos))
    antes = contar(db, "auditoria")
    assert antes > 0
    marca(db, "on")
    with pytest.raises(Exception, match="no se puede"), db.begin_nested():
        db.execute(text("DELETE FROM auditoria"))
    assert contar(db, "auditoria") == antes


# --- Borrar con todo su historial (Task 2) ---------------------------------------------------

CROISSANT = "Croissant de jamón y queso"


def impacto_todo(cliente, headers, tipo, id_):
    return cliente.get(f"{API}/borrado/{tipo}/{id_}/impacto-todo", headers=headers)


def borrar_todo(cliente, headers, tipo, id_, confirmacion):
    params = {"modo": "todo"}
    if confirmacion is not None:
        params["confirmacion"] = confirmacion
    return cliente.delete(f"{API}/borrado/{tipo}/{id_}", headers=headers, params=params)


def cuantos(db, sql: str, **params) -> int:
    return db.execute(text(f"SELECT count(*) FROM {sql}"), params).scalar_one()  # noqa: S608


def sano(db) -> None:
    assert motor.verificar(db, SEDE_PRINCIPAL)[1] == []
    malos = db.execute(
        text(
            "SELECT count(*) FROM lotes WHERE cantidad_disponible < 0 "
            "OR cantidad_disponible > cantidad_inicial"
        )
    ).scalar_one()
    assert malos == 0


def venta_simple(cliente, headers, metodos, items, total, metodo="Efectivo", **extra):
    """Una venta sin descuento ni propina, pagada completa con un método."""
    r = vender(
        cliente,
        headers,
        {
            "tipo_servicio": "local",
            "items": [{"producto_id": p["id"], "cantidad": str(n)} for p, n in items],
            "pagos": [{"metodo_pago_id": metodos[metodo], "monto": total}],
        }
        | extra,
    )
    assert r.status_code == 201, r.text
    return r.json()


def con_croissant(cliente, admin, carta, metodos, n_pastel=0):
    items = [(carta["croissant"], 1)] + ([(carta["pastel"], n_pastel)] if n_pastel else [])
    return venta_simple(cliente, admin, metodos, items, 7500 + 4500 * n_pastel)


def solo_pastel(cliente, admin, carta, metodos, n=1, **extra):
    return venta_simple(cliente, admin, metodos, [(carta["pastel"], n)], 4500 * n, **extra)


def test_producto_se_va_con_sus_ventas_completas(cliente, admin, carta, metodos, caja_abierta, db):
    con = con_croissant(cliente, admin, carta, metodos, n_pastel=2)
    sin = solo_pastel(cliente, admin, carta, metodos)
    assert stock(db, "producto", carta["pastel"]["id"]) == 9
    costo_sin = sin["costo_total"]

    r = borrar_todo(cliente, admin, "productos", carta["croissant"]["id"], CROISSANT)
    assert r.status_code == 204, r.text

    assert cuantos(db, "ventas WHERE id = :v", v=con["id"]) == 0
    assert cuantos(db, "venta_items WHERE venta_id = :v", v=con["id"]) == 0
    assert cuantos(db, "venta_pagos WHERE venta_id = :v", v=con["id"]) == 0
    assert cuantos(db, "caja_movimientos WHERE referencia_id = :v", v=con["id"]) == 0
    assert cuantos(db, "productos WHERE id = :p", p=carta["croissant"]["id"]) == 0
    assert cuantos(db, "lotes WHERE item_id = :p", p=carta["croissant"]["id"]) == 0
    # El otro producto sigue y su stock vuelve a lo de antes de esa venta.
    assert cuantos(db, "productos WHERE id = :p", p=carta["pastel"]["id"]) == 1
    assert stock(db, "producto", carta["pastel"]["id"]) == 11
    otra = cliente.get(f"{API}/ventas/{sin['id']}", headers=admin).json()
    assert otra["costo_total"] == costo_sin
    sano(db)


def test_impacto_todo_cuenta_documentos_y_cierres(cliente, admin, carta, metodos, caja_abierta, db):
    v1 = con_croissant(cliente, admin, carta, metodos)
    v2 = con_croissant(cliente, admin, carta, metodos, n_pastel=1)
    cerrar_cuadrada(cliente, admin)

    r = impacto_todo(cliente, admin, "productos", carta["croissant"]["id"])
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["nombre"] == CROISSANT
    doc = datos["documentos"][0]
    assert (doc["tipo"], doc["etiqueta"], doc["cantidad"]) == ("ventas", "ventas", 2)
    assert [e["numero"] for e in doc["ejemplos"]] == [str(v2["numero"]), str(v1["numero"])]
    assert doc["ejemplos"][0]["total"] == v2["total"]
    (cierre,) = datos["cierres"]
    assert cierre["abierta"] is False
    assert cierre["cambio"] == -(v1["total"] + v2["total"])
    assert datos["existencias"] is True
    # El resumen no borra nada.
    assert cuantos(db, "ventas WHERE id IN (:a, :b)", a=v1["id"], b=v2["id"]) == 2


def test_cierre_afectado_recalcula_esperado_y_diferencia(
    cliente, admin, carta, metodos, caja_abierta, db
):
    con_croissant(cliente, admin, carta, metodos)
    solo_pastel(cliente, admin, carta, metodos)
    cerrado = cerrar_cuadrada(cliente, admin)
    assert cerrado["Efectivo"] == 100000 + 7500 + 4500

    r = borrar_todo(cliente, admin, "productos", carta["croissant"]["id"], CROISSANT)
    assert r.status_code == 204, r.text

    esperado_, contado, diferencia = db.execute(
        text("SELECT esperado, contado, diferencia FROM caja_arqueos WHERE metodo_pago_id = :m"),
        {"m": metodos["Efectivo"]},
    ).one()
    assert esperado_ == 100000 + 4500
    assert contado == 100000 + 7500 + 4500
    assert diferencia == contado - esperado_ == 7500
    sano(db)


def test_encargo_entregado_se_va_con_su_venta_abonos_y_domicilio(
    cliente, admin, carta, metodos, cliente_a, domiciliario, caja_abierta, db
):
    e = crear_encargo(
        cliente,
        admin,
        torta(
            cliente_a["id"],
            tipo_entrega="domicilio",
            items=[{"producto_id": carta["croissant"]["id"], "cantidad": "1", "precio": 90000}],
        ),
    ).json()
    assert abonar(cliente, admin, e, 40000, metodos["Nequi"]).status_code == 201
    alistar(cliente, admin, e)
    r = entregar(
        cliente,
        admin,
        e,
        [{"metodo_pago_id": metodos["Efectivo"], "monto": 55000}],
        valor_domicilio=5000,
        domicilio={"domiciliario_id": domiciliario["id"], "direccion": e["direccion_entrega"]},
    )
    assert r.status_code == 200, r.text
    venta_id = r.json()["venta_id"]
    solo_pastel(cliente, admin, carta, metodos)
    # El domiciliario ya recibió lo suyo: ese pago es dinero que salió y se queda.
    r = cliente.post(
        f"{API}/caja/liquidar-domicilios",
        headers=admin,
        json={"domiciliario_id": domiciliario["id"]},
    )
    assert r.status_code == 200, r.text
    cerrado = cerrar_cuadrada(cliente, admin)
    assert (cerrado["Nequi"], cerrado["Efectivo"]) == (40000, 100000 + 55000 + 4500 - 5000)

    datos = impacto_todo(cliente, admin, "productos", carta["croissant"]["id"]).json()
    assert {d["tipo"]: d["cantidad"] for d in datos["documentos"]} == {"ventas": 1, "encargos": 1}
    assert datos["cierres"][0]["cambio"] == -(40000 + 55000)

    r = borrar_todo(cliente, admin, "productos", carta["croissant"]["id"], CROISSANT)
    assert r.status_code == 204, r.text
    assert cuantos(db, "encargos WHERE id = :e", e=e["id"]) == 0
    assert cuantos(db, "encargo_abonos WHERE encargo_id = :e", e=e["id"]) == 0
    assert cuantos(db, "ventas WHERE id = :v", v=venta_id) == 0
    assert cuantos(db, "domicilios") == 0
    arqueo = dict(
        db.execute(
            text(
                "SELECT metodo_pago_id::text, esperado FROM caja_arqueos WHERE esperado <> contado"
            )
        ).all()
    )
    assert arqueo == {metodos["Nequi"]: 0, metodos["Efectivo"]: 100000 + 4500 - 5000}
    assert cuantos(db, "caja_arqueos WHERE diferencia <> contado - esperado") == 0
    sano(db)


def insumo_nuevo(cliente, admin, nombre, unidad="g"):
    return post(cliente, admin, "/insumos", {"nombre": nombre, "unidad_base": unidad})


def preparado(cliente, admin, carta, nombre, items, precio=6000):
    p = post(
        cliente,
        admin,
        "/productos",
        {
            "categoria_id": carta["soda"]["categoria_id"],
            "nombre": nombre,
            "tipo": "preparado",
            "precio": precio,
        },
    )
    r = cliente.put(
        f"{API}/productos/{p['id']}/receta",
        headers=admin,
        json={"rendimiento": "1", "items": items},
    )
    assert r.status_code == 200, r.text
    return p


def comprar(cliente, admin, insumo, cantidad, costo, proveedor=None, metodo=None):
    datos = {
        "estado_pago": "contado" if metodo else "por_pagar",
        "metodo_pago_id": metodo,
        "desde_caja": bool(metodo),
        "proveedor_id": proveedor["id"] if proveedor else None,
        "items": [{"insumo_id": insumo["id"], "cantidad": cantidad, "costo_total": costo}],
    }
    return post(cliente, admin, "/compras", datos)


def test_insumo_se_va_con_compras_y_sale_de_recetas(
    cliente, admin, carta, metodos, caja_abierta, db
):
    cacao = insumo_nuevo(cliente, admin, "Cacao todo")
    compra = comprar(cliente, admin, cacao, "1000", 10000, metodo=metodos["Efectivo"])
    chocolate = preparado(
        cliente,
        admin,
        carta,
        "Chocolate todo",
        [
            {"insumo_id": cacao["id"], "cantidad": "10"},
            {"insumo_id": carta["insumos"]["Jarabe venta"], "cantidad": "5"},
        ],
    )
    vieja = venta_simple(cliente, admin, metodos, [(chocolate, 1)], 6000)
    assert vieja["costo_total"] == 100 + 150
    lote_compra = db.execute(
        text("SELECT lote_id FROM compra_items WHERE compra_id = :c"), {"c": compra["id"]}
    ).scalar_one()

    r = borrar_todo(cliente, admin, "insumos", cacao["id"], "Cacao todo")
    assert r.status_code == 204, r.text
    assert cuantos(db, "compras WHERE id = :c", c=compra["id"]) == 0
    assert cuantos(db, "pagos_compra WHERE compra_id = :c", c=compra["id"]) == 0
    assert cuantos(db, "caja_movimientos WHERE referencia_id = :c", c=compra["id"]) == 0
    assert cuantos(db, "lotes WHERE id = :l", l=lote_compra) == 0
    receta = cliente.get(f"{API}/productos/{chocolate['id']}/receta", headers=admin).json()
    assert [i["insumo_id"] for i in receta["items"]] == [carta["insumos"]["Jarabe venta"]]
    venta = cliente.get(f"{API}/ventas/{vieja['id']}", headers=admin).json()
    assert venta["costo_total"] == 250
    sano(db)


def test_compra_borrada_reabre_el_faltante_que_regularizo(
    cliente, admin, carta, metodos, caja_abierta, db
):
    cliente.patch(f"{API}/configuracion", headers=admin, json={"permitir_venta_sin_stock": True})
    cacao = insumo_nuevo(cliente, admin, "Cacao faltante")
    chocolate = preparado(
        cliente, admin, carta, "Chocolate faltante", [{"insumo_id": cacao["id"], "cantidad": "20"}]
    )
    venta = venta_simple(cliente, admin, metodos, [(chocolate, 1)], 6000)
    proveedor = post(cliente, admin, "/proveedores", {"nombre": "Proveedor faltante"})
    comprar(cliente, admin, cacao, "1000", 10000, proveedor=proveedor)
    fila = "SELECT estado, cantidad_pendiente, regularizado_por_mov_id FROM faltantes_inventario"
    estado, pendiente, mov = db.execute(text(fila)).one()
    assert (estado, pendiente) == ("regularizado", 0) and mov is not None

    r = borrar_todo(cliente, admin, "proveedores", proveedor["id"], "Proveedor faltante")
    assert r.status_code == 204, r.text
    assert db.execute(text(fila)).one() == ("abierto", 20, None)
    assert cuantos(db, "ventas WHERE id = :v", v=venta["id"]) == 1
    assert stock(db, "insumo", cacao["id"]) == 0
    sano(db)


def test_proveedor_suelta_sus_gastos(cliente, admin, carta, metodos, caja_abierta, db):
    proveedor = post(cliente, admin, "/proveedores", {"nombre": "Proveedor gastos"})
    cacao = insumo_nuevo(cliente, admin, "Cacao proveedor")
    compra = comprar(cliente, admin, cacao, "500", 5000, proveedor=proveedor)
    cats = cliente.get(f"{API}/categorias-gasto", headers=admin).json()
    cat = next(c for c in cats if not c["sistema"])
    gasto = post(
        cliente,
        admin,
        "/gastos",
        {
            "categoria_id": cat["id"],
            "descripcion": "Transporte",
            "monto": 8000,
            "metodo_pago_id": metodos["Efectivo"],
            "fuente": "caja",
            "proveedor_id": proveedor["id"],
        },
    )

    r = borrar_todo(cliente, admin, "proveedores", proveedor["id"], "Proveedor gastos")
    assert r.status_code == 204, r.text
    assert cuantos(db, "compras WHERE id = :c", c=compra["id"]) == 0
    assert cuantos(db, "proveedores WHERE id = :p", p=proveedor["id"]) == 0
    assert cuantos(db, "gastos WHERE id = :g AND proveedor_id IS NULL", g=gasto["id"]) == 1
    sano(db)


def test_cliente_suelta_sus_ventas_y_se_lleva_sus_encargos(
    cliente, admin, carta, metodos, cliente_a, caja_abierta, db
):
    venta = solo_pastel(cliente, admin, carta, metodos, cliente_id=cliente_a["id"])
    e = crear_encargo(cliente, admin, torta(cliente_a["id"])).json()
    assert abonar(cliente, admin, e, 30000, metodos["Nequi"]).status_code == 201

    r = borrar_todo(cliente, admin, "clientes", cliente_a["id"], "Cliente A")
    assert r.status_code == 204, r.text
    assert cuantos(db, "ventas WHERE id = :v AND cliente_id IS NULL", v=venta["id"]) == 1
    assert cuantos(db, "encargos WHERE id = :e", e=e["id"]) == 0
    assert cuantos(db, "encargo_abonos WHERE encargo_id = :e", e=e["id"]) == 0
    assert cuantos(db, "caja_movimientos WHERE referencia_tipo = 'encargo_abono'") == 0
    assert cuantos(db, "clientes WHERE id = :c", c=cliente_a["id"]) == 0
    sano(db)


def vender_a_domicilio(cliente, admin, carta, metodos, domiciliario):
    r = vender(
        cliente,
        admin,
        {
            "tipo_servicio": "domicilio",
            "items": [{"producto_id": carta["pastel"]["id"], "cantidad": "1"}],
            "valor_domicilio": 4000,
            "domicilio": {
                "domiciliario_id": domiciliario["id"],
                "direccion": "Cra 10 # 5-20",
                "telefono": "300 123 4567",
            },
            "pagos": [{"metodo_pago_id": metodos["Efectivo"], "monto": 8500}],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


CAJA = "SELECT id, tipo, monto FROM caja_movimientos ORDER BY id"
ARQUEOS = "SELECT id, esperado, contado, diferencia FROM caja_arqueos ORDER BY id"
VENTA = "SELECT tipo_servicio, valor_domicilio, total FROM ventas WHERE id = :v"


def test_domiciliario_se_lleva_solo_sus_domicilios(
    cliente, admin, carta, metodos, domiciliario, caja_abierta, db
):
    """Borrar un domiciliario no toca el dinero: solo se van sus domicilios."""
    venta = vender_a_domicilio(cliente, admin, carta, metodos, domiciliario)
    r = cliente.post(
        f"{API}/caja/liquidar-domicilios",
        headers=admin,
        json={"domiciliario_id": domiciliario["id"]},
    )
    assert r.status_code == 200, r.text
    cerrar_cuadrada(cliente, admin)
    caja = db.execute(text(CAJA)).all()
    arqueos = db.execute(text(ARQUEOS)).all()
    fila_venta = db.execute(text(VENTA), {"v": venta["id"]}).one()
    assert {m.tipo for m in caja} >= {"venta", "domicilio", "pago_domiciliario"}

    datos = impacto_todo(cliente, admin, "domiciliarios", domiciliario["id"]).json()
    assert (datos["documentos"], datos["cierres"], datos["existencias"]) == ([], [], False)

    r = borrar_todo(cliente, admin, "domiciliarios", domiciliario["id"], "Carlos")
    assert r.status_code == 204, r.text
    assert cuantos(db, "domicilios") == 0
    assert cuantos(db, "domiciliarios WHERE id = :d", d=domiciliario["id"]) == 0
    assert db.execute(text(VENTA), {"v": venta["id"]}).one() == fila_venta
    assert fila_venta == ("domicilio", 4000, 4500)
    assert db.execute(text(CAJA)).all() == caja
    assert db.execute(text(ARQUEOS)).all() == arqueos
    sano(db)


def test_domiciliario_con_venta_anulada_no_descuadra_la_caja(
    cliente, admin, carta, metodos, domiciliario, caja_abierta, db
):
    venta = vender_a_domicilio(cliente, admin, carta, metodos, domiciliario)
    r = cliente.post(
        f"{API}/ventas/{venta['id']}/anular", headers=admin, json={"motivo": "Pedido repetido"}
    )
    assert r.status_code == 200, r.text
    cerrar_cuadrada(cliente, admin)
    neto = "SELECT coalesce(sum(monto), 0) FROM caja_movimientos WHERE referencia_id = :v"
    assert db.execute(text(neto), {"v": venta["id"]}).scalar_one() == 0
    caja = db.execute(text(CAJA)).all()
    arqueos = db.execute(text(ARQUEOS)).all()

    r = borrar_todo(cliente, admin, "domiciliarios", domiciliario["id"], "Carlos")
    assert r.status_code == 204, r.text
    assert cuantos(db, "domicilios") == 0
    assert db.execute(text(neto), {"v": venta["id"]}).scalar_one() == 0
    assert db.execute(text(CAJA)).all() == caja
    assert db.execute(text(ARQUEOS)).all() == arqueos
    sano(db)


def test_categoria_de_gasto_se_lleva_gastos_y_compuestos(
    cliente, admin, metodos, arriendo_cat, caja_abierta, db
):
    r = crear_compuesto(cliente, admin, arriendo_cat)
    assert r.status_code == 201, r.text
    cuota = r.json()["cuotas"][0]
    assert pagar(cliente, admin, cuota["id"], cuota["monto"], metodos["Efectivo"]).status_code in (
        200,
        201,
    )
    post(
        cliente,
        admin,
        "/gastos",
        {
            "categoria_id": arriendo_cat,
            "descripcion": "Arriendo bodega",
            "monto": 50000,
            "metodo_pago_id": metodos["Efectivo"],
            "fuente": "caja",
        },
    )
    assert cuantos(db, "gastos WHERE categoria_id = :c", c=arriendo_cat) == 2

    r = borrar_todo(cliente, admin, "categorias-gasto", arriendo_cat, "Arriendo del local")
    assert r.status_code == 204, r.text
    assert cuantos(db, "gastos") == 0
    assert cuantos(db, "gastos_compuestos") == 0
    assert cuantos(db, "cuotas_gasto") == 0
    assert cuantos(db, "caja_movimientos WHERE referencia_tipo = 'gasto'") == 0
    assert cuantos(db, "categorias_gasto WHERE id = :c", c=arriendo_cat) == 0


def test_confirmacion_distinta_409_y_no_borra(cliente, admin, carta, metodos, caja_abierta, db):
    venta = con_croissant(cliente, admin, carta, metodos)
    pid = carta["croissant"]["id"]
    for mal in ("croissant de jamón y queso", f"{CROISSANT} ", " " + CROISSANT, None):
        r = borrar_todo(cliente, admin, "productos", pid, mal)
        assert r.status_code == 409, (mal, r.text)
        assert r.json()["codigo"] == "CONFIRMACION"
        assert r.json()["mensaje"] == "Escribe el nombre exacto para confirmar."
    # Renombrado entre el resumen y el borrado: el nombre viejo ya no sirve.
    r = cliente.patch(f"{API}/productos/{pid}", headers=admin, json={"nombre": "Croissant nuevo"})
    assert r.status_code == 200, r.text
    assert borrar_todo(cliente, admin, "productos", pid, CROISSANT).status_code == 409
    assert cuantos(db, "ventas WHERE id = :v", v=venta["id"]) == 1
    assert cuantos(db, "productos WHERE id = :p", p=pid) == 1


def test_falla_a_mitad_no_borra_nada(cliente, admin, carta, metodos, caja_abierta, db, monkeypatch):
    venta = con_croissant(cliente, admin, carta, metodos, n_pastel=1)
    cerrar_cuadrada(cliente, admin)
    antes = {
        t: contar(db, t)
        for t in (
            "ventas",
            "lotes",
            "movimientos_inventario",
            "caja_movimientos",
            "productos",
            "auditoria",
        )
    }
    arqueos = db.execute(text("SELECT id, esperado FROM caja_arqueos ORDER BY id")).all()
    disponibles = db.execute(text("SELECT id, cantidad_disponible FROM lotes ORDER BY id")).all()

    def falla(*a, **k):
        raise RuntimeError("falla a propósito")

    monkeypatch.setattr(documentos, "recalcular_arqueos", falla)
    with pytest.raises(RuntimeError):
        borrar_todo(cliente, admin, "productos", carta["croissant"]["id"], CROISSANT)

    assert {t: contar(db, t) for t in antes} == antes
    assert db.execute(text("SELECT id, esperado FROM caja_arqueos ORDER BY id")).all() == arqueos
    assert (
        db.execute(text("SELECT id, cantidad_disponible FROM lotes ORDER BY id")).all()
        == disponibles
    )
    assert cuantos(db, "ventas WHERE id = :v", v=venta["id"]) == 1
    # Y la marca no quedó encendida: los libros siguen cerrados.
    with pytest.raises(Exception, match="no se puede"), db.begin_nested():
        db.execute(text("DELETE FROM caja_movimientos"))


def test_usuarios_sedes_y_categorias_no_tienen_todo(cliente, admin, carta, crear_usuario):
    otro = crear_usuario("cajero")
    categoria = carta["croissant"]["categoria_id"]
    for tipo, id_ in (
        ("usuarios", str(otro.id)),
        ("sedes", str(SEDE_PRINCIPAL)),
        ("categorias", categoria),
    ):
        for r in (
            impacto_todo(cliente, admin, tipo, id_),
            borrar_todo(cliente, admin, tipo, id_, "x"),
        ):
            assert r.status_code == 409, (tipo, r.text)
            assert r.json()["codigo"] == "NO_SE_PUEDE_BORRAR"
            assert r.json()["mensaje"] == (
                "Esto no se borra con todo su historial: desactívalo o bórralo manteniendo el "
                "historial."
            )


def test_todo_queda_en_auditoria_con_conteos(cliente, admin, carta, metodos, caja_abierta):
    con_croissant(cliente, admin, carta, metodos)
    pid = carta["croissant"]["id"]
    assert borrar_todo(cliente, admin, "productos", pid, CROISSANT).status_code == 204
    eventos = cliente.get(f"{API}/auditoria", headers=admin, params={"entidad_id": pid}).json()[
        "items"
    ]
    (evento,) = [e for e in eventos if e["accion"] == "borrar"]
    antes = evento["antes"]
    assert (antes["nombre"], antes["modo"]) == (CROISSANT, "todo")
    assert antes["registros"]["ventas"] == 1
    assert antes["registros"]["venta_items"] == 1
    assert antes["registros"]["lotes"] == 1


@pytest.mark.parametrize("tabla", LIBROS)
def test_libros_siguen_bloqueados_tras_borrar_todo(
    cliente, admin, carta, metodos, caja_abierta, db, tabla
):
    con_croissant(cliente, admin, carta, metodos)
    solo_pastel(cliente, admin, carta, metodos)
    assert (
        borrar_todo(cliente, admin, "productos", carta["croissant"]["id"], CROISSANT).status_code
        == 204
    )
    antes = contar(db, tabla)
    assert antes > 0
    with pytest.raises(Exception, match="no se puede"), db.begin_nested():
        db.execute(text(f"DELETE FROM {tabla}"))  # noqa: S608
    assert contar(db, tabla) == antes


@pytest.mark.parametrize(
    "sql",
    ["UPDATE caja_movimientos SET motivo = 'x'", "UPDATE movimientos_inventario SET cantidad = 1"],
)
def test_libros_no_se_actualizan_ni_con_la_marca(
    cliente, admin, carta, metodos, caja_abierta, db, sql
):
    vender(cliente, admin, venta_mockup(carta, metodos))
    marca(db, "on")
    with pytest.raises(Exception, match="no se puede"), db.begin_nested():
        db.execute(text(sql))


def test_insumo_se_lleva_las_producciones_que_lo_consumieron(
    cliente, admin, carta, metodos, caja_abierta, db, ctx
):
    harina = insumo_nuevo(cliente, admin, "Harina todo")
    lote(db, ctx, "insumo", harina["id"], "1000", "2")
    galleta = post(
        cliente,
        admin,
        "/productos",
        {
            "categoria_id": carta["pastel"]["categoria_id"],
            "nombre": "Galleta todo",
            "tipo": "lote",
            "precio": 2000,
        },
    )
    r = cliente.put(
        f"{API}/productos/{galleta['id']}/receta",
        headers=admin,
        json={"rendimiento": "10", "items": [{"insumo_id": harina["id"], "cantidad": "100"}]},
    )
    assert r.status_code == 200, r.text
    r = cliente.post(
        f"{API}/producciones",
        headers=admin,
        json={"producto_id": galleta["id"], "cantidad_producida": "10"},
    )
    assert r.status_code == 201, r.text
    produccion = r.json()
    venta = venta_simple(cliente, admin, metodos, [(galleta, 2)], 4000)

    datos = impacto_todo(cliente, admin, "insumos", harina["id"]).json()
    assert {d["tipo"]: d["cantidad"] for d in datos["documentos"]} == {"producciones": 1}
    assert datos["existencias"] is True

    r = borrar_todo(cliente, admin, "insumos", harina["id"], "Harina todo")
    assert r.status_code == 204, r.text
    assert cuantos(db, "producciones WHERE id = :p", p=produccion["id"]) == 0
    assert cuantos(db, "lotes WHERE item_id = :g", g=galleta["id"]) == 0
    # La venta queda con el costo que registró; las existencias de la galleta vuelven a cero.
    assert cuantos(db, "ventas WHERE id = :v", v=venta["id"]) == 1
    assert (
        cliente.get(f"{API}/ventas/{venta['id']}", headers=admin).json()["costo_total"]
        == (venta["costo_total"])
    )
    assert stock(db, "producto", galleta["id"]) == 0
    sano(db)


def test_metodo_de_pago_se_lleva_lo_pagado_con_el(cliente, admin, carta, metodos, caja_abierta, db):
    mixta = vender(cliente, admin, venta_mockup(carta, metodos)).json()
    queda = solo_pastel(cliente, admin, carta, metodos)
    cerrar_cuadrada(cliente, admin)

    r = borrar_todo(cliente, admin, "metodos-pago", metodos["Nequi"], "Nequi")
    assert r.status_code == 204, r.text
    assert cuantos(db, "ventas WHERE id = :v", v=mixta["id"]) == 0
    assert cuantos(db, "ventas WHERE id = :v", v=queda["id"]) == 1
    assert cuantos(db, "metodos_pago WHERE id = :m", m=metodos["Nequi"]) == 0
    esperado_, contado = db.execute(
        text("SELECT esperado, contado FROM caja_arqueos WHERE metodo_pago_id = :m"),
        {"m": metodos["Efectivo"]},
    ).one()
    assert (esperado_, contado) == (100000 + 4500, 100000 + 4500 + 28500)
    sano(db)


# --- Historiales grandes y otra sede (revisión final) ----------------------------------------


def test_en_no_tiene_el_tope_de_parametros(db):
    """Un IN de 70.000 ids revienta en PostgreSQL (65.535 parámetros); `en` manda un arreglo."""
    from sqlalchemy import func, select

    lotes = documentos._t("lotes")
    ids = [uuid.uuid4() for _ in range(70_000)]
    consulta = select(func.count()).select_from(lotes).where(documentos.en(lotes.c.id, ids))
    assert db.scalar(consulta) == 0
    assert (
        db.scalar(select(func.count()).select_from(lotes).where(documentos.en(lotes.c.id, set())))
        == 0
    )


def test_lotes_chicos_dan_el_mismo_resultado(
    cliente, admin, carta, metodos, caja_abierta, db, monkeypatch
):
    monkeypatch.setattr(documentos, "TAMANO_LOTE", 2)
    con = con_croissant(cliente, admin, carta, metodos, n_pastel=2)
    solo_pastel(cliente, admin, carta, metodos)
    cerrar_cuadrada(cliente, admin)
    antes = impacto_todo(cliente, admin, "productos", carta["croissant"]["id"]).json()
    assert antes["documentos"][0]["cantidad"] == 1
    assert (
        borrar_todo(cliente, admin, "productos", carta["croissant"]["id"], CROISSANT).status_code
        == 204
    )
    assert cuantos(db, "ventas WHERE id = :v", v=con["id"]) == 0
    sano(db)


def test_faltante_se_reabre_con_lotes_chicos(
    cliente, admin, carta, metodos, caja_abierta, db, monkeypatch
):
    monkeypatch.setattr(documentos, "TAMANO_LOTE", 1)
    test_compra_borrada_reabre_el_faltante_que_regularizo(
        cliente, admin, carta, metodos, caja_abierta, db
    )


def test_borrar_todo_en_una_sede_no_toca_la_otra(
    cliente, admin, carta, metodos, caja_abierta, db, crear_usuario, login
):
    from app.core.deps import Contexto
    from app.modules.configuracion.models import Sede

    norte = Sede(nombre="Sede Norte")
    db.add(norte)
    db.commit()
    usuario_b = crear_usuario("admin", sede_id=norte.id)
    admin_b = login(usuario_b, sede_id=norte.id)
    ctx_b = Contexto(usuario_id=usuario_b.id, sede_id=norte.id)

    # La otra sede tiene lo mismo, con el mismo nombre, y sus propias ventas y caja.
    post(cliente, admin_b, "/metodos-pago", {"nombre": "Efectivo", "es_efectivo": True})
    metodos_b = {
        m["nombre"]: m["id"] for m in cliente.get(f"{API}/metodos-pago", headers=admin_b).json()
    }
    cat = post(cliente, admin_b, "/categorias", {"nombre": "Panadería"})
    croissant_b = post(
        cliente,
        admin_b,
        "/productos",
        {"categoria_id": cat["id"], "nombre": CROISSANT, "tipo": "lote", "precio": 7500},
    )
    lote(db, ctx_b, "producto", croissant_b["id"], "8", "2000")
    r = cliente.post(f"{API}/caja/abrir", headers=admin_b, json={"base_inicial": 100000})
    assert r.status_code == 201, r.text
    venta_b = venta_simple(cliente, admin_b, metodos_b, [(croissant_b, 1)], 7500)
    cerrar_cuadrada(cliente, admin_b)
    antes = {
        t: cuantos(db, f"{t} WHERE sede_id = :s", s=norte.id)
        for t in (
            "ventas",
            "venta_items",
            "lotes",
            "movimientos_inventario",
            "caja_movimientos",
            "caja_sesiones",
        )
    }
    arqueo = (
        "SELECT a.esperado, a.contado FROM caja_arqueos a "
        "JOIN caja_sesiones s ON s.id = a.caja_sesion_id WHERE s.sede_id = :s"
    )
    arqueo_b = db.execute(text(arqueo), {"s": norte.id}).all()

    con_croissant(cliente, admin, carta, metodos)
    cerrar_cuadrada(cliente, admin)
    r = borrar_todo(cliente, admin, "productos", carta["croissant"]["id"], CROISSANT)
    assert r.status_code == 204, r.text

    despues = {t: cuantos(db, f"{t} WHERE sede_id = :s", s=norte.id) for t in antes}
    assert despues == antes
    assert cuantos(db, "ventas WHERE id = :v", v=venta_b["id"]) == 1
    assert cuantos(db, "productos WHERE id = :p", p=croissant_b["id"]) == 1
    assert db.execute(text(arqueo), {"s": norte.id}).all() == arqueo_b
    assert motor.stock(db, norte.id, "producto", uuid.UUID(croissant_b["id"])) == 7
    assert motor.verificar(db, norte.id)[1] == []

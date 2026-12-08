"""Búsqueda (?q=), filtros y orden (?orden=) en los listados con páginas."""

from tests.fixtures_ventas import API, vender, venta_mockup
from tests.test_compras import comprar, harina  # noqa: F401  (fixture)
from tests.test_gastos import categorias, gasto  # noqa: F401  (fixture)


def lista(cliente, headers, ruta, **params):
    r = cliente.get(f"{API}{ruta}", headers=headers, params=params)
    assert r.status_code == 200, r.text
    return r.json()["items"]


# --- Ventas ---------------------------------------------------------------------------------


def test_ventas_busca_por_numero(cliente, admin, carta, metodos, caja_abierta):
    vender(cliente, admin, venta_mockup(carta, metodos))
    segunda = vender(cliente, admin, venta_mockup(carta, metodos)).json()
    items = lista(cliente, admin, "/ventas", q=str(segunda["numero"]))
    assert [v["numero"] for v in items] == [segunda["numero"]]


def test_ventas_ordena_por_numero(cliente, admin, carta, metodos, caja_abierta):
    a = vender(cliente, admin, venta_mockup(carta, metodos)).json()
    b = vender(cliente, admin, venta_mockup(carta, metodos)).json()
    assert [v["numero"] for v in lista(cliente, admin, "/ventas", orden="numero")] == [
        a["numero"],
        b["numero"],
    ]
    assert [v["numero"] for v in lista(cliente, admin, "/ventas")] == [b["numero"], a["numero"]]


def test_ventas_orden_invalido_422(cliente, admin):
    r = cliente.get(f"{API}/ventas", headers=admin, params={"orden": "clave"})
    assert r.status_code == 422


# --- Compras --------------------------------------------------------------------------------


def proveedor(cliente, admin, nombre):
    return cliente.post(f"{API}/proveedores", headers=admin, json={"nombre": nombre}).json()


def test_compras_busca_por_proveedor_sin_tildes(cliente, admin, harina):  # noqa: F811
    comprar(cliente, admin, harina, proveedor=proveedor(cliente, admin, "Molinos Andinos"))
    comprar(cliente, admin, harina, proveedor=proveedor(cliente, admin, "Lácteos del Valle"))
    items = lista(cliente, admin, "/compras", q="lacteos")
    assert [c["proveedor"] for c in items] == ["Lácteos del Valle"]


def test_compras_ordena_por_total(cliente, admin, harina):  # noqa: F811
    comprar(cliente, admin, harina, costo=90000)
    comprar(cliente, admin, harina, costo=150000)
    assert [c["total"] for c in lista(cliente, admin, "/compras", orden="-total")] == [
        150000,
        90000,
    ]


def test_compras_ordena_por_fecha_limite_con_nulos_al_final(cliente, admin, harina):  # noqa: F811
    sin = comprar(cliente, admin, harina, costo=1000).json()
    con = cliente.post(
        f"{API}/compras",
        headers=admin,
        json={
            "estado_pago": "por_pagar",
            "fecha_limite_pago": "2099-01-01",
            "items": [
                {
                    "insumo_id": harina["id"],
                    "presentacion_id": harina["presentaciones"][0]["id"],
                    "cantidad": "1",
                    "costo_total": 2000,
                }
            ],
        },
    ).json()
    for orden in ("fecha_limite", "-fecha_limite"):
        ids = [c["id"] for c in lista(cliente, admin, "/compras", orden=orden)]
        assert ids == [con["id"], sin["id"]]


def test_compras_filtra_anuladas(cliente, admin, harina):  # noqa: F811
    viva = comprar(cliente, admin, harina).json()
    anulada = comprar(cliente, admin, harina).json()
    r = cliente.post(
        f"{API}/compras/{anulada['id']}/anular", headers=admin, json={"motivo": "Error"}
    )
    assert r.status_code == 200, r.text
    assert [c["id"] for c in lista(cliente, admin, "/compras", anulada="false")] == [viva["id"]]
    assert [c["id"] for c in lista(cliente, admin, "/compras", anulada="true")] == [anulada["id"]]


def test_compras_orden_invalido_422(cliente, admin):
    r = cliente.get(f"{API}/compras", headers=admin, params={"orden": "saldo"})
    assert r.status_code == 422


# --- Gastos ---------------------------------------------------------------------------------


def test_gastos_busca_por_descripcion_o_categoria(cliente, admin, categorias, metodos):  # noqa: F811
    gasto(cliente, admin, categorias["Papelería"], metodos["Nequi"], 8000, fuente="banco")
    gasto(
        cliente,
        admin,
        categorias["Arriendo del local"],
        metodos["Nequi"],
        900000,
        fuente="banco",
        descripcion="Arriendo de diciembre",
    )
    assert [g["monto"] for g in lista(cliente, admin, "/gastos", q="papeleria")] == [8000]
    assert [g["monto"] for g in lista(cliente, admin, "/gastos", q="DICIEMBRE")] == [900000]


def test_gastos_ordena_por_monto(cliente, admin, categorias, metodos):  # noqa: F811
    for monto in (5000, 20000, 12000):
        gasto(cliente, admin, categorias["Papelería"], metodos["Nequi"], monto, fuente="banco")
    assert [g["monto"] for g in lista(cliente, admin, "/gastos", orden="monto")] == [
        5000,
        12000,
        20000,
    ]


def test_gastos_orden_invalido_422(cliente, admin):
    r = cliente.get(f"{API}/gastos", headers=admin, params={"orden": "clave"})
    assert r.status_code == 422

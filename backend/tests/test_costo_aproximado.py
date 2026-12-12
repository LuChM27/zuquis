"""Costo aproximado en productos y adiciones (spec 2026-12-12, §2): solo cambia la cifra que
entra a costo y utilidad, nunca qué insumos salen del inventario."""

from decimal import Decimal as D

from tests.fixtures_ventas import API, post, stock, vender

BASE = "Base malteada venta"


def _editar(cliente, admin, ruta, datos):
    r = cliente.patch(f"{API}{ruta}", headers=admin, json=datos)
    assert r.status_code == 200, r.text
    return r.json()


def _vender(cliente, admin, metodos, producto_id, cantidad="2", modificadores=(), monto=None):
    r = vender(
        cliente,
        admin,
        {
            "tipo_servicio": "local",
            "items": [
                {
                    "producto_id": producto_id,
                    "cantidad": cantidad,
                    "modificador_ids": list(modificadores),
                }
            ],
            "pagos": [{"metodo_pago_id": metodos["Efectivo"], "monto": monto or 20000}],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["items"][0]


def _sin_receta(cliente, admin, nombre, tipo="preparado", **extra):
    cat = cliente.get(f"{API}/categorias", headers=admin).json()[0]["id"]
    datos = {"categoria_id": cat, "nombre": nombre, "tipo": tipo, "precio": 10000} | extra
    return post(cliente, admin, "/productos", datos)


def test_aproximado_elegido_gana_aunque_haya_receta(
    cliente, admin, db, carta, metodos, caja_abierta
):
    malteada = carta["malteada"]["id"]
    _editar(
        cliente,
        admin,
        f"/productos/{malteada}",
        {"costo_aproximado": 3000, "usar_costo": "aproximado"},
    )
    antes = stock(db, "insumo", carta["insumos"][BASE])
    item = _vender(cliente, admin, metodos, malteada, monto=32000)
    assert item["costo_total"] == 6000
    # El inventario sale igual: 1 base por malteada.
    assert stock(db, "insumo", carta["insumos"][BASE]) == antes - D(2)


def test_receta_con_costo_se_usa_por_defecto(cliente, admin, carta, metodos, caja_abierta):
    malteada = carta["malteada"]["id"]
    salida = _editar(cliente, admin, f"/productos/{malteada}", {"costo_aproximado": 3000})
    assert (salida["costo_aproximado"], salida["usar_costo"]) == (3000, "receta")
    # Receta: 1 base a $3.000 + 300 ml de leche a $4 = $4.200 por malteada.
    assert _vender(cliente, admin, metodos, malteada, monto=32000)["costo_total"] == 8400


def test_sin_receta_usa_aproximado(cliente, admin, metodos, caja_abierta):
    p = _sin_receta(cliente, admin, "Galleta casera", costo_aproximado=3000)
    assert _vender(cliente, admin, metodos, p["id"])["costo_total"] == 6000


def test_sin_nada_cuesta_cero(cliente, admin, metodos, caja_abierta):
    p = _sin_receta(cliente, admin, "Galleta sin costo")
    assert _vender(cliente, admin, metodos, p["id"])["costo_total"] == 0


def test_adicion_aproximada(cliente, admin, carta, metodos, caja_abierta):
    chispas = post(
        cliente,
        admin,
        "/modificadores",
        {"nombre": "Chispas", "precio": 1000, "costo_aproximado": 500},
    )
    malteada = carta["malteada"]["id"]
    _editar(
        cliente,
        admin,
        f"/productos/{malteada}",
        {"modificador_ids": [carta["helado"]["id"], chispas["id"]]},
    )
    item = _vender(cliente, admin, metodos, malteada, modificadores=[chispas["id"]], monto=34000)
    assert [m["costo_total"] for m in item["modificadores"]] == [1000]


def test_adicion_con_receta_y_aproximado_elegido(cliente, admin, carta, metodos, caja_abierta):
    helado = carta["helado"]["id"]
    _editar(
        cliente,
        admin,
        f"/modificadores/{helado}",
        {"costo_aproximado": 700, "usar_costo": "aproximado"},
    )
    item = _vender(
        cliente, admin, metodos, carta["malteada"]["id"], modificadores=[helado], monto=42000
    )
    assert [m["costo_total"] for m in item["modificadores"]] == [1400]


def test_lote_sin_historial_usa_aproximado(cliente, admin, metodos, caja_abierta):
    r = cliente.patch(
        f"{API}/configuracion", headers=admin, json={"permitir_venta_sin_stock": True}
    )
    assert r.status_code == 200, r.text
    p = _sin_receta(cliente, admin, "Empanada nueva", tipo="lote", costo_aproximado=1200)
    assert _vender(cliente, admin, metodos, p["id"])["costo_total"] == 2400


def test_aproximado_requiere_monto(cliente, admin, carta):
    malteada = carta["malteada"]["id"]
    r = cliente.patch(
        f"{API}/productos/{malteada}", headers=admin, json={"usar_costo": "aproximado"}
    )
    assert r.status_code == 422, r.text
    assert r.json()["codigo"] == "SIN_COSTO_APROXIMADO"
    _editar(
        cliente,
        admin,
        f"/productos/{malteada}",
        {"costo_aproximado": 3000, "usar_costo": "aproximado"},
    )
    # Borrar el monto mientras está elegido «aproximado» tampoco se puede.
    r = cliente.patch(f"{API}/productos/{malteada}", headers=admin, json={"costo_aproximado": None})
    assert r.status_code == 422, r.text


def test_adicion_aproximado_requiere_monto(cliente, admin, carta):
    r = cliente.patch(
        f"{API}/modificadores/{carta['helado']['id']}",
        headers=admin,
        json={"usar_costo": "aproximado"},
    )
    assert r.status_code == 422, r.text
    assert r.json()["codigo"] == "SIN_COSTO_APROXIMADO"


def test_ficha_de_costo_dice_cual_se_usa(cliente, admin, carta):
    malteada = carta["malteada"]["id"]
    costo = cliente.get(f"{API}/productos/{malteada}/costo", headers=admin).json()
    assert costo["costo_usado"] == "receta"
    _editar(
        cliente,
        admin,
        f"/productos/{malteada}",
        {"costo_aproximado": 3000, "usar_costo": "aproximado"},
    )
    costo = cliente.get(f"{API}/productos/{malteada}/costo", headers=admin).json()
    assert costo["costo_usado"] == "aproximado"
    assert costo["costo_por_unidad"] == 3000
    assert costo["margen"] == 16000 - 3000


def test_la_caja_no_ve_los_costos_de_la_carta(cliente, admin, carta, crear_usuario, login):
    malteada = carta["malteada"]["id"]
    _editar(cliente, admin, f"/productos/{malteada}", {"costo_aproximado": 3000})
    _editar(cliente, admin, f"/modificadores/{carta['helado']['id']}", {"costo_aproximado": 700})
    cajero = login(crear_usuario("cajero"))
    productos = cliente.get(f"{API}/productos", headers=cajero).json()
    fila = next(p for p in productos if p["id"] == malteada)
    assert (fila["costo_aproximado"], fila["usar_costo"]) == (None, None)
    assert all(m["costo_aproximado"] is None for m in fila["modificadores"])
    adiciones = cliente.get(f"{API}/modificadores", headers=cajero).json()
    assert all(a["costo_aproximado"] is None for a in adiciones)
    # Quien edita la carta sí los ve.
    fila = next(
        p for p in cliente.get(f"{API}/productos", headers=admin).json() if p["id"] == malteada
    )
    assert fila["costo_aproximado"] == 3000

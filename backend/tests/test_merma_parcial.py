"""Al quitar de un pedido, cancelarlo o anular una venta, cada insumo se reparte entre merma y
lo que vuelve al inventario (spec 2026-12-12, §1b)."""

import uuid
from decimal import Decimal as D

from sqlalchemy import select

from app.modules.inventario.models import Merma
from tests.fixtures_pedidos import tomar
from tests.fixtures_ventas import API, stock, vender

BASE = "Base malteada venta"
LECHE = "Leche venta"


def _stock(db, carta, nombre):
    db.expire_all()
    return stock(db, "insumo", carta["insumos"][nombre])


def _merma(carta, nombre, cantidad):
    return [{"tipo_item": "insumo", "item_id": carta["insumos"][nombre], "cantidad": cantidad}]


def _mermas(db):
    db.expire_all()
    return [(m.item_id, m.cantidad, m.motivo) for m in db.scalars(select(Merma)).all()]


def _pedido(cliente, admin, carta, lineas=1):
    items = [{"producto_id": carta["malteada"]["id"], "cantidad": "2"} for _ in range(lineas)]
    items.append({"producto_id": carta["soda"]["id"], "cantidad": "1"})
    r = tomar(cliente, admin, items)
    assert r.status_code == 201, r.text
    return r.json()


def test_quitar_item_merma_parcial(cliente, admin, db, carta):
    pedido = _pedido(cliente, admin, carta)
    base, leche = _stock(db, carta, BASE), _stock(db, carta, LECHE)
    item = pedido["items"][0]
    r = cliente.post(
        f"{API}/pedidos/{pedido['id']}/items/{item['id']}/quitar",
        headers=admin,
        json={"motivo": "Se cayó una", "merma": _merma(carta, BASE, "1")},
    )
    assert r.status_code == 200, r.text
    assert _stock(db, carta, BASE) == base + D(1)
    assert _stock(db, carta, LECHE) == leche + D(600)
    assert _mermas(db) == [(uuid.UUID(carta["insumos"][BASE]), D(1), "pedido_cancelado")]


def test_cancelar_pedido_merma_parcial_suma_items(cliente, admin, db, carta):
    pedido = _pedido(cliente, admin, carta, lineas=2)
    base = _stock(db, carta, BASE)
    r = cliente.post(
        f"{API}/pedidos/{pedido['id']}/cancelar",
        headers=admin,
        json={"motivo": "Se fueron", "merma": _merma(carta, BASE, "3")},
    )
    assert r.status_code == 200, r.text
    # Salieron 4 bases entre las dos líneas: 3 son merma y 1 vuelve.
    assert _stock(db, carta, BASE) == base + D(1)
    assert (uuid.UUID(carta["insumos"][BASE]), D(3), "pedido_cancelado") in _mermas(db)


def test_quitar_con_destino_sigue_como_hoy(cliente, admin, db, carta):
    pedido = _pedido(cliente, admin, carta)
    base = _stock(db, carta, BASE)
    item = pedido["items"][0]
    r = cliente.post(
        f"{API}/pedidos/{pedido['id']}/items/{item['id']}/quitar",
        headers=admin,
        json={"motivo": "Se equivocó", "destino": "inventario"},
    )
    assert r.status_code == 200, r.text
    assert _stock(db, carta, BASE) == base + D(2)
    assert _mermas(db) == []


def test_quitar_sin_destino_ni_merma(cliente, admin, carta):
    pedido = _pedido(cliente, admin, carta)
    item = pedido["items"][0]
    r = cliente.post(
        f"{API}/pedidos/{pedido['id']}/items/{item['id']}/quitar",
        headers=admin,
        json={"motivo": "Se equivocó"},
    )
    assert r.status_code == 422


def test_consumo_del_pedido_y_de_un_item(cliente, admin, carta):
    pedido = _pedido(cliente, admin, carta)
    item = pedido["items"][0]
    r = cliente.get(f"{API}/pedidos/{pedido['id']}/items/{item['id']}/consumo", headers=admin)
    assert r.status_code == 200, r.text
    assert {f["nombre"]: D(f["cantidad"]) for f in r.json()} == {BASE: D(2), LECHE: D(600)}
    r = cliente.get(f"{API}/pedidos/{pedido['id']}/consumo", headers=admin)
    assert {f["nombre"] for f in r.json()} == {BASE, LECHE, "Jarabe venta"}


def _venta(cliente, admin, carta, metodos):
    r = vender(
        cliente,
        admin,
        {
            "tipo_servicio": "local",
            "items": [{"producto_id": carta["malteada"]["id"], "cantidad": "2"}],
            "pagos": [{"metodo_pago_id": metodos["Efectivo"], "monto": 32000}],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _anular(cliente, admin, venta, **extra):
    return cliente.post(
        f"{API}/ventas/{venta['id']}/anular",
        headers=admin | {"Idempotency-Key": str(uuid.uuid4())},
        json={"motivo": "Se arrepintió"} | extra,
    )


def test_anular_venta_merma_parcial(cliente, admin, db, carta, caja_abierta, metodos):
    venta = _venta(cliente, admin, carta, metodos)
    base, leche = _stock(db, carta, BASE), _stock(db, carta, LECHE)
    r = _anular(cliente, admin, venta, merma=_merma(carta, BASE, "1"))
    assert r.status_code == 200, r.text
    assert _stock(db, carta, BASE) == base + D(1)
    assert _stock(db, carta, LECHE) == leche + D(600)
    assert _mermas(db) == [(uuid.UUID(carta["insumos"][BASE]), D(1), "venta_anulada")]


def test_anular_venta_sin_merma_devuelve_todo(cliente, admin, db, carta, caja_abierta, metodos):
    venta = _venta(cliente, admin, carta, metodos)
    base = _stock(db, carta, BASE)
    assert _anular(cliente, admin, venta).status_code == 200
    assert _stock(db, carta, BASE) == base + D(2)
    assert _mermas(db) == []


def test_consumo_de_la_venta(cliente, admin, carta, caja_abierta, metodos):
    venta = _venta(cliente, admin, carta, metodos)
    r = cliente.get(f"{API}/ventas/{venta['id']}/consumo", headers=admin)
    assert r.status_code == 200, r.text
    assert {f["nombre"]: D(f["cantidad"]) for f in r.json()} == {BASE: D(2), LECHE: D(600)}

"""Encargos: los insumos salen al pasar a «En producción»; al cancelar después, cada insumo se
reparte entre merma y lo que vuelve al inventario (spec 2026-12-12, §1 y §1b)."""

import uuid
from decimal import Decimal as D

from sqlalchemy import select

from app.modules.encargos.models import EncargoItem
from app.modules.inventario.models import FaltanteInventario, Merma
from tests.fixtures_encargos import cancelar, crear_encargo, entregar, estado
from tests.fixtures_ventas import API, post, stock

BASE = "Base malteada venta"
LECHE = "Leche venta"


def _encargo(cliente, admin, cliente_a, carta, cantidad="2"):
    r = crear_encargo(
        cliente,
        admin,
        {
            "cliente_id": cliente_a["id"],
            "descripcion": "Malteadas para la oficina",
            "fecha_entrega": "2026-10-16T17:00:00-05:00",
            "items": [
                {
                    "producto_id": carta["malteada"]["id"],
                    "cantidad": cantidad,
                    "decoracion": "Chispas",
                    "decoracion_precio": 2000,
                },
                {"descripcion": "Tarjeta escrita a mano", "cantidad": "1", "precio": 1000},
            ],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _a_produccion(cliente, admin, encargo):
    r = estado(cliente, admin, encargo, "en_produccion")
    assert r.status_code == 200, r.text
    return r.json()


def _insumo(carta, nombre):
    return uuid.UUID(carta["insumos"][nombre])


def _stock(db, carta, nombre):
    return stock(db, "insumo", carta["insumos"][nombre])


def _items(db, encargo):
    db.expire_all()
    return db.scalars(
        select(EncargoItem)
        .where(EncargoItem.encargo_id == uuid.UUID(encargo["id"]))
        .order_by(EncargoItem.orden)
    ).all()


def test_pasar_a_produccion_descuenta_y_guarda_costo(
    cliente, admin, db, cliente_a, carta, caja_abierta
):
    encargo = _encargo(cliente, admin, cliente_a, carta)
    base_antes = _stock(db, carta, BASE)
    leche_antes = _stock(db, carta, LECHE)
    _a_produccion(cliente, admin, encargo)
    db.expire_all()
    assert _stock(db, carta, BASE) == base_antes - D(2)
    assert _stock(db, carta, LECHE) == leche_antes - D(600)
    con_producto, sin_producto = _items(db, encargo)
    assert con_producto.costo_total == 2 * (3000 + 300 * 4)
    assert sin_producto.costo_total is None


def test_entregar_no_descuenta_otra_vez(
    cliente, admin, db, cliente_a, carta, caja_abierta, metodos
):
    encargo = _encargo(cliente, admin, cliente_a, carta)
    _a_produccion(cliente, admin, encargo)
    assert estado(cliente, admin, encargo, "listo").status_code == 200
    db.expire_all()
    base_tras_produccion = _stock(db, carta, BASE)
    total = 2 * 16000 + 2000 + 1000
    r = entregar(cliente, admin, encargo, [{"metodo_pago_id": metodos["Efectivo"], "monto": total}])
    assert r.status_code == 200, r.text
    db.expire_all()
    assert _stock(db, carta, BASE) == base_tras_produccion
    venta = cliente.get(f"{API}/ventas/{r.json()['venta_id']}", headers=admin).json()
    assert venta["costo_total"] == 2 * (3000 + 300 * 4)


def test_cancelar_en_produccion_deja_merma(cliente, admin, db, cliente_a, carta, caja_abierta):
    encargo = _encargo(cliente, admin, cliente_a, carta)
    _a_produccion(cliente, admin, encargo)
    db.expire_all()
    base_tras_produccion = _stock(db, carta, BASE)
    r = cancelar(cliente, admin, encargo)
    assert r.status_code == 200, r.text
    db.expire_all()
    assert _stock(db, carta, BASE) == base_tras_produccion
    mermas = {m.item_id: m for m in db.scalars(select(Merma)).all()}
    assert mermas[_insumo(carta, BASE)].cantidad == D(2)
    assert mermas[_insumo(carta, BASE)].costo_total == 6000
    assert mermas[_insumo(carta, BASE)].motivo == "encargo_cancelado"
    assert mermas[_insumo(carta, LECHE)].cantidad == D(600)


def test_cancelar_en_produccion_merma_parcial(cliente, admin, db, cliente_a, carta, caja_abierta):
    encargo = _encargo(cliente, admin, cliente_a, carta)
    _a_produccion(cliente, admin, encargo)
    db.expire_all()
    base_tras_produccion = _stock(db, carta, BASE)
    leche_tras_produccion = _stock(db, carta, LECHE)
    merma = [{"tipo_item": "insumo", "item_id": carta["insumos"][BASE], "cantidad": "1"}]
    r = cancelar(cliente, admin, encargo, {"merma": merma})
    assert r.status_code == 200, r.text
    db.expire_all()
    # De la base salieron 2: 1 es merma y 1 vuelve. La leche no está en la lista: vuelve toda.
    assert _stock(db, carta, BASE) == base_tras_produccion + D(1)
    assert _stock(db, carta, LECHE) == leche_tras_produccion + D(600)
    mermas = db.scalars(select(Merma)).all()
    assert [(m.item_id, m.cantidad, m.costo_total) for m in mermas] == [
        (_insumo(carta, BASE), D(1), 3000)
    ]


def test_merma_mayor_que_lo_salido(cliente, admin, db, cliente_a, carta, caja_abierta):
    encargo = _encargo(cliente, admin, cliente_a, carta)
    _a_produccion(cliente, admin, encargo)
    merma = [{"tipo_item": "insumo", "item_id": carta["insumos"][BASE], "cantidad": "3"}]
    r = cancelar(cliente, admin, encargo, {"merma": merma})
    assert r.status_code == 422
    assert r.json()["codigo"] == "MERMA_INVALIDA"


def test_consumo_del_encargo(cliente, admin, cliente_a, carta, caja_abierta):
    encargo = _encargo(cliente, admin, cliente_a, carta)
    _a_produccion(cliente, admin, encargo)
    r = cliente.get(f"{API}/encargos/{encargo['id']}/consumo", headers=admin)
    assert r.status_code == 200, r.text
    filas = {f["nombre"]: f for f in r.json()}
    assert D(filas[BASE]["cantidad"]) == D(2)
    assert filas[BASE]["unidad"] == "und"
    assert filas[BASE]["costo_total"] == 6000
    assert D(filas[LECHE]["cantidad"]) == D(600)


def test_cancelar_en_produccion_con_faltante(cliente, admin, db, cliente_a, caja_abierta):
    r = cliente.patch(
        f"{API}/configuracion", headers=admin, json={"permitir_venta_sin_stock": True}
    )
    assert r.status_code == 200, r.text
    cat = cliente.get(f"{API}/categorias", headers=admin).json()[0]["id"]
    harina = post(cliente, admin, "/insumos", {"nombre": "Harina sin stock", "unidad_base": "g"})
    torta = post(
        cliente,
        admin,
        "/productos",
        {"categoria_id": cat, "nombre": "Torta sin stock", "tipo": "preparado", "precio": 50000},
    )
    r = cliente.put(
        f"{API}/productos/{torta['id']}/receta",
        headers=admin,
        json={"rendimiento": "1", "items": [{"insumo_id": harina["id"], "cantidad": "500"}]},
    )
    assert r.status_code == 200, r.text
    r = crear_encargo(
        cliente,
        admin,
        {
            "cliente_id": cliente_a["id"],
            "descripcion": "Torta",
            "fecha_entrega": "2026-10-16T17:00:00-05:00",
            "items": [{"producto_id": torta["id"], "cantidad": "1"}],
        },
    )
    encargo = r.json()
    _a_produccion(cliente, admin, encargo)
    assert cancelar(cliente, admin, encargo).status_code == 200
    db.expire_all()
    merma = db.scalars(select(Merma)).one()
    assert merma.cantidad == D(500)
    faltante = db.scalars(select(FaltanteInventario)).one()
    assert faltante.estado == "abierto"


def test_encargo_antiguo_consume_al_entregar(
    cliente, admin, db, cliente_a, carta, caja_abierta, metodos
):
    """Encargos que ya estaban en producción antes de esta versión: nada salió todavía."""
    encargo = _encargo(cliente, admin, cliente_a, carta, cantidad="1")
    from app.modules.encargos.models import Encargo

    e = db.get(Encargo, uuid.UUID(encargo["id"]))
    e.estado = "listo"
    db.commit()
    base_antes = _stock(db, carta, BASE)
    total = 16000 + 2000 + 1000
    r = entregar(cliente, admin, encargo, [{"metodo_pago_id": metodos["Efectivo"], "monto": total}])
    assert r.status_code == 200, r.text
    db.expire_all()
    assert _stock(db, carta, BASE) == base_antes - D(1)


def test_pendiente_cancelado_no_deja_merma(cliente, admin, db, cliente_a, carta, caja_abierta):
    encargo = _encargo(cliente, admin, cliente_a, carta)
    assert cancelar(cliente, admin, encargo).status_code == 200
    db.expire_all()
    assert db.scalars(select(Merma)).all() == []

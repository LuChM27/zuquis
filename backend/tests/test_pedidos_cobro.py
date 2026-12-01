"""Cobrar un pedido (#64): se vuelve una venta normal sin volver a descontar inventario."""

import uuid
from decimal import Decimal as D

import pytest
from sqlalchemy import event, select

from app.modules.ventas.models import Venta
from tests.conftest import CLAVE, rol_base
from tests.fixtures_pedidos import items_mesa, tomar
from tests.fixtures_ventas import API, stock

TOTAL_MESA = 16000 + 5000 + 9000
# Base de malteada 3.000 + 300 ml de leche a $4 + 80 g de helado a $20 + 2 pasteles a $675.
COSTO_MESA = 3000 + 1200 + 1600 + 1350


def cobrar(cliente, headers, pedido_id, monto, clave=None, **extra):
    return cliente.post(
        f"{API}/pedidos/{pedido_id}/cobrar",
        headers=headers | {"Idempotency-Key": clave or str(uuid.uuid4())},
        json={"pagos": [{"metodo_pago_id": extra.pop("metodo"), "monto": monto}]} | extra,
    )


@pytest.mark.usefixtures("caja_abierta")
def test_cobrar_crea_venta_sin_volver_a_consumir(cliente, admin, db, carta, metodos):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    assert stock(db, "producto", carta["pastel"]["id"]) == D(10)
    r = cobrar(cliente, admin, p["id"], TOTAL_MESA + 2000, metodo=metodos["Efectivo"], propina=2000)
    assert r.status_code == 201, r.text
    venta = r.json()
    assert (venta["total"], venta["propina"], venta["costo_total"]) == (
        TOTAL_MESA,
        2000,
        COSTO_MESA,
    )
    assert venta["items"][0]["modificadores"][0]["nombre"] == "Bola de helado"
    assert stock(db, "producto", carta["pastel"]["id"]) == D(10)
    pedido = cliente.get(f"{API}/pedidos/{p['id']}", headers=admin).json()
    assert (pedido["estado"], pedido["venta_id"]) == ("cobrado", venta["id"])
    resumen = cliente.get(f"{API}/ventas/resumen", headers=admin).json()
    assert (resumen["ventas"], resumen["total"]) == (1, TOTAL_MESA)


def test_cobrar_sin_caja_409(cliente, admin, carta, metodos):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    r = cobrar(cliente, admin, p["id"], TOTAL_MESA, metodo=metodos["Efectivo"])
    assert (r.status_code, r.json()["codigo"]) == (409, "CAJA_CERRADA")


@pytest.mark.usefixtures("caja_abierta")
def test_doble_cobro_una_sola_venta(cliente, admin, crear_usuario, login, db, carta, metodos):
    """El mesero y la caja tocan Cobrar: el segundo recibe que ya se cobró."""
    p = tomar(cliente, admin, items_mesa(carta)).json()
    caja = login(crear_usuario("cajero"))
    assert (
        cobrar(cliente, admin, p["id"], TOTAL_MESA, metodo=metodos["Efectivo"]).status_code == 201
    )
    r = cobrar(cliente, caja, p["id"], TOTAL_MESA, metodo=metodos["Efectivo"])
    assert (r.status_code, r.json()["codigo"]) == (409, "PEDIDO_NO_ABIERTO")
    assert len(db.scalars(select(Venta)).all()) == 1


@pytest.mark.usefixtures("caja_abierta")
def test_cobrar_bloquea_el_pedido(cliente, admin, db, carta, metodos):
    """Dos cobros a la vez se ordenan con el bloqueo de la fila del pedido (SELECT … FOR UPDATE)."""
    p = tomar(cliente, admin, items_mesa(carta)).json()
    consultas = []

    def anotar(_conn, _cursor, sql, *_):
        consultas.append(sql)

    event.listen(db.get_bind(), "before_cursor_execute", anotar)
    try:
        cobrar(cliente, admin, p["id"], TOTAL_MESA, metodo=metodos["Efectivo"])
    finally:
        event.remove(db.get_bind(), "before_cursor_execute", anotar)
    assert any("FROM pedidos" in q and "FOR UPDATE" in q for q in consultas)


@pytest.fixture
def cajero(cliente, admin, crear_usuario, login, db):
    rol = rol_base(db, "cajero")
    cliente.patch(
        f"{API}/configuracion", headers=admin, json={"tope_descuento_por_rol": {str(rol.id): "10"}}
    )
    headers = login(crear_usuario("cajero"))
    cliente.post(f"{API}/caja/abrir", headers=headers, json={"base_inicial": 0})
    return headers


def test_descuento_de_item_sobre_tope_pide_autorizacion(
    cliente, cajero, crear_usuario, carta, metodos
):
    item = {
        "producto_id": carta["malteada"]["id"],
        "cantidad": "1",
        "descuento": {"tipo": "porcentaje", "valor": "50", "motivo": "Cumpleaños"},
    }
    p = tomar(cliente, cajero, [item]).json()
    r = cobrar(cliente, cajero, p["id"], 8000, metodo=metodos["Efectivo"])
    assert (r.status_code, r.json()["codigo"]) == (403, "DESCUENTO_REQUIERE_AUTORIZACION")
    jefe = crear_usuario("admin", email=f"jefe-{uuid.uuid4().hex[:6]}@zuquis.test")
    r = cobrar(
        cliente,
        cajero,
        p["id"],
        8000,
        metodo=metodos["Efectivo"],
        autorizacion={"email": jefe.email, "clave": CLAVE},
    )
    assert r.status_code == 201, r.text
    assert (r.json()["descuento_total"], r.json()["descuento_motivo"]) == (8000, "Cumpleaños")


@pytest.mark.usefixtures("caja_abierta")
def test_anular_venta_reabre_pedido_sin_devolver_inventario(cliente, admin, db, carta, metodos):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    venta = cobrar(cliente, admin, p["id"], TOTAL_MESA, metodo=metodos["Nequi"]).json()
    r = cliente.post(
        f"{API}/ventas/{venta['id']}/anular", headers=admin, json={"motivo": "Cobro equivocado"}
    )
    assert r.status_code == 200, r.text
    assert stock(db, "producto", carta["pastel"]["id"]) == D(10)
    pedido = cliente.get(f"{API}/pedidos/{p['id']}", headers=admin).json()
    assert (pedido["estado"], pedido["venta_id"]) == ("abierto", None)
    otra = cobrar(cliente, admin, p["id"], TOTAL_MESA, metodo=metodos["Efectivo"])
    assert otra.status_code == 201, otra.text
    assert otra.json()["costo_total"] == COSTO_MESA


@pytest.mark.usefixtures("caja_abierta")
def test_mesero_cobra(cliente, crear_usuario, login, carta, metodos):
    mesero = login(crear_usuario("mesero"))
    p = tomar(cliente, mesero, items_mesa(carta))
    assert p.status_code == 201, p.text
    r = cobrar(cliente, mesero, p.json()["id"], TOTAL_MESA, metodo=metodos["Efectivo"])
    assert r.status_code == 201, r.text


@pytest.mark.usefixtures("caja_abierta")
def test_reabrir_al_anular_queda_en_auditoria(cliente, admin, db, carta, metodos):
    from app.modules.auditoria.models import Auditoria

    p = tomar(cliente, admin, items_mesa(carta)).json()
    venta = cobrar(cliente, admin, p["id"], TOTAL_MESA, metodo=metodos["Efectivo"]).json()
    cliente.post(f"{API}/ventas/{venta['id']}/anular", headers=admin, json={"motivo": "Error"})
    registro = db.scalar(
        select(Auditoria).where(
            Auditoria.entidad == "pedidos",
            Auditoria.accion == "reabrir",
            Auditoria.entidad_id == p["id"],
        )
    )
    assert registro is not None and registro.antes["venta_id"] == venta["id"]

"""Pedidos abiertos (#64): tomar, agregar, quitar y cancelar, con su inventario."""

from decimal import Decimal as D

import pytest
from sqlalchemy import select

from app.modules.auditoria.models import Auditoria
from app.modules.inventario.models import FaltanteInventario, Merma
from tests.fixtures_pedidos import agregar, items_mesa, quitar, tomar, usuario_con_permisos
from tests.fixtures_ventas import API, stock

pytestmark = pytest.mark.usefixtures("caja_abierta")


def test_crear_pedido_descuenta_inventario_y_no_es_venta(cliente, admin, db, carta):
    antes = cliente.get(f"{API}/ventas/resumen", headers=admin).json()
    r = tomar(cliente, admin, items_mesa(carta))
    assert r.status_code == 201, r.text
    p = r.json()
    assert (p["numero"], p["identificacion"], p["estado"]) == (1, "Mesa 4", "abierto")
    assert p["total"] == 16000 + 5000 + 9000
    assert [(c["numero"], c["estado"]) for c in p["comandas"]] == [(1, "pendiente")]
    assert p["items"][0]["modificadores"][0]["nombre"] == "Bola de helado"
    assert p["items"][0]["nota"] == "Sin crema"
    assert stock(db, "producto", carta["pastel"]["id"]) == D(10)
    assert cliente.get(f"{API}/ventas", headers=admin).json()["total"] == 0
    assert cliente.get(f"{API}/ventas/resumen", headers=admin).json() == antes


def test_agregar_crea_comanda_2_solo_con_lo_nuevo(cliente, admin, carta):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    r = agregar(cliente, admin, p["id"], [{"producto_id": carta["soda"]["id"], "cantidad": "1"}])
    assert r.status_code == 200, r.text
    p = r.json()
    assert [c["numero"] for c in p["comandas"]] == [1, 2]
    assert [i["comanda_numero"] for i in p["items"]] == [1, 1, 2]
    assert p["total"] == 30000 + 12000


def test_quitar_vuelve_al_inventario(cliente, admin, db, carta):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    pastel = p["items"][1]
    r = quitar(cliente, admin, p["id"], pastel["id"], "inventario")
    assert r.status_code == 200, r.text
    item = r.json()["items"][1]
    assert (item["estado"], item["quitado_destino"]) == ("quitado", "inventario")
    assert item["quitado_motivo"] == "Se equivocó de producto"
    assert r.json()["total"] == 21000
    assert stock(db, "producto", carta["pastel"]["id"]) == D(12)
    assert db.scalar(
        select(Auditoria).where(Auditoria.entidad == "pedidos", Auditoria.accion == "quitar_item")
    )


def test_quitar_como_merma_registra_costo_sin_mover_stock(cliente, admin, db, carta):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    r = quitar(cliente, admin, p["id"], p["items"][1]["id"], "merma")
    assert r.status_code == 200, r.text
    assert stock(db, "producto", carta["pastel"]["id"]) == D(10)
    merma = db.scalar(select(Merma).where(Merma.motivo == "pedido_cancelado"))
    assert (merma.cantidad, merma.costo_total) == (D(2), 1350)
    assert merma.nota == "Pedido 1 – Mesa 4"


def test_merma_de_lo_vendido_sin_stock(cliente, admin, db, carta):
    cliente.patch(f"{API}/configuracion", headers=admin, json={"permitir_venta_sin_stock": True})
    p = tomar(cliente, admin, [{"producto_id": carta["pastel"]["id"], "cantidad": "13"}]).json()
    agregar(cliente, admin, p["id"], [{"producto_id": carta["soda"]["id"], "cantidad": "1"}])
    pasteles = p["items"][0]["id"]
    r = quitar(cliente, admin, p["id"], pasteles, "merma")
    assert r.status_code == 200, r.text
    merma = db.scalar(select(Merma).where(Merma.item_id == carta["pastel"]["id"]))
    assert (merma.cantidad, merma.costo_total) == (D(13), 13 * 675)
    # El pastel que faltaba sí se usó: el faltante sigue abierto y lo descuenta el próximo lote.
    faltante = db.scalar(select(FaltanteInventario))
    assert faltante.estado == "abierto"


def test_faltante_que_vuelve_al_inventario_se_anula(cliente, admin, db, carta):
    cliente.patch(f"{API}/configuracion", headers=admin, json={"permitir_venta_sin_stock": True})
    p = tomar(cliente, admin, [{"producto_id": carta["pastel"]["id"], "cantidad": "13"}]).json()
    agregar(cliente, admin, p["id"], [{"producto_id": carta["soda"]["id"], "cantidad": "1"}])
    assert quitar(cliente, admin, p["id"], p["items"][0]["id"], "inventario").status_code == 200
    assert db.scalar(select(FaltanteInventario)).estado == "anulado"
    assert stock(db, "producto", carta["pastel"]["id"]) == D(12)


def test_quitar_el_ultimo_es_409(cliente, admin, carta):
    p = tomar(cliente, admin, [{"producto_id": carta["pastel"]["id"], "cantidad": "1"}]).json()
    r = quitar(cliente, admin, p["id"], p["items"][0]["id"], "inventario")
    assert r.status_code == 409
    assert r.json()["codigo"] == "PEDIDO_VACIO"


def test_cancelar_con_destino(cliente, admin, db, carta):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    r = cliente.post(
        f"{API}/pedidos/{p['id']}/cancelar",
        headers=admin,
        json={"motivo": "Se fueron sin pedir", "destino": "inventario"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "cancelado"
    assert all(i["estado"] == "quitado" for i in r.json()["items"])
    assert stock(db, "producto", carta["pastel"]["id"]) == D(12)
    r = agregar(cliente, admin, p["id"], [{"producto_id": carta["soda"]["id"], "cantidad": "1"}])
    assert r.status_code == 409
    assert r.json()["codigo"] == "PEDIDO_NO_ABIERTO"
    abiertos = cliente.get(f"{API}/pedidos?estado=abierto", headers=admin).json()
    assert abiertos == []


def test_otro_mesero_no_quita_sin_ventas_crear(cliente, admin, db, crear_usuario, login, carta):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    solo = login(usuario_con_permisos(db, crear_usuario, cliente, admin, ["pedidos.tomar"]))
    r = quitar(cliente, solo, p["id"], p["items"][1]["id"], "inventario")
    assert r.status_code == 403
    cajero = login(crear_usuario("cajero"))
    assert quitar(cliente, cajero, p["id"], p["items"][1]["id"], "inventario").status_code == 200


def test_quien_lo_tomo_puede_quitar(cliente, admin, db, crear_usuario, login, carta):
    solo = login(usuario_con_permisos(db, crear_usuario, cliente, admin, ["pedidos.tomar"]))
    p = tomar(cliente, solo, items_mesa(carta)).json()
    assert quitar(cliente, solo, p["id"], p["items"][1]["id"], "inventario").status_code == 200


def test_sin_permiso_no_toma_pedidos(cliente, crear_usuario, login, carta):
    contador = login(crear_usuario("contador"))
    assert tomar(cliente, contador, items_mesa(carta)).status_code == 403


def test_idempotencia_crear(cliente, admin, carta):
    a = tomar(cliente, admin, items_mesa(carta), clave="mesa-4")
    b = tomar(cliente, admin, items_mesa(carta), clave="mesa-4")
    assert a.json()["id"] == b.json()["id"]
    assert len(cliente.get(f"{API}/pedidos?estado=abierto", headers=admin).json()) == 1


def test_numero_consecutivo_independiente_de_ventas(cliente, admin, carta, metodos):
    from tests.fixtures_ventas import vender, venta_mockup

    datos = venta_mockup(carta, metodos)
    datos["pagos"] = [{"metodo_pago_id": metodos["Efectivo"], "monto": 48500}]
    assert vender(cliente, admin, datos).status_code == 201
    assert tomar(cliente, admin, items_mesa(carta)).json()["numero"] == 1
    assert tomar(cliente, admin, items_mesa(carta), "Juan").json()["numero"] == 2


def test_identificacion_obligatoria(cliente, admin, carta):
    assert tomar(cliente, admin, items_mesa(carta), identificacion="   ").status_code == 422


def test_listar_sin_estado_trae_los_abiertos(cliente, admin, carta):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    cliente.post(
        f"{API}/pedidos/{p['id']}/cancelar",
        headers=admin,
        json={"motivo": "Se fueron", "destino": "inventario"},
    )
    otro = tomar(cliente, admin, items_mesa(carta), "Juan").json()
    assert [x["id"] for x in cliente.get(f"{API}/pedidos", headers=admin).json()] == [otro["id"]]

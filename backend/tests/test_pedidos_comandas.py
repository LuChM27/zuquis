"""Comandas impresas, tablero de cocina y orden de encargo (#64)."""

import uuid

import pytest
from sqlalchemy import select

from app.modules.impresion.models import TrabajoImpresion
from tests.fixtures_encargos import cliente_a, crear_encargo, torta  # noqa: F401
from tests.fixtures_pedidos import agregar, items_mesa, quitar, tomar
from tests.fixtures_ventas import API
from tests.test_escpos import COMANDOS, SIN_CUCHILLA

pytestmark = pytest.mark.usefixtures("caja_abierta")


def texto(datos: bytes) -> str:
    return COMANDOS.sub("", datos.decode("cp858"))


def trabajos(db, tipo="comanda") -> list[TrabajoImpresion]:
    return db.scalars(
        select(TrabajoImpresion)
        .where(TrabajoImpresion.tipo == tipo)
        .order_by(TrabajoImpresion.creado_en)
    ).all()


def avanzar(cliente, headers, comanda_id, desde=None):
    """Avanza desde el estado que se ve en el tablero (por defecto, el que tiene ahora)."""
    if desde is None:
        tablero = cliente.get(f"{API}/comandas", headers=headers).json()
        desde = next((c["estado"] for c in tablero if c["id"] == comanda_id), "listo")
    return cliente.post(
        f"{API}/comandas/{comanda_id}/avanzar", headers=headers, json={"desde": desde}
    )


def test_crear_pedido_encola_comanda_sin_precios(cliente, admin, db, carta):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    (trabajo,) = trabajos(db)
    assert p["comandas"][0]["trabajo_impresion_id"] == str(trabajo.id)
    assert trabajo.referencia_id == uuid.UUID(p["comandas"][0]["id"])
    t = texto(trabajo.contenido)
    assert "PEDIDO 1" in t and "Mesa 4" in t
    assert "Malteada de brownie" in t and "+ Bola de helado" in t and "Sin crema" in t
    assert "$" not in t
    assert "ADICIÓN" not in t


def test_adicion_marca_ADICION(cliente, admin, db, carta):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    agregar(cliente, admin, p["id"], [{"producto_id": carta["soda"]["id"], "cantidad": "1"}])
    segunda = texto(trabajos(db)[1].contenido)
    assert "ADICIÓN" in segunda and "Soda frutos rojos" in segunda
    assert "Malteada" not in segunda


def test_comanda_sin_cuchilla_no_corta(cliente, admin, db, carta):
    cliente.patch(
        f"{API}/configuracion", headers=admin, json={"impresora": {"cortar_papel": False}}
    )
    tomar(cliente, admin, items_mesa(carta))
    (trabajo,) = trabajos(db)
    assert b"V" not in trabajo.contenido
    assert trabajo.contenido.endswith(SIN_CUCHILLA)


def test_quitar_de_comanda_impresa_imprime_ANULADO(cliente, admin, db, carta):
    """La comanda ya salió en papel: aunque siga pendiente, cocina debe saber que no va."""
    p = tomar(cliente, admin, items_mesa(carta)).json()
    quitar(cliente, admin, p["id"], p["items"][1]["id"], "inventario")
    assert len(trabajos(db)) == 2
    assert "ANULADO" in texto(trabajos(db)[-1].contenido)
    p = agregar(
        cliente, admin, p["id"], [{"producto_id": carta["soda"]["id"], "cantidad": "1"}]
    ).json()
    avanzar(cliente, admin, p["comandas"][1]["id"])
    quitar(cliente, admin, p["id"], p["items"][2]["id"], "merma")
    anulacion = texto(trabajos(db)[-1].contenido)
    assert "ANULADO" in anulacion and "Soda frutos rojos" in anulacion


def test_avanzar_estados_en_orden_y_409_al_final(cliente, admin, carta):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    comanda = p["comandas"][0]["id"]
    estados = [avanzar(cliente, admin, comanda).json()["estado"] for _ in range(3)]
    assert estados == ["preparando", "listo", "entregado"]
    r = avanzar(cliente, admin, comanda)
    assert (r.status_code, r.json()["codigo"]) == (409, "COMANDA_ENTREGADA")


def test_doble_toque_no_salta_estados(cliente, admin, carta):
    """Dos toques (o dos cocineros) sobre "Empezar": el segundo no la pasa a lista."""
    p = tomar(cliente, admin, items_mesa(carta)).json()
    comanda = p["comandas"][0]["id"]
    assert avanzar(cliente, admin, comanda, "pendiente").json()["estado"] == "preparando"
    r = avanzar(cliente, admin, comanda, "pendiente")
    assert (r.status_code, r.json()["codigo"]) == (409, "COMANDA_CAMBIO")
    tablero = cliente.get(f"{API}/comandas", headers=admin).json()
    assert tablero[0]["estado"] == "preparando"


def test_tablero_oculta_entregadas_y_vacias(cliente, admin, carta):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    p = agregar(
        cliente, admin, p["id"], [{"producto_id": carta["soda"]["id"], "cantidad": "1"}]
    ).json()
    otro = tomar(cliente, admin, items_mesa(carta), "Juan").json()
    for _ in range(3):
        avanzar(cliente, admin, otro["comandas"][0]["id"])
    quitar(cliente, admin, p["id"], p["items"][2]["id"], "inventario")
    tablero = cliente.get(f"{API}/comandas", headers=admin).json()
    assert [(c["pedido_numero"], c["numero"]) for c in tablero] == [(1, 1)]
    c = tablero[0]
    assert (c["identificacion"], c["estado"]) == ("Mesa 4", "pendiente")
    assert [i["producto"] for i in c["items"]] == ["Malteada de brownie", "Pastel de pollo"]
    assert c["items"][0]["modificadores"] == ["Bola de helado"]


def test_produccion_avanza_pero_no_toma_pedidos(cliente, admin, crear_usuario, login, carta):
    cocina = login(crear_usuario("produccion"))
    assert tomar(cliente, cocina, items_mesa(carta)).status_code == 403
    p = tomar(cliente, admin, items_mesa(carta)).json()
    assert cliente.get(f"{API}/comandas", headers=cocina).status_code == 200
    assert avanzar(cliente, cocina, p["comandas"][0]["id"]).status_code == 200


def test_reimprimir_comanda_con_la_cola(cliente, admin, db, carta):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    r = cliente.post(
        f"{API}/impresion/trabajos",
        headers=admin | {"Idempotency-Key": str(uuid.uuid4())},
        json={"tipo": "comanda", "referencia_id": p["comandas"][0]["id"]},
    )
    assert r.status_code == 201, r.text
    assert texto(trabajos(db)[-1].contenido) == texto(trabajos(db)[0].contenido)


def test_orden_de_encargo_se_encola(cliente, admin, crear_usuario, login, db, cliente_a):  # noqa: F811
    datos = torta(cliente_a["id"])
    datos["items"][0] |= {"decoracion": "Letrero Feliz cumpleaños Ana", "decoracion_precio": 15000}
    r = crear_encargo(cliente, admin, datos)
    assert r.status_code == 201, r.text
    encargo = r.json()

    def encolar(headers):
        return cliente.post(
            f"{API}/impresion/trabajos",
            headers=headers | {"Idempotency-Key": str(uuid.uuid4())},
            json={"tipo": "orden_encargo", "referencia_id": encargo["id"]},
        )

    assert encolar(admin).status_code == 201
    t = texto(trabajos(db, "orden_encargo")[0].contenido)
    assert f"ORDEN DE ENCARGO {encargo['numero']}" in t
    assert "Entrega: 16/10/2026" in t and "Cliente A" in t
    assert "Feliz cumpleaños Ana" in t
    assert "$" not in t
    assert encolar(login(crear_usuario("produccion"))).status_code == 403


def test_cancelar_imprime_un_solo_ANULADO_con_todo(cliente, admin, db, carta):
    p = tomar(cliente, admin, items_mesa(carta)).json()
    cliente.post(
        f"{API}/pedidos/{p['id']}/cancelar",
        headers=admin,
        json={"motivo": "Se fueron", "destino": "merma"},
    )
    (anulacion,) = trabajos(db)[1:]
    t = texto(anulacion.contenido)
    assert "ANULADO" in t and "Malteada de brownie" in t and "Pastel de pollo" in t

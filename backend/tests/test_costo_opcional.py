"""«Exigir costo al ingresar inventario» (spec 2026-12-12, §3): apagado por defecto, una compra o
un ajuste se guarda sin costo con el último costo del insumo, o $0 si nunca tuvo."""

import uuid
from decimal import Decimal as D

from app.modules.inventario.models import Lote
from tests.test_compras import API, comprar, efectivo  # noqa: F401
from tests.test_mermas_ajustes import ajuste, nuevo_insumo


def _exigir(cliente, admin, valor: bool):
    r = cliente.patch(f"{API}/configuracion", headers=admin, json={"exigir_costo": valor})
    assert r.status_code == 200, r.text


def _harina(cliente, admin, nombre="Harina costo opcional"):
    r = cliente.post(
        f"{API}/insumos",
        headers=admin,
        json={
            "nombre": nombre,
            "unidad_base": "g",
            "presentaciones": [{"nombre": "Bolsa 500 g", "factor": "500"}],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_por_defecto_no_se_exige_costo(cliente, admin):
    assert cliente.get(f"{API}/configuracion", headers=admin).json()["exigir_costo"] is False


def test_compra_sin_costo_usa_ultimo_costo(cliente, admin, db):
    harina = _harina(cliente, admin)
    # Lote previo: 500 g por $5.000 → $10 el gramo.
    assert comprar(cliente, admin, harina, costo=5000).status_code == 201
    r = comprar(cliente, admin, harina, costo=None)
    assert r.status_code == 201, r.text
    compra = r.json()
    # El lote vale lo estimado; lo que se debe o se paga es solo lo que se escribió.
    assert compra["items"][0]["costo_total"] == 5000
    assert compra["total"] == 0
    lote = db.get(Lote, uuid.UUID(compra["items"][0]["lote_id"]))
    assert lote.costo_unitario == D(10)


def test_compra_sin_costo_ni_historial_cuesta_cero(cliente, admin):
    harina = _harina(cliente, admin, "Harina sin historial")
    r = comprar(cliente, admin, harina, costo=None)
    assert r.status_code == 201, r.text
    assert (r.json()["items"][0]["costo_total"], r.json()["total"]) == (0, 0)


def test_exigiendo_costo_la_compra_sin_costo_falla(cliente, admin):
    _exigir(cliente, admin, True)
    harina = _harina(cliente, admin, "Harina exigida")
    r = comprar(cliente, admin, harina, costo=None)
    assert r.status_code == 422, r.text
    assert r.json()["mensaje"] == "Escribe lo que costó."


def test_ajuste_sin_lotes_previos_sin_costo(cliente, admin):
    canela = nuevo_insumo(cliente, admin, "Canela opcional")
    r = ajuste(cliente, admin, canela, "50")
    assert r.status_code == 201, r.text
    assert r.json()["costo_total"] == 0
    _exigir(cliente, admin, True)
    clavo = nuevo_insumo(cliente, admin, "Clavo exigido")
    r = ajuste(cliente, admin, clavo, "50")
    assert (r.status_code, r.json()["codigo"]) == (422, "COSTO_REQUERIDO")


def test_compra_de_contado_sin_costo_no_paga_lo_estimado(cliente, admin, efectivo):  # noqa: F811
    harina = _harina(cliente, admin, "Harina contado")
    assert comprar(cliente, admin, harina, costo=5000).status_code == 201
    r = comprar(cliente, admin, harina, costo=None, estado="contado", metodo=efectivo)
    assert r.status_code == 201, r.text
    compra = r.json()
    assert (compra["total"], compra["pagado"], compra["saldo"]) == (0, 0, 0)


def test_compra_a_credito_en_cero_no_queda_por_pagar(cliente, admin):
    harina = _harina(cliente, admin, "Harina en cero")
    r = comprar(cliente, admin, harina, costo=None)
    assert r.status_code == 201, r.text
    # Nada que pagar: no queda abierta en cuentas por pagar, donde ningún pago la cerraría.
    assert (r.json()["estado_pago"], r.json()["saldo"]) == ("pagada", 0)


def test_ajuste_de_producto_por_lote_sin_lotes_usa_el_aproximado(cliente, admin):
    cat = cliente.get(f"{API}/categorias", headers=admin).json()[0]["id"]
    datos = {"categoria_id": cat, "nombre": "Empanada ajuste", "tipo": "lote", "precio": 3000}
    p = cliente.post(f"{API}/productos", headers=admin, json=datos | {"costo_aproximado": 1500})
    assert p.status_code == 201, p.text
    r = cliente.post(
        f"{API}/ajustes",
        headers=admin,
        json={
            "tipo_item": "producto",
            "item_id": p.json()["id"],
            "cantidad_contada": "20",
            "motivo": "Conteo inicial",
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["costo_total"] == 30000

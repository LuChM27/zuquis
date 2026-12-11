"""«Exigir receta para vender» (configuración `exigir_receta`): apagado, un producto preparado sin
receta se vende sin descontar inventario y con costo $0; prendido, no se vende (RN-06)."""

from sqlalchemy import func, select

from app.modules.inventario.models import MovimientoInventario
from tests.fixtures_ventas import API, post, vender


def _producto_sin_receta(cliente, admin) -> dict:
    cat = cliente.get(f"{API}/categorias", headers=admin).json()[0]["id"]
    datos = {"categoria_id": cat, "nombre": "Parfait", "tipo": "preparado", "precio": 17000}
    return post(cliente, admin, "/productos", datos)


def _venta(producto, metodos) -> dict:
    return {
        "tipo_servicio": "local",
        "items": [{"producto_id": producto["id"], "cantidad": "2"}],
        "pagos": [{"metodo_pago_id": metodos["Efectivo"], "monto": 34000}],
    }


def test_por_defecto_no_se_exige_receta(cliente, admin):
    assert cliente.get(f"{API}/configuracion", headers=admin).json()["exigir_receta"] is False


def test_sin_exigir_receta_se_vende_con_costo_cero_y_sin_tocar_inventario(
    cliente, admin, db, caja_abierta, metodos
):
    producto = _producto_sin_receta(cliente, admin)
    antes = db.scalar(select(func.count()).select_from(MovimientoInventario))
    r = vender(cliente, admin, _venta(producto, metodos))
    assert r.status_code == 201, r.text
    assert r.json()["total"] == 34000
    assert r.json()["costo_total"] == 0
    assert db.scalar(select(func.count()).select_from(MovimientoInventario)) == antes


def test_exigiendo_receta_no_se_vende(cliente, admin, caja_abierta, metodos):
    producto = _producto_sin_receta(cliente, admin)
    r = cliente.patch(f"{API}/configuracion", headers=admin, json={"exigir_receta": True})
    assert r.status_code == 200, r.text
    r = vender(cliente, admin, _venta(producto, metodos))
    assert r.status_code == 422
    assert r.json()["codigo"] == "SIN_RECETA"

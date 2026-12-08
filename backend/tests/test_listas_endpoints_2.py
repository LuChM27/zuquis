"""Búsqueda, filtros y orden en clientes, producción, cierres y movimientos."""

from tests.fixtures_ventas import API
from tests.test_compras import comprar, harina  # noqa: F401  (fixture)
from tests.test_listas_endpoints import lista

# --- Clientes -------------------------------------------------------------------------------


def nuevo_cliente(cliente, admin, nombre, telefono):
    r = cliente.post(
        f"{API}/clientes",
        headers=admin,
        json={"nombre": nombre, "telefono": telefono, "autoriza_datos": True},
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_clientes_busca_sin_tildes_y_ordena(cliente, admin):
    nuevo_cliente(cliente, admin, "Ángela Ruiz", "3001112233")
    nuevo_cliente(cliente, admin, "Bruno Díaz", "3004445566")
    assert [c["nombre"] for c in lista(cliente, admin, "/clientes", q="angela")] == ["Ángela Ruiz"]
    assert [c["nombre"] for c in lista(cliente, admin, "/clientes", orden="-nombre")] == [
        "Bruno Díaz",
        "Ángela Ruiz",
    ]


def test_clientes_estado_inactivos(cliente, admin):
    nuevo_cliente(cliente, admin, "Activa", "3001112233")
    inactiva = nuevo_cliente(cliente, admin, "Inactiva", "3004445566")
    cliente.patch(f"{API}/clientes/{inactiva['id']}", headers=admin, json={"activo": False})
    assert [c["nombre"] for c in lista(cliente, admin, "/clientes", estado="inactivos")] == [
        "Inactiva"
    ]
    assert len(lista(cliente, admin, "/clientes", estado="todos")) == 2


def test_clientes_orden_invalido_422(cliente, admin):
    r = cliente.get(f"{API}/clientes", headers=admin, params={"orden": "telefono"})
    assert r.status_code == 422


# --- Producción, cierres y movimientos ------------------------------------------------------


def test_producciones_orden_invalido_422(cliente, admin):
    r = cliente.get(f"{API}/producciones", headers=admin, params={"orden": "clave"})
    assert r.status_code == 422


def test_producciones_filtra_anuladas(cliente, admin):
    assert lista(cliente, admin, "/producciones", anulada="true") == []


def test_cierres_filtra_por_estado(cliente, admin, caja_abierta):
    assert [s["estado"] for s in lista(cliente, admin, "/caja/sesiones", estado="abierta")] == [
        "abierta"
    ]
    assert lista(cliente, admin, "/caja/sesiones", estado="cerrada") == []
    r = cliente.get(f"{API}/caja/sesiones", headers=admin, params={"orden": "base"})
    assert r.status_code == 422


def test_movimientos_busca_por_insumo(cliente, admin, harina):  # noqa: F811
    comprar(cliente, admin, harina)
    otro = cliente.post(
        f"{API}/insumos",
        headers=admin,
        json={
            "nombre": "Azúcar glas",
            "unidad_base": "g",
            "presentaciones": [{"nombre": "Bolsa", "factor": "1000"}],
        },
    ).json()
    comprar(cliente, admin, otro)
    items = lista(cliente, admin, "/inventario/movimientos", q="azucar")
    assert [m["item_nombre"] for m in items] == ["Azúcar glas"]
    r = cliente.get(f"{API}/inventario/movimientos", headers=admin, params={"orden": "lote"})
    assert r.status_code == 422


def test_clientes_con_el_mismo_nombre_tienen_un_orden_fijo(cliente, admin):
    ids = [nuevo_cliente(cliente, admin, "Ana", f"30011122{i:02d}")["id"] for i in range(3)]
    primero = [c["id"] for c in lista(cliente, admin, "/clientes")]
    segundo = [c["id"] for c in lista(cliente, admin, "/clientes", orden="nombre")]
    assert primero == segundo == sorted(ids)

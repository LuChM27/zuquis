"""Pedidos y comandas (#64): catálogo de permisos, roles base y tablas."""

from sqlalchemy import inspect

from app.core.permisos import CLAVES, ROLES_BASE
from app.modules.impresion.models import TIPOS
from app.modules.inventario.models import MOTIVOS_MERMA


def _rol(clave):
    return next(r for r in ROLES_BASE if r.clave_base == clave)


def test_permisos_y_roles_base():
    assert {"pedidos.tomar", "pedidos.preparar"} <= CLAVES
    assert _rol("mesero").permisos == {
        "pedidos.tomar",
        "ventas.crear",
        "descuentos.aplicar",
        "clientes.gestionar",
    }
    assert {"pedidos.tomar", "pedidos.preparar"} <= _rol("cajero").permisos
    assert "pedidos.preparar" in _rol("produccion").permisos


def test_motivo_merma_pedido_cancelado():
    assert "pedido_cancelado" in MOTIVOS_MERMA


def test_tipo_orden_encargo():
    assert "orden_encargo" in TIPOS


def test_tablas_creadas(db):
    tablas = set(inspect(db.get_bind()).get_table_names())
    assert {"pedidos", "pedido_items", "pedido_item_modificadores", "comandas"} <= tablas

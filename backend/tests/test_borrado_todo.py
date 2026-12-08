"""Los libros solo se borran dentro de un «borrar todo»; la auditoría nunca."""

import pytest
from sqlalchemy import text

from tests.fixtures_ventas import vender, venta_mockup

LIBROS = ["caja_movimientos", "movimientos_inventario"]


def contar(db, tabla: str) -> int:
    return db.execute(text(f"SELECT count(*) FROM {tabla}")).scalar_one()  # noqa: S608


def marca(db, valor: str) -> None:
    db.execute(text("SELECT set_config('zuquis.borrado_total', :v, true)"), {"v": valor})


@pytest.mark.parametrize("tabla", LIBROS)
def test_libros_no_se_borran_sin_la_marca(cliente, admin, carta, metodos, caja_abierta, db, tabla):
    vender(cliente, admin, venta_mockup(carta, metodos))
    antes = contar(db, tabla)
    assert antes > 0
    with pytest.raises(Exception, match="no se puede"), db.begin_nested():
        db.execute(text(f"DELETE FROM {tabla}"))  # noqa: S608
    assert contar(db, tabla) == antes


@pytest.mark.parametrize("tabla", LIBROS)
def test_libros_se_borran_con_la_marca(cliente, admin, carta, metodos, caja_abierta, db, tabla):
    vender(cliente, admin, venta_mockup(carta, metodos))
    assert contar(db, tabla) > 0
    marca(db, "on")
    db.execute(text(f"DELETE FROM {tabla}"))  # noqa: S608
    assert contar(db, tabla) == 0


def test_auditoria_no_se_borra_ni_con_la_marca(cliente, admin, carta, metodos, caja_abierta, db):
    vender(cliente, admin, venta_mockup(carta, metodos))
    antes = contar(db, "auditoria")
    assert antes > 0
    marca(db, "on")
    with pytest.raises(Exception, match="no se puede"), db.begin_nested():
        db.execute(text("DELETE FROM auditoria"))
    assert contar(db, "auditoria") == antes

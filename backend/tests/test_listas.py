"""Orden y búsqueda comunes a los listados (app.shared.listas)."""

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.compras.models import Proveedor
from app.shared.listas import buscar, ordenar
from tests.conftest import SEDE_PRINCIPAL

CAMPOS = {"nombre": Proveedor.nombre, "telefono": Proveedor.telefono}


@pytest.fixture
def proveedores(db: Session) -> None:
    for nombre, telefono in [
        ("Panadería Sol", "300"),
        ("Pan del día", None),
        ("Lácteos 50%", "100"),
    ]:
        db.add(Proveedor(sede_id=SEDE_PRINCIPAL, nombre=nombre, telefono=telefono))
    db.flush()


def nombres(db: Session, consulta) -> list[str]:
    return [p.nombre for p in db.scalars(consulta)]


def test_ordena_asc_y_desc_con_nulos_al_final(db, proveedores):
    base = select(Proveedor)
    defecto = [Proveedor.nombre]
    assert nombres(db, ordenar(base, "telefono", CAMPOS, defecto)) == [
        "Lácteos 50%",
        "Panadería Sol",
        "Pan del día",
    ]
    assert nombres(db, ordenar(base, "-telefono", CAMPOS, defecto)) == [
        "Panadería Sol",
        "Lácteos 50%",
        "Pan del día",
    ]
    assert nombres(db, ordenar(base, None, CAMPOS, defecto)) == [
        "Lácteos 50%",
        "Pan del día",
        "Panadería Sol",
    ]


def test_campo_desconocido_responde_422():
    with pytest.raises(HTTPException) as e:
        ordenar(select(Proveedor), "clave", CAMPOS, [Proveedor.nombre])
    assert e.value.status_code == 422


def test_buscar_ignora_tildes_y_mayusculas(db, proveedores):
    def con(q: str) -> list[str]:
        return sorted(nombres(db, select(Proveedor).where(buscar(q, Proveedor.nombre))))

    assert con("Panaderia") == ["Panadería Sol"]
    assert con("PAN") == ["Pan del día", "Panadería Sol"]
    assert con("lacteos") == ["Lácteos 50%"]


def test_buscar_ignora_mayusculas_con_tilde(db):
    db.add(Proveedor(sede_id=SEDE_PRINCIPAL, nombre="ÁNGEL ÑOÑO"))
    db.flush()
    encontrados = nombres(db, select(Proveedor).where(buscar("angel nono", Proveedor.nombre)))
    assert encontrados == ["ÁNGEL ÑOÑO"]


def test_buscar_escapa_comodines(db, proveedores):
    encontrados = nombres(db, select(Proveedor).where(buscar("%", Proveedor.nombre)))
    assert encontrados == ["Lácteos 50%"]
    assert nombres(db, select(Proveedor).where(buscar("_", Proveedor.nombre))) == []


def test_buscar_vacio_no_filtra():
    assert buscar("  ", Proveedor.nombre) is None
    assert buscar(None, Proveedor.nombre) is None


def test_buscar_escapa_guion_bajo_y_barra(db):
    for nombre in ("Pan_dulce", "Pan dulce", r"Molino\Sur"):
        db.add(Proveedor(sede_id=SEDE_PRINCIPAL, nombre=nombre))
    db.flush()
    assert nombres(db, select(Proveedor).where(buscar("_", Proveedor.nombre))) == ["Pan_dulce"]
    assert nombres(db, select(Proveedor).where(buscar("\\", Proveedor.nombre))) == [r"Molino\Sur"]

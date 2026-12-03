"""Ayudas para gastos compuestos (#66)."""

import uuid

import pytest

from tests.fixtures_ventas import API


@pytest.fixture
def arriendo_cat(cliente, admin) -> str:
    cats = cliente.get(f"{API}/categorias-gasto", headers=admin).json()
    return next(c["id"] for c in cats if c["nombre"] == "Arriendo del local")


def crear_compuesto(cliente, headers, categoria_id, **extra):
    datos = {
        "categoria_id": categoria_id,
        "descripcion": "Arriendo diciembre",
        "total": 1_200_000,
        "desde": "2026-12-01",
        "hasta": "2026-12-31",
        "reparto": "dias",
        "frecuencia": "semanal",
        "repetir": False,
    } | extra
    return cliente.post(
        f"{API}/gastos-compuestos",
        headers=headers | {"Idempotency-Key": str(uuid.uuid4())},
        json=datos,
    )


def pagar(cliente, headers, cuota_id, monto, metodo, fuente="caja", **extra):
    return cliente.post(
        f"{API}/gastos-compuestos/cuotas/{cuota_id}/pagar",
        headers=headers | {"Idempotency-Key": str(uuid.uuid4())},
        json={"monto": monto, "metodo_pago_id": metodo, "fuente": fuente} | extra,
    )

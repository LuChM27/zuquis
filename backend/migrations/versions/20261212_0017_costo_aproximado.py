"""Costo aproximado en productos y adiciones (spec 2026-12-12, §2).

- ``costo_aproximado``: lo que cuesta hacer una unidad, en pesos; nulo si no se ha escrito.
- ``usar_costo``: ``receta`` (por defecto: el costo del inventario) o ``aproximado``. Elegir
  «aproximado» exige el monto.

Solo cambia la cifra que entra a costo y utilidad; el inventario se descuenta igual.

Revision ID: 0017
Revises: 0016
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLAS = ("productos", "modificadores")


def upgrade() -> None:
    for tabla in TABLAS:
        op.add_column(tabla, sa.Column("costo_aproximado", sa.BigInteger(), nullable=True))
        op.add_column(
            tabla,
            sa.Column("usar_costo", sa.String(10), nullable=False, server_default="receta"),
        )
        op.create_check_constraint(
            op.f(f"ck_{tabla}_usar_costo"), tabla, "usar_costo IN ('receta', 'aproximado')"
        )
        op.create_check_constraint(
            op.f(f"ck_{tabla}_costo_aproximado_no_negativo"), tabla, "costo_aproximado >= 0"
        )
        op.create_check_constraint(
            op.f(f"ck_{tabla}_aproximado_con_monto"),
            tabla,
            "usar_costo = 'receta' OR costo_aproximado IS NOT NULL",
        )


def downgrade() -> None:
    for tabla in TABLAS:
        for nombre in ("aproximado_con_monto", "costo_aproximado_no_negativo", "usar_costo"):
            op.drop_constraint(op.f(f"ck_{tabla}_{nombre}"), tabla, type_="check")
        op.drop_column(tabla, "usar_costo")
        op.drop_column(tabla, "costo_aproximado")

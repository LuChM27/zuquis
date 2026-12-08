"""Entrega 3a: registros borrados manteniendo el historial (borrado_en).

Revision ID: 0014
Revises: 0013
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLAS = (
    "insumos",
    "productos",
    "categorias",
    "modificadores",
    "proveedores",
    "clientes",
    "domiciliarios",
    "metodos_pago",
    "categorias_gasto",
    "sedes",
    "usuarios",
)


def upgrade() -> None:
    for tabla in TABLAS:
        op.add_column(tabla, sa.Column("borrado_en", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    for tabla in TABLAS:
        op.drop_column(tabla, "borrado_en")

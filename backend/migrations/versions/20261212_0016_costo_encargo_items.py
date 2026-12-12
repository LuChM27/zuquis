"""Encargos: los insumos salen al pasar a producción y, al cancelar, se reparte lo que salió
entre merma y lo que vuelve (spec 2026-12-12, §1 y §1b).

- ``encargo_items.costo_total``: lo que costó lo que salió al pasar a producción; nulo mientras
  no ha salido nada (también en los encargos anteriores a esta versión).
- Motivos de merma nuevos: ``encargo_cancelado`` y ``venta_anulada``.

Revision ID: 0016
Revises: 0015
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ANTES = "'vencido', 'danado', 'error_preparacion', 'degustacion', 'pedido_cancelado'"
DESPUES = ANTES + ", 'encargo_cancelado', 'venta_anulada'"


def _motivos(valores: str) -> None:
    op.drop_constraint(op.f("ck_mermas_motivo"), "mermas", type_="check")
    op.create_check_constraint(op.f("ck_mermas_motivo"), "mermas", f"motivo IN ({valores})")


def upgrade() -> None:
    op.add_column("encargo_items", sa.Column("costo_total", sa.BigInteger(), nullable=True))
    _motivos(DESPUES)


def downgrade() -> None:
    _motivos(ANTES)
    op.drop_column("encargo_items", "costo_total")

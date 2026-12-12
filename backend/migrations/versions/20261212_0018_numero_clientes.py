"""Clientes con número consecutivo por sede (spec 2026-12-12, §5).

Numera los clientes que ya existen por fecha de creación y deja el consecutivo ``cliente``
de cada sede en el último número usado, para que el próximo cliente siga desde ahí.

Revision ID: 0018
Revises: 0017
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("clientes", sa.Column("numero", sa.Integer(), nullable=True))
    op.execute(
        """
        UPDATE clientes c SET numero = n.numero
        FROM (
            SELECT id, row_number() OVER (PARTITION BY sede_id ORDER BY creado_en, id) AS numero
            FROM clientes
        ) n
        WHERE c.id = n.id
        """
    )
    op.alter_column("clientes", "numero", nullable=False)
    op.create_unique_constraint(
        op.f("uq_clientes_sede_id_numero"), "clientes", ["sede_id", "numero"]
    )
    op.execute(
        """
        INSERT INTO consecutivos (sede_id, tipo, ultimo)
        SELECT sede_id, 'cliente', max(numero) FROM clientes GROUP BY sede_id
        ON CONFLICT (sede_id, tipo) DO UPDATE SET ultimo = EXCLUDED.ultimo
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM consecutivos WHERE tipo = 'cliente'")
    op.drop_constraint(op.f("uq_clientes_sede_id_numero"), "clientes", type_="unique")
    op.drop_column("clientes", "numero")

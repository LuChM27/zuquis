"""fase 5 cola de impresión y programas de impresión (#63)

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-01 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _comunes() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sede_id", sa.Uuid(), nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("creado_por", sa.Uuid(), nullable=True),
    ]


def _llaves(tabla: str) -> list:
    return [
        sa.PrimaryKeyConstraint("id", name=f"pk_{tabla}"),
        sa.ForeignKeyConstraint(["sede_id"], ["sedes.id"], name=f"fk_{tabla}_sede_id_sedes"),
        sa.ForeignKeyConstraint(
            ["creado_por"], ["usuarios.id"], name=f"fk_{tabla}_creado_por_usuarios"
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "agentes_impresion",
        *_comunes(),
        sa.Column("nombre", sa.String(60), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("ultimo_contacto", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revocado_en", sa.DateTime(timezone=True), nullable=True),
        *_llaves("agentes_impresion"),
        sa.UniqueConstraint("token_hash", name="uq_agentes_impresion_token_hash"),
    )
    op.create_index("ix_agentes_impresion_sede_id", "agentes_impresion", ["sede_id"])
    op.create_table(
        "trabajos_impresion",
        *_comunes(),
        sa.Column("tipo", sa.String(20), nullable=False),
        sa.Column("referencia_id", sa.Uuid(), nullable=True),
        sa.Column("contenido", sa.LargeBinary(), nullable=False),
        sa.Column("estado", sa.String(12), nullable=False),
        sa.Column("intentos", sa.Integer(), nullable=False),
        sa.Column("ultimo_error", sa.String(200), nullable=True),
        sa.Column(
            "disponible_desde",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("tomado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("impreso_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("agente_id", sa.Uuid(), nullable=True),
        *_llaves("trabajos_impresion"),
        sa.ForeignKeyConstraint(
            ["agente_id"],
            ["agentes_impresion.id"],
            name="fk_trabajos_impresion_agente_id_agentes_impresion",
        ),
        sa.CheckConstraint(
            "estado IN ('pendiente', 'imprimiendo', 'impreso', 'fallido')",
            name=op.f("ck_trabajos_impresion_estado"),
        ),
        sa.CheckConstraint(
            "tipo IN ('comprobante', 'cierre', 'prueba', 'comanda')",
            name=op.f("ck_trabajos_impresion_tipo"),
        ),
    )
    op.create_index("ix_trabajos_impresion_sede_id", "trabajos_impresion", ["sede_id"])
    op.create_index(
        "ix_trabajos_impresion_cola",
        "trabajos_impresion",
        ["sede_id", "estado", "disponible_desde"],
    )


def downgrade() -> None:
    op.drop_table("trabajos_impresion")
    op.drop_table("agentes_impresion")

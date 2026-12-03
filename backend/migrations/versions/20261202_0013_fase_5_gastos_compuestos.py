"""fase 5 gastos compuestos (#66)

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-02 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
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
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{tabla}")),
        sa.ForeignKeyConstraint(["sede_id"], ["sedes.id"], name=op.f(f"fk_{tabla}_sede_id_sedes")),
        sa.ForeignKeyConstraint(
            ["creado_por"], ["usuarios.id"], name=op.f(f"fk_{tabla}_creado_por_usuarios")
        ),
    ]


def _fk(tabla: str, columna: str, destino: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [columna], [f"{destino}.id"], name=op.f(f"fk_{tabla}_{columna}_{destino}")
    )


def upgrade() -> None:
    op.create_table(
        "gastos_compuestos",
        *_comunes(),
        sa.Column("categoria_id", sa.Uuid(), nullable=False),
        sa.Column("descripcion", sa.String(200), nullable=False),
        sa.Column("proveedor_id", sa.Uuid(), nullable=True),
        sa.Column("total", sa.BigInteger(), nullable=False),
        sa.Column("desde", sa.Date(), nullable=False),
        sa.Column("hasta", sa.Date(), nullable=False),
        sa.Column("reparto", sa.String(10), nullable=False),
        sa.Column("frecuencia", sa.String(12), nullable=False),
        sa.Column("cada_n", sa.Integer(), nullable=True),
        sa.Column("repetir", sa.Boolean(), nullable=False),
        sa.Column("anterior_id", sa.Uuid(), nullable=True),
        sa.Column("estado", sa.String(10), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("motivo_anulacion", sa.String(200), nullable=True),
        sa.Column("anulado_por", sa.Uuid(), nullable=True),
        sa.Column("anulado_en", sa.DateTime(timezone=True), nullable=True),
        *_llaves("gastos_compuestos"),
        _fk("gastos_compuestos", "categoria_id", "categorias_gasto"),
        _fk("gastos_compuestos", "proveedor_id", "proveedores"),
        _fk("gastos_compuestos", "anterior_id", "gastos_compuestos"),
        _fk("gastos_compuestos", "usuario_id", "usuarios"),
        _fk("gastos_compuestos", "anulado_por", "usuarios"),
        sa.UniqueConstraint("anterior_id", name=op.f("uq_gastos_compuestos_anterior_id")),
        sa.CheckConstraint("total > 0", name=op.f("ck_gastos_compuestos_total_positivo")),
        sa.CheckConstraint("hasta >= desde", name=op.f("ck_gastos_compuestos_periodo")),
        sa.CheckConstraint(
            "reparto IN ('dias', 'cuotas')", name=op.f("ck_gastos_compuestos_reparto")
        ),
        sa.CheckConstraint(
            "frecuencia IN ('diaria', 'semanal', 'quincenal', 'mensual', 'cada_n_dias')",
            name=op.f("ck_gastos_compuestos_frecuencia"),
        ),
        sa.CheckConstraint(
            "(frecuencia = 'cada_n_dias') = (cada_n IS NOT NULL) "
            "AND (cada_n IS NULL OR cada_n BETWEEN 1 AND 365)",
            name=op.f("ck_gastos_compuestos_cada_n"),
        ),
        sa.CheckConstraint(
            "estado IN ('vigente', 'anulado')", name=op.f("ck_gastos_compuestos_estado")
        ),
    )
    op.create_index(op.f("ix_gastos_compuestos_sede_id"), "gastos_compuestos", ["sede_id"])
    op.create_index(
        op.f("ix_gastos_compuestos_categoria_id"), "gastos_compuestos", ["categoria_id"]
    )

    op.create_table(
        "cuotas_gasto",
        *_comunes(),
        sa.Column("compuesto_id", sa.Uuid(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("monto", sa.BigInteger(), nullable=False),
        *_llaves("cuotas_gasto"),
        _fk("cuotas_gasto", "compuesto_id", "gastos_compuestos"),
        sa.UniqueConstraint(
            "compuesto_id", "numero", name=op.f("uq_cuotas_gasto_compuesto_id_numero")
        ),
        sa.CheckConstraint("monto > 0", name=op.f("ck_cuotas_gasto_monto_positivo")),
    )
    op.create_index(op.f("ix_cuotas_gasto_sede_id"), "cuotas_gasto", ["sede_id"])
    op.create_index(op.f("ix_cuotas_gasto_compuesto_id"), "cuotas_gasto", ["compuesto_id"])

    op.add_column("gastos", sa.Column("compuesto_id", sa.Uuid(), nullable=True))
    op.add_column("gastos", sa.Column("cuota_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_gastos_compuesto_id_gastos_compuestos"),
        "gastos",
        "gastos_compuestos",
        ["compuesto_id"],
        ["id"],
    )
    op.create_foreign_key(
        op.f("fk_gastos_cuota_id_cuotas_gasto"), "gastos", "cuotas_gasto", ["cuota_id"], ["id"]
    )
    op.create_index(op.f("ix_gastos_compuesto_id"), "gastos", ["compuesto_id"])
    op.create_index(op.f("ix_gastos_cuota_id"), "gastos", ["cuota_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_gastos_cuota_id"), table_name="gastos")
    op.drop_index(op.f("ix_gastos_compuesto_id"), table_name="gastos")
    op.drop_constraint(op.f("fk_gastos_cuota_id_cuotas_gasto"), "gastos", type_="foreignkey")
    op.drop_constraint(
        op.f("fk_gastos_compuesto_id_gastos_compuestos"), "gastos", type_="foreignkey"
    )
    op.drop_column("gastos", "cuota_id")
    op.drop_column("gastos", "compuesto_id")
    op.drop_table("cuotas_gasto")
    op.drop_table("gastos_compuestos")

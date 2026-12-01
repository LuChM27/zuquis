"""fase 5 pedidos abiertos y comandas (#64)

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-02 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PESOS = sa.BigInteger()
CANTIDAD = sa.Numeric(18, 4)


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


def _indices(tabla: str, *columnas: str) -> None:
    for c in ("sede_id", *columnas):
        op.create_index(f"ix_{tabla}_{c}", tabla, [c])


def _check_motivo_merma(valores: str) -> None:
    op.drop_constraint(op.f("ck_mermas_motivo"), "mermas", type_="check")
    op.create_check_constraint(op.f("ck_mermas_motivo"), "mermas", f"motivo IN ({valores})")


def _check_tipo_trabajo(valores: str) -> None:
    # La 0011 dejó el nombre duplicado (ck_trabajos_impresion_ck_…) en las bases que ya la
    # tenían: se quita con cualquiera de los dos nombres y se crea con el correcto.
    op.execute(
        "ALTER TABLE trabajos_impresion "
        "DROP CONSTRAINT IF EXISTS ck_trabajos_impresion_ck_trabajos_impresion_tipo, "
        "DROP CONSTRAINT IF EXISTS ck_trabajos_impresion_tipo"
    )
    op.create_check_constraint(
        op.f("ck_trabajos_impresion_tipo"), "trabajos_impresion", f"tipo IN ({valores})"
    )


def _nombre_check_estado() -> None:
    """La 0011 vieja también duplicó el nombre del CHECK de estado: se deja con el normal."""
    op.execute(
        "ALTER TABLE trabajos_impresion "
        "DROP CONSTRAINT IF EXISTS ck_trabajos_impresion_ck_trabajos_impresion_estado, "
        "DROP CONSTRAINT IF EXISTS ck_trabajos_impresion_estado"
    )
    op.create_check_constraint(
        op.f("ck_trabajos_impresion_estado"),
        "trabajos_impresion",
        "estado IN ('pendiente', 'imprimiendo', 'impreso', 'fallido')",
    )


def upgrade() -> None:
    op.create_table(
        "pedidos",
        *_comunes(),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("identificacion", sa.String(60), nullable=False),
        sa.Column("tipo_servicio", sa.String(10), nullable=False),
        sa.Column("estado", sa.String(10), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column(
            "fecha", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("venta_id", sa.Uuid(), nullable=True),
        sa.Column("cancelado_por", sa.Uuid(), nullable=True),
        sa.Column("cancelado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motivo_cancelacion", sa.String(200), nullable=True),
        *_llaves("pedidos"),
        _fk("pedidos", "usuario_id", "usuarios"),
        _fk("pedidos", "venta_id", "ventas"),
        _fk("pedidos", "cancelado_por", "usuarios"),
        sa.UniqueConstraint("sede_id", "numero", name=op.f("uq_pedidos_sede_id_numero")),
        sa.CheckConstraint(
            "estado IN ('abierto', 'cobrado', 'cancelado')", name=op.f("ck_pedidos_estado")
        ),
        sa.CheckConstraint(
            "tipo_servicio IN ('local', 'llevar')", name=op.f("ck_pedidos_tipo_servicio")
        ),
    )
    _indices("pedidos", "venta_id")

    op.create_table(
        "comandas",
        *_comunes(),
        sa.Column("pedido_id", sa.Uuid(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("estado", sa.String(12), nullable=False),
        sa.Column(
            "creada_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("preparando_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("listo_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("entregado_en", sa.DateTime(timezone=True), nullable=True),
        *_llaves("comandas"),
        _fk("comandas", "pedido_id", "pedidos"),
        sa.UniqueConstraint("pedido_id", "numero", name=op.f("uq_comandas_pedido_id_numero")),
        sa.CheckConstraint(
            "estado IN ('pendiente', 'preparando', 'listo', 'entregado')",
            name=op.f("ck_comandas_estado"),
        ),
    )
    _indices("comandas", "pedido_id")

    op.create_table(
        "pedido_items",
        *_comunes(),
        sa.Column("pedido_id", sa.Uuid(), nullable=False),
        sa.Column("comanda_id", sa.Uuid(), nullable=False),
        sa.Column("producto_id", sa.Uuid(), nullable=False),
        sa.Column("cantidad", CANTIDAD, nullable=False),
        sa.Column("precio_unitario", PESOS, nullable=False),
        sa.Column("bruto", PESOS, nullable=False),
        sa.Column("descuento", PESOS, nullable=False),
        sa.Column("costo_total", PESOS, nullable=False),
        sa.Column("nota", sa.String(200), nullable=True),
        sa.Column("descuento_motivo", sa.String(200), nullable=True),
        sa.Column("orden", sa.Integer(), nullable=False),
        sa.Column("estado", sa.String(10), nullable=False),
        sa.Column("quitado_motivo", sa.String(200), nullable=True),
        sa.Column("quitado_destino", sa.String(10), nullable=True),
        sa.Column("quitado_por", sa.Uuid(), nullable=True),
        sa.Column("quitado_en", sa.DateTime(timezone=True), nullable=True),
        *_llaves("pedido_items"),
        _fk("pedido_items", "pedido_id", "pedidos"),
        _fk("pedido_items", "comanda_id", "comandas"),
        _fk("pedido_items", "producto_id", "productos"),
        _fk("pedido_items", "quitado_por", "usuarios"),
        sa.CheckConstraint("cantidad > 0", name=op.f("ck_pedido_items_cantidad_positiva")),
        sa.CheckConstraint(
            "descuento >= 0 AND descuento <= bruto", name=op.f("ck_pedido_items_descuento")
        ),
        sa.CheckConstraint("estado IN ('activo', 'quitado')", name=op.f("ck_pedido_items_estado")),
        sa.CheckConstraint(
            "quitado_destino IS NULL OR quitado_destino IN ('inventario', 'merma')",
            name=op.f("ck_pedido_items_destino"),
        ),
    )
    _indices("pedido_items", "pedido_id", "comanda_id", "producto_id")

    op.create_table(
        "pedido_item_modificadores",
        *_comunes(),
        sa.Column("pedido_item_id", sa.Uuid(), nullable=False),
        sa.Column("modificador_id", sa.Uuid(), nullable=False),
        sa.Column("precio", PESOS, nullable=False),
        sa.Column("costo_total", PESOS, nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
        *_llaves("pedido_item_modificadores"),
        _fk("pedido_item_modificadores", "pedido_item_id", "pedido_items"),
        _fk("pedido_item_modificadores", "modificador_id", "modificadores"),
    )
    _indices("pedido_item_modificadores", "pedido_item_id")

    _check_motivo_merma(
        "'vencido', 'danado', 'error_preparacion', 'degustacion', 'pedido_cancelado'"
    )
    _check_tipo_trabajo("'comprobante', 'cierre', 'prueba', 'comanda', 'orden_encargo'")
    _nombre_check_estado()


def downgrade() -> None:
    _check_tipo_trabajo("'comprobante', 'cierre', 'prueba', 'comanda'")
    _check_motivo_merma("'vencido', 'danado', 'error_preparacion', 'degustacion'")
    op.drop_table("pedido_item_modificadores")
    op.drop_table("pedido_items")
    op.drop_table("comandas")
    op.drop_table("pedidos")

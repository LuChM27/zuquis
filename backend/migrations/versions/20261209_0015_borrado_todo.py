"""Entrega 3b: los libros se pueden borrar solo dentro de un borrado con todo su historial.

La función ``permitir_borrado_total`` deja pasar el DELETE únicamente si la transacción trae la
marca ``zuquis.borrado_total = 'on'``; UPDATE y cualquier DELETE sin marca siguen rechazados.
La auditoría y los triggers de TRUNCATE no cambian.

Revision ID: 0015
Revises: 0014
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LIBROS = (
    ("movimientos_inventario_solo_insercion", "movimientos_inventario"),
    ("caja_movimientos_solo_insercion", "caja_movimientos"),
)


def _trigger(nombre: str, tabla: str, funcion: str) -> None:
    op.execute(f"DROP TRIGGER {nombre} ON {tabla}")
    op.execute(
        f"CREATE TRIGGER {nombre} BEFORE UPDATE OR DELETE ON {tabla} "
        f"FOR EACH ROW EXECUTE FUNCTION {funcion}()"
    )


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION permitir_borrado_total() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' AND current_setting('zuquis.borrado_total', true) = 'on' THEN
                RETURN OLD;
            END IF;
            RAISE EXCEPTION 'La tabla % es de solo inserción: no se puede % ', TG_TABLE_NAME, TG_OP
                USING ERRCODE = 'restrict_violation';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    for nombre, tabla in LIBROS:
        _trigger(nombre, tabla, "permitir_borrado_total")


def downgrade() -> None:
    for nombre, tabla in LIBROS:
        _trigger(nombre, tabla, "impedir_modificacion")
    op.execute("DROP FUNCTION permitir_borrado_total()")

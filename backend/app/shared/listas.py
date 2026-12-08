"""Orden (?orden=campo o -campo) y búsqueda sin tildes comunes a los listados con páginas."""

from dataclasses import dataclass

from fastapi import HTTPException, Query
from sqlalchemy import ColumnElement, Select, String, func, or_

# Mayúsculas con tilde incluidas: lower() no las convierte en bases con locale C.
_CON_TILDE = "áéíóúüñÁÉÍÓÚÜÑ"
_SIN_TILDE = "aeiouunaeiouun"
_TABLA = str.maketrans(_CON_TILDE, _SIN_TILDE)


@dataclass
class ParamsOrden:
    orden: str | None = Query(
        None,
        pattern=r"^-?[a-z_]+$",
        description="Campo por el que se ordena; con - adelante, de mayor a menor",
    )


def ordenar(
    consulta: Select,
    orden: str | None,
    campos: dict[str, ColumnElement],
    defecto: list[ColumnElement],
) -> Select:
    """Ordena por un campo de la lista blanca (vacíos al final) y desempata con `defecto`."""
    if not orden:
        return consulta.order_by(None).order_by(*defecto)
    desc = orden.startswith("-")
    campo = orden.removeprefix("-")
    if campo not in campos:
        raise HTTPException(
            status_code=422,
            detail={
                "codigo": "ORDEN_INVALIDO",
                "mensaje": f"No se puede ordenar por «{campo}».",
                "campos": sorted(campos),
            },
        )
    col = campos[campo]
    # Textos sin tildes ni mayúsculas: "Ángela" va con la A sin importar el locale de la base.
    if isinstance(col.type, String):
        col = sin_tildes(col)
    primero = col.desc().nulls_last() if desc else col.asc().nulls_last()
    return consulta.order_by(None).order_by(primero, *defecto)


def sin_tildes(col: ColumnElement) -> ColumnElement:
    return func.lower(func.translate(col, _CON_TILDE, _SIN_TILDE))


def buscar(q: str | None, *cols: ColumnElement) -> ColumnElement | None:
    """Condición que busca `q` en cualquiera de las columnas, sin tildes ni mayúsculas."""
    texto = (q or "").strip().lower().translate(_TABLA)
    if not texto:
        return None
    patron = texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return or_(*(sin_tildes(c).ilike(f"%{patron}%", escape="\\") for c in cols))

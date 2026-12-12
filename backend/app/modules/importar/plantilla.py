"""Plantilla .xlsx que se descarga, se llena y se vuelve a subir."""

import uuid
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.carta.models import Categoria
from app.modules.configuracion.models import Unidad
from app.modules.importar.hojas import HOJAS, MARCA_EJEMPLO, REGLAS, Columna

GRIS = Font(color="808080", italic=True)
ENCABEZADO = PatternFill("solid", fgColor="F2E8DC")
FILAS_CON_LISTA = 5000
# Excel no acepta listas escritas en la validación de más de 255 caracteres.
LARGO_LISTA = 255


def _lista(valores: list[str]) -> str | None:
    limpios = [v for v in valores if "," not in v and '"' not in v]
    formula = '"' + ",".join(limpios) + '"'
    return formula if limpios and len(formula) <= LARGO_LISTA else None


def _validacion(columna: Columna, formula: str, letra: str, estricta: bool) -> DataValidation:
    dv = DataValidation(
        type="list",
        formula1=formula,
        allow_blank=True,
        showErrorMessage=estricta,
        errorTitle=columna.titulo,
        error=f"Elige un valor de la lista de «{columna.titulo}».",
    )
    dv.add(f"{letra}2:{letra}{FILAS_CON_LISTA}")
    return dv


def _instrucciones(libro: Workbook) -> None:
    hoja = libro.active
    hoja.title = "Instrucciones"
    hoja.column_dimensions["A"].width = 28
    hoja.column_dimensions["B"].width = 110
    hoja.append(["Cómo llenar esta plantilla"])
    hoja["A1"].font = Font(bold=True, size=14)
    hoja.append([])
    hoja.append(["Reglas"])
    hoja["A3"].font = Font(bold=True)
    for regla in REGLAS:
        hoja.append(["", regla])
    hoja.append([])
    hoja.append(
        [
            "",
            f"La fila gris marcada con «{MARCA_EJEMPLO}» en cada hoja es un ejemplo: no se "
            "importa. Las columnas en negrita son obligatorias.",
        ]
    )
    for h in HOJAS:
        hoja.append([])
        hoja.append([h.nombre])
        hoja.cell(hoja.max_row, 1).font = Font(bold=True)
        for c in h.columnas:
            marca = " (obligatoria)" if c.obligatoria else ""
            hoja.append([f"{c.titulo}{marca}", c.ayuda])
    for fila in hoja.iter_rows():
        for celda in fila:
            celda.alignment = Alignment(wrap_text=True, vertical="top")


def generar_plantilla(db: Session, sede_id: uuid.UUID) -> bytes:
    unidades = list(db.scalars(select(Unidad.codigo).order_by(Unidad.codigo)))
    categorias = list(
        db.scalars(
            select(Categoria.nombre)
            .where(Categoria.sede_id == sede_id, Categoria.borrado_en.is_(None))
            .order_by(Categoria.nombre)
        )
    )
    dinamicas = {("Insumos", "Unidad"): unidades, ("Productos", "Categoría"): categorias}

    libro = Workbook()
    _instrucciones(libro)
    for h in HOJAS:
        hoja = libro.create_sheet(h.nombre)
        hoja.append([c.titulo for c in h.columnas])
        hoja.append(h.ejemplo + [None] * (len(h.columnas) - len(h.ejemplo)))
        hoja.freeze_panes = "A2"
        for n, c in enumerate(h.columnas, start=1):
            letra = get_column_letter(n)
            encabezado = hoja.cell(1, n)
            encabezado.font = Font(bold=c.obligatoria)
            encabezado.fill = ENCABEZADO
            hoja.cell(2, n).font = GRIS
            hoja.column_dimensions[letra].width = max(14, len(c.titulo) + 4)
            valores = dinamicas.get((h.nombre, c.titulo), c.opciones)
            if valores and (formula := _lista(valores)):
                # Categoría admite nombres nuevos que estén en su hoja: la lista solo sugiere.
                estricta = (h.nombre, c.titulo) != ("Productos", "Categoría")
                hoja.add_data_validation(_validacion(c, formula, letra, estricta))
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()

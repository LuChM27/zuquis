"""Lee la plantilla subida: verifica hojas y encabezados y convierte cada celda a su tipo.

Un valor que no se entiende es un error de esa fila, nunca una excepción: la revisión los junta
todos para mostrarlos de una vez.
"""

import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from app.modules.importar.hojas import HOJAS, MARCA_EJEMPLO, Columna, Hoja
from app.shared.dinero import ESCALA_CANTIDAD
from app.shared.errores import ErrorNegocio

# Topes de lo que aceptan las columnas de la base: un número más grande es error de fila, no un
# 500 al guardar.
MAX_PESOS = 10**12
MAX_ENTERO = 2**31 - 1
MAX_CANTIDAD = Decimal(10) ** 14

SI = {"si", "s", "x", "true", "verdadero", "1"}
NO = {"no", "n", "false", "falso", "0"}


@dataclass
class Fila:
    numero: int
    valores: dict[str, Any]
    errores: list[str] = field(default_factory=list)


def _sin_tildes(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def _clave(texto: str) -> str:
    return " ".join(_sin_tildes(texto).lower().split())


def _no_es_plantilla(falta: str) -> ErrorNegocio:
    return ErrorNegocio(
        "NO_ES_PLANTILLA",
        f"Este archivo no es la plantilla de Zuqui's: falta {falta}. Descarga la plantilla y "
        "copia tus datos en ella.",
        {"falta": falta},
        status=422,
    )


def _abrir(contenido: bytes, solo_valores: bool):
    try:
        return load_workbook(BytesIO(contenido), read_only=True, data_only=solo_valores)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError, OSError) as exc:
        raise ErrorNegocio(
            "NO_ES_PLANTILLA",
            "Este archivo no es la plantilla de Zuqui's: no se pudo abrir como Excel (.xlsx). "
            "Descarga la plantilla y copia tus datos en ella.",
            status=422,
        ) from exc


def _texto(valor: Any) -> str:
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    if isinstance(valor, datetime | date):
        return valor.strftime("%d/%m/%Y")
    return str(valor).strip()


def _numero(valor: Any, decimal_con_punto: bool) -> Decimal:
    """Número de una celda: 17000, «17.000», «$17.000», «1,5» o «1.5» (en cantidades)."""
    if isinstance(valor, bool):
        raise ValueError
    if isinstance(valor, int | float):
        return Decimal(str(valor))
    texto = str(valor).strip().replace("$", "").replace(" ", "").replace(" ", "")
    if not re.fullmatch(r"-?[\d.,]+", texto) or not re.search(r"\d", texto):
        raise ValueError
    # «17.000» y «50.000» son miles; en cantidades «0.250» y «1.5» son decimales.
    miles_con_punto = r"-?[1-9]\d{0,2}(\.\d{3})+" if decimal_con_punto else r"-?\d{1,3}(\.\d{3})+"
    if "," in texto and "." in texto:
        # Formato colombiano: punto de miles y coma decimal.
        texto = texto.replace(".", "").replace(",", ".")
    elif "," in texto:
        miles = re.fullmatch(r"-?\d{1,3}(,\d{3})+", texto)
        if texto.count(",") > 1 or (miles and not decimal_con_punto):
            texto = texto.replace(",", "")
        else:
            texto = texto.replace(",", ".")
    elif texto.count(".") > 1 or re.fullmatch(miles_con_punto, texto):
        texto = texto.replace(".", "")
    try:
        return Decimal(texto)
    except InvalidOperation as exc:
        raise ValueError from exc


def _convertir(columna: Columna, valor: Any) -> Any:
    """Valor de la celda en el tipo de la columna; ValueError con el motivo si no se entiende."""
    titulo = columna.titulo
    crudo = _texto(valor)
    match columna.tipo:
        case "texto":
            if columna.maximo and len(crudo) > columna.maximo:
                raise ValueError(f"«{titulo}» tiene más de {columna.maximo} letras.")
            return crudo
        case "pesos" | "entero":
            try:
                numero = _numero(valor, decimal_con_punto=False)
            except ValueError:
                que = "un número en pesos" if columna.tipo == "pesos" else "un número entero"
                raise ValueError(f'«{titulo}» debe ser {que} y dice "{crudo}".') from None
            if numero != numero.to_integral_value():
                raise ValueError(f'«{titulo}» debe ser un número sin decimales y dice "{crudo}".')
            if numero < 0:
                raise ValueError(f"«{titulo}» no puede ser negativo.")
            if numero > (MAX_PESOS if columna.tipo == "pesos" else MAX_ENTERO):
                raise ValueError(f"«{titulo}» es demasiado grande.")
            return int(numero)
        case "cantidad":
            try:
                numero = _numero(valor, decimal_con_punto=True)
            except ValueError:
                raise ValueError(f'«{titulo}» debe ser un número y dice "{crudo}".') from None
            if numero < 0:
                raise ValueError(f"«{titulo}» no puede ser negativo.")
            if numero >= MAX_CANTIDAD:
                raise ValueError(f"«{titulo}» es demasiado grande.")
            if numero != numero.quantize(ESCALA_CANTIDAD):
                raise ValueError(f"«{titulo}» admite hasta 4 decimales.")
            return numero.quantize(ESCALA_CANTIDAD)
        case "si_no":
            clave = _clave(crudo)
            if clave in SI:
                return True
            if clave in NO:
                return False
            raise ValueError(f'«{titulo}» debe decir Sí o No y dice "{crudo}".')
        case "lista":
            if not columna.opciones:
                return crudo
            for opcion in columna.opciones:
                if _clave(opcion) == _clave(crudo):
                    return opcion
            opciones = " o ".join(columna.opciones)
            raise ValueError(f'«{titulo}» debe ser {opciones} y dice "{crudo}".')
        case "nombres":
            # Una celda con solo comas no es una lista vacía: se toma como vacía (no se toca).
            return [n.strip() for n in re.split(r"[,;]", crudo) if n.strip()] or None
    raise AssertionError(columna.tipo)


def _vacia(valor: Any) -> bool:
    return valor is None or (isinstance(valor, str) and not valor.strip())


def _leer_hoja(hoja: Hoja, valores, formulas) -> list[Fila]:
    filas: list[Fila] = []
    titulos = [c.titulo for c in hoja.columnas]
    n = len(titulos)
    for numero, (celdas, crudas) in enumerate(
        zip(
            valores.iter_rows(min_row=2, values_only=True),
            formulas.iter_rows(min_row=2, values_only=True),
            strict=False,
        ),
        start=2,
    ):
        celdas = (list(celdas) + [None] * n)[:n]
        crudas = (list(crudas) + [None] * n)[:n]
        sin_resultado = [
            not _vacia(f) and isinstance(f, str) and f.startswith("=") and _vacia(v)
            for v, f in zip(celdas, crudas, strict=True)
        ]
        if all(_vacia(v) and not s for v, s in zip(celdas, sin_resultado, strict=True)):
            continue
        if _texto(celdas[0]).upper() == MARCA_EJEMPLO:
            continue
        fila = Fila(numero=numero, valores={})
        for columna, valor, formula in zip(hoja.columnas, celdas, sin_resultado, strict=True):
            if formula:
                fila.errores.append(
                    f"«{columna.titulo}» tiene una fórmula sin resultado guardado: abre el "
                    "archivo en Excel, guárdalo y súbelo otra vez."
                )
                fila.valores[columna.titulo] = None
                continue
            if _vacia(valor):
                fila.valores[columna.titulo] = None
                continue
            try:
                fila.valores[columna.titulo] = _convertir(columna, valor)
            except ValueError as exc:
                fila.errores.append(str(exc))
                fila.valores[columna.titulo] = None
        filas.append(fila)
    return filas


def leer(contenido: bytes) -> dict[str, list[Fila]]:
    """Filas de cada hoja de la plantilla, sin la de ejemplo ni las vacías."""
    libro = _abrir(contenido, solo_valores=True)
    libro_formulas = _abrir(contenido, solo_valores=False)
    try:
        resultado: dict[str, list[Fila]] = {}
        for hoja in HOJAS:
            if hoja.nombre not in libro.sheetnames:
                raise _no_es_plantilla(f"la hoja «{hoja.nombre}»")
            # En modo de solo lectura las filas se cortan donde dice <dimension>, que algunos
            # programas guardan desactualizada: se vuelve a calcular leyendo la hoja.
            libro[hoja.nombre].reset_dimensions()
            libro_formulas[hoja.nombre].reset_dimensions()
            encabezado = next(libro[hoja.nombre].iter_rows(max_row=1, values_only=True), ())
            encabezado = [_texto(v) if v is not None else "" for v in encabezado]
            for posicion, columna in enumerate(hoja.columnas):
                actual = encabezado[posicion] if posicion < len(encabezado) else ""
                if _clave(actual) != _clave(columna.titulo):
                    raise _no_es_plantilla(
                        f"la columna «{columna.titulo}» de la hoja «{hoja.nombre}»"
                    )
            resultado[hoja.nombre] = _leer_hoja(
                hoja, libro[hoja.nombre], libro_formulas[hoja.nombre]
            )
        return resultado
    finally:
        libro.close()
        libro_formulas.close()

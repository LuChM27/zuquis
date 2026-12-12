"""Arma archivos de importación en memoria: {"Productos": [{"Nombre": ..., ...}], ...}."""

from io import BytesIO

from openpyxl import Workbook

from app.modules.importar.hojas import HOJAS

API = "/api/v1"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def armar(
    filas: dict[str, list[dict]] | None = None,
    *,
    sin_hojas: tuple[str, ...] = (),
    encabezados: dict[str, list[str]] | None = None,
) -> bytes:
    filas = filas or {}
    libro = Workbook()
    libro.active.title = "Instrucciones"
    for h in HOJAS:
        if h.nombre in sin_hojas:
            continue
        hoja = libro.create_sheet(h.nombre)
        titulos = (encabezados or {}).get(h.nombre) or [c.titulo for c in h.columnas]
        hoja.append(titulos)
        for fila in filas.get(h.nombre, []):
            hoja.append([fila.get(t) for t in titulos])
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def subir(cliente, encabezados, ruta: str, contenido: bytes, clave: str | None = None):
    extra = {"Idempotency-Key": clave} if clave else {}
    return cliente.post(
        f"{API}/importar/{ruta}",
        headers=encabezados | extra,
        files={"archivo": ("datos.xlsx", contenido, XLSX)},
    )


def revisar(cliente, auth, filas=None, **opciones):
    return subir(cliente, auth, "revisar", armar(filas, **opciones))


def resumen(respuesta) -> dict[str, dict[str, int]]:
    return {
        r["hoja"]: {k: r[k] for k in ("crear", "actualizar", "igual")}
        for r in respuesta.json()["resumen"]
    }


def errores(respuesta) -> list[str]:
    cuerpo = respuesta.json()
    lista = cuerpo.get("errores") or cuerpo.get("detalle", {}).get("errores", [])
    return [f"{e['hoja']}, fila {e['fila']}: {e['mensaje']}" for e in lista]

"""Plantilla de Excel para importar datos maestros (spec 2026-12-12, §4 «Plantilla»)."""

from io import BytesIO

from openpyxl import load_workbook

from app.modules.importar.hojas import HOJAS, MARCA_EJEMPLO

API = "/api/v1"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _plantilla(cliente, encabezados):
    r = cliente.get(f"{API}/importar/plantilla", headers=encabezados)
    assert r.status_code == 200, r.text
    return r, load_workbook(BytesIO(r.content))


def test_descarga_el_xlsx(cliente, admin):
    r, _ = _plantilla(cliente, admin)
    assert r.headers["content-type"] == XLSX
    assert 'filename="plantilla-zuquis.xlsx"' in r.headers["content-disposition"]


def test_hojas_en_orden(cliente, admin):
    _, libro = _plantilla(cliente, admin)
    assert libro.sheetnames == ["Instrucciones"] + [h.nombre for h in HOJAS]


def test_orden_de_las_hojas_es_el_de_la_spec():
    assert [h.nombre for h in HOJAS] == [
        "Categorías",
        "Insumos",
        "Presentaciones",
        "Proveedores",
        "Adiciones",
        "Productos",
        "Recetas",
        "Clientes",
    ]


def test_encabezados_exactos(cliente, admin):
    _, libro = _plantilla(cliente, admin)
    for hoja in HOJAS:
        fila = [c.value for c in libro[hoja.nombre][1]]
        assert fila == [c.titulo for c in hoja.columnas], hoja.nombre


def test_encabezados_de_la_spec():
    por_hoja = {h.nombre: [c.titulo for c in h.columnas] for h in HOJAS}
    assert por_hoja["Productos"] == [
        "Categoría",
        "Nombre",
        "Tipo",
        "Precio",
        "Costo aproximado",
        "Costo para las cuentas",
        "Stock mínimo",
        "Días de vida útil",
        "Disponible",
        "Adiciones",
    ]
    assert por_hoja["Recetas"] == ["Producto o adición", "Rinde (unidades)", "Insumo", "Cantidad"]
    assert por_hoja["Clientes"] == [
        "Número",
        "Nombre",
        "Teléfono",
        "Dirección",
        "Notas",
        "Autoriza datos",
    ]


def test_obligatorias_en_negrita(cliente, admin):
    _, libro = _plantilla(cliente, admin)
    for hoja in HOJAS:
        for celda, col in zip(libro[hoja.nombre][1], hoja.columnas, strict=True):
            assert bool(celda.font.b) == col.obligatoria, (hoja.nombre, col.titulo)


def test_fila_de_ejemplo(cliente, admin):
    _, libro = _plantilla(cliente, admin)
    for hoja in HOJAS:
        assert libro[hoja.nombre]["A2"].value == MARCA_EJEMPLO, hoja.nombre


def test_unidad_de_insumos_con_lista(cliente, admin):
    _, libro = _plantilla(cliente, admin)
    hoja = libro["Insumos"]
    listas = [v for v in hoja.data_validations.dataValidation if "B" in str(v.sqref)]
    assert listas, "la columna Unidad no tiene lista"
    formula = listas[0].formula1
    for codigo in ("g", "ml", "und"):
        assert codigo in formula


def test_instrucciones_con_las_reglas(cliente, admin):
    _, libro = _plantilla(cliente, admin)
    texto = " ".join(str(c.value) for fila in libro["Instrucciones"].iter_rows() for c in fila)
    assert "Nunca se borra nada" in texto
    assert "Producto o adición" in texto


def test_sin_permiso(cliente, crear_usuario, login):
    cajero = login(crear_usuario("cajero"))
    r = cliente.get(f"{API}/importar/plantilla", headers=cajero)
    assert r.status_code == 403

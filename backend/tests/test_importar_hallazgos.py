"""Casos de la revisión del PR de importar (code-review del 12/12/2026)."""

import inspect
import re
import zipfile
from decimal import Decimal
from io import BytesIO

from app.modules.importar import router as rutas
from app.modules.importar.lector import leer
from tests.archivos_importar import armar, errores, resumen, revisar, subir
from tests.fixtures_pedidos import usuario_con_permisos

API = "/api/v1"


def test_las_rutas_no_bloquean_el_servidor():
    # Las rutas async correrían openpyxl y la base en el hilo de eventos: todo el sistema
    # (caja, pedidos) quedaría esperando mientras se revisa un archivo grande.
    assert not inspect.iscoroutinefunction(rutas.revisar_archivo)
    assert not inspect.iscoroutinefunction(rutas.aplicar_archivo)


def test_adicion_en_cero_se_puede_importar(cliente, admin):
    r = revisar(cliente, admin, {"Adiciones": [{"Nombre": "Sin azúcar", "Precio": 0}]})
    assert errores(r) == []
    assert resumen(r)["Adiciones"]["crear"] == 1


def test_cantidad_con_punto_de_miles_como_texto():
    hojas = leer(
        armar(
            {
                "Insumos": [{"Nombre": "Harina", "Unidad": "g", "Stock mínimo": "1.500"}],
                "Presentaciones": [
                    {"Insumo": "Harina", "Nombre": "Bulto", "Equivale a": "50.000"},
                    {"Insumo": "Harina", "Nombre": "Bolsa", "Equivale a": "0.250"},
                    {"Insumo": "Harina", "Nombre": "Libra", "Equivale a": "1.5"},
                ],
            }
        )
    )
    assert hojas["Insumos"][0].valores["Stock mínimo"] == Decimal(1500)
    factores = [f.valores["Equivale a"] for f in hojas["Presentaciones"]]
    assert factores == [Decimal(50000), Decimal("0.25"), Decimal("1.5")]


def test_numeros_enormes_son_error_de_fila(cliente, admin):
    r = revisar(
        cliente,
        admin,
        {
            "Insumos": [{"Nombre": "Harina", "Unidad": "g", "Stock mínimo": 10**15}],
            "Adiciones": [{"Nombre": "Chantilly", "Precio": 10**13}],
            "Clientes": [{"Número": 10**12, "Nombre": "Ana"}],
        },
    )
    assert len(errores(r)) == 3, errores(r)
    assert all("grande" in e for e in errores(r))


def test_lista_solo_con_separadores_no_borra(cliente, admin, carta):
    datos = {
        "Productos": [
            {
                "Categoría": "Malteadas",
                "Nombre": "Malteada de brownie",
                "Tipo": "Preparado",
                "Precio": 16000,
                "Adiciones": " , ; ",
            }
        ]
    }
    r = revisar(cliente, admin, datos)
    assert errores(r) == []
    assert resumen(r)["Productos"] == {"crear": 0, "actualizar": 0, "igual": 1}


def _con_dimension_vieja(contenido: bytes) -> bytes:
    """Como un programa que guarda <dimension> sin actualizarla: dice A1:A2 con más filas."""
    entrada, salida = zipfile.ZipFile(BytesIO(contenido)), BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as nuevo:
        for item in entrada.infolist():
            datos = entrada.read(item.filename)
            if item.filename.startswith("xl/worksheets/"):
                datos = re.sub(rb'<dimension ref="[^"]+"\s*/>', b'<dimension ref="A1:A2"/>', datos)
            nuevo.writestr(item, datos)
    return salida.getvalue()


def test_lee_todas_las_filas_aunque_la_dimension_este_mal(cliente, admin):
    contenido = _con_dimension_vieja(
        armar({"Categorías": [{"Nombre": f"Categoría {n}"} for n in range(5)]})
    )
    r = subir(cliente, admin, "revisar", contenido)
    assert resumen(r)["Categorías"]["crear"] == 5


def _clientes_con_el_mismo_telefono(cliente, admin):
    ids = {}
    for nombre in ("Pedro Gómez", "María Pérez"):
        r = cliente.post(
            f"{API}/clientes",
            headers=admin,
            json={"nombre": nombre, "telefono": "3001234567", "permitir_telefono_repetido": True},
        )
        assert r.status_code == 201, r.text
        ids[nombre] = r.json()["id"]
    return ids


def test_telefono_compartido_reconoce_por_nombre(cliente, admin):
    _clientes_con_el_mismo_telefono(cliente, admin)
    r = revisar(cliente, admin, {"Clientes": [{"Nombre": "María Pérez", "Teléfono": "3001234567"}]})
    assert errores(r) == []
    assert resumen(r)["Clientes"] == {"crear": 0, "actualizar": 0, "igual": 1}


def test_telefono_compartido_sin_nombre_que_coincida_pide_el_numero(cliente, admin):
    _clientes_con_el_mismo_telefono(cliente, admin)
    r = revisar(cliente, admin, {"Clientes": [{"Nombre": "Ana Ruiz", "Teléfono": "3001234567"}]})
    assert len(errores(r)) == 1 and "número" in errores(r)[0]


def test_cada_hoja_pide_el_permiso_de_su_pantalla(cliente, admin, crear_usuario, db, login):
    usuario = usuario_con_permisos(
        db, crear_usuario, cliente, admin, ["config.editar"], nombre="Solo configuración"
    )
    auth = login(usuario)
    r = revisar(cliente, auth, {"Clientes": [{"Nombre": "Ana Ruiz"}]})
    assert r.status_code == 403
    assert "clientes.gestionar" in r.text
    r = subir(cliente, auth, "aplicar", armar({"Adiciones": [{"Nombre": "X1", "Precio": 1}]}), "k")
    assert r.status_code == 403
    # Una hoja de la carta con su permiso sí pasa.
    con_carta = usuario_con_permisos(
        db, crear_usuario, cliente, admin, ["config.editar", "carta.editar"], nombre="Carta"
    )
    r = revisar(cliente, login(con_carta), {"Adiciones": [{"Nombre": "X1", "Precio": 1}]})
    assert r.status_code == 200, r.text

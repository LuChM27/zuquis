"""Revisar un archivo antes de importar (spec 2026-12-12, §4): resumen por hoja y errores por
fila, sin escribir nada en la base."""

from decimal import Decimal

from app.modules.importar.hojas import MARCA_EJEMPLO
from app.modules.importar.revision import normalizar
from tests.archivos_importar import armar, errores, resumen, revisar, subir

TODO = {
    "Categorías": [{"Nombre": "Tortas importadas"}],
    "Insumos": [
        {"Nombre": "Harina", "Unidad": "g", "Stock mínimo": 5000},
        {"Nombre": "Azúcar", "Unidad": "g"},
    ],
    "Presentaciones": [{"Insumo": "Harina", "Nombre": "Bulto 50 kg", "Equivale a": 50000}],
    "Proveedores": [{"Nombre": "Molinos del Valle", "Insumos que vende": "Harina, Azúcar"}],
    "Adiciones": [{"Nombre": "Chantilly", "Precio": 2000}],
    "Productos": [
        {
            "Categoría": "Tortas importadas",
            "Nombre": "Torta de vainilla",
            "Tipo": "Preparado",
            "Precio": 17000,
            "Adiciones": "Chantilly",
        }
    ],
    "Recetas": [
        {
            "Producto o adición": "Torta de vainilla",
            "Rinde (unidades)": 1,
            "Insumo": "Harina",
            "Cantidad": 250,
        },
        {"Producto o adición": "Torta de vainilla", "Insumo": "Azúcar", "Cantidad": 100},
    ],
    "Clientes": [{"Nombre": "María Pérez", "Teléfono": "300 123 4567"}],
}


def test_archivo_completo_sin_errores(cliente, admin):
    r = revisar(cliente, admin, TODO)
    assert r.status_code == 200, r.text
    assert errores(r) == []
    res = resumen(r)
    assert res["Categorías"] == {"crear": 1, "actualizar": 0, "igual": 0}
    assert res["Insumos"]["crear"] == 2
    assert res["Presentaciones"]["crear"] == 1
    assert res["Proveedores"]["crear"] == 1
    assert res["Adiciones"]["crear"] == 1
    assert res["Productos"]["crear"] == 1
    assert res["Recetas"]["crear"] == 1
    assert res["Clientes"]["crear"] == 1


def test_revisar_no_escribe_nada(cliente, admin):
    revisar(cliente, admin, TODO)
    nombres = [c["nombre"] for c in cliente.get("/api/v1/categorias", headers=admin).json()]
    assert "Tortas importadas" not in nombres


def test_receta_usa_insumo_del_mismo_archivo(cliente, admin):
    r = revisar(cliente, admin, TODO)
    assert errores(r) == []


def _receta(*filas):
    return {
        "Categorías": [{"Nombre": "Tortas importadas"}],
        "Insumos": [{"Nombre": "Azúcar", "Unidad": "g"}, {"Nombre": "Huevo", "Unidad": "und"}],
        "Productos": [
            {
                "Categoría": "Tortas importadas",
                "Nombre": "Torta de vainilla",
                "Tipo": "Preparado",
                "Precio": 17000,
            }
        ],
        "Recetas": [{"Producto o adición": "Torta de vainilla"} | f for f in filas],
    }


def test_receta_con_insumo_inexistente(cliente, admin):
    r = revisar(cliente, admin, _receta({"Insumo": "Harina", "Cantidad": 250}))
    assert errores(r) == [
        'Recetas, fila 2: El insumo "Harina" no existe ni está en la hoja Insumos.'
    ]


def test_receta_de_producto_inexistente(cliente, admin):
    r = revisar(
        cliente,
        admin,
        {"Recetas": [{"Producto o adición": "Torta fantasma", "Insumo": "x", "Cantidad": 1}]},
    )
    assert any("Torta fantasma" in e for e in errores(r))


def test_receta_varias_filas_sin_limite(cliente, admin):
    insumos = [{"Nombre": f"Insumo {n}", "Unidad": "g"} for n in range(30)]
    filas = [{"Insumo": f"Insumo {n}", "Cantidad": n + 1} for n in range(30)]
    datos = _receta(*filas) | {"Insumos": insumos}
    r = revisar(cliente, admin, datos)
    assert errores(r) == []
    assert resumen(r)["Recetas"]["crear"] == 1


def test_rinde_distinto_en_la_misma_receta(cliente, admin):
    r = revisar(
        cliente,
        admin,
        _receta(
            {"Rinde (unidades)": 1, "Insumo": "Azúcar", "Cantidad": 100},
            {"Rinde (unidades)": 2, "Insumo": "Huevo", "Cantidad": 3},
        ),
    )
    assert len(errores(r)) == 1
    assert errores(r)[0].startswith("Recetas, fila 3:")
    assert "rinde" in errores(r)[0].lower()


def test_insumo_repetido_en_receta(cliente, admin):
    r = revisar(
        cliente,
        admin,
        _receta({"Insumo": "Azúcar", "Cantidad": 100}, {"Insumo": "azucar", "Cantidad": 50}),
    )
    assert len(errores(r)) == 1
    assert errores(r)[0].startswith("Recetas, fila 3:")


def test_rinde_vacio_vale_uno(cliente, admin, carta):
    # La malteada ya tiene receta con rinde 1: la misma receta sin «Rinde» queda igual.
    datos = {
        "Recetas": [
            {
                "Producto o adición": "Malteada de brownie",
                "Insumo": "Base malteada venta",
                "Cantidad": 1,
            },
            {"Producto o adición": "Malteada de brownie", "Insumo": "Leche venta", "Cantidad": 300},
        ]
    }
    r = revisar(cliente, admin, datos)
    assert errores(r) == []
    assert resumen(r)["Recetas"] == {"crear": 0, "actualizar": 0, "igual": 1}


def test_existente_por_nombre_se_actualiza(cliente, admin, carta):
    datos = {
        "Productos": [
            {
                "Categoría": "Malteadas",
                "Nombre": "Malteada de brownie",
                "Tipo": "Preparado",
                "Precio": 18000,
            }
        ]
    }
    r = revisar(cliente, admin, datos)
    assert errores(r) == []
    assert resumen(r)["Productos"] == {"crear": 0, "actualizar": 1, "igual": 0}


def test_igual_queda_igual(cliente, admin, carta):
    datos = {
        "Productos": [
            {
                "Categoría": "Malteadas",
                "Nombre": "Malteada de brownie",
                "Tipo": "Preparado",
                "Precio": 16000,
                "Adiciones": "Bola de helado",
            }
        ]
    }
    r = revisar(cliente, admin, datos)
    assert resumen(r)["Productos"] == {"crear": 0, "actualizar": 0, "igual": 1}


def test_nombres_sin_tildes_ni_mayusculas(cliente, admin, carta):
    datos = {
        "Productos": [
            {
                "Categoría": "malteadas",
                "Nombre": "  malteada  DE brownie ",
                "Tipo": "preparado",
                "Precio": 16000,
                "Adiciones": "bola de HELADO",
            }
        ],
        "Recetas": [
            {
                "Producto o adición": "MALTEADA de Brownie",
                "Insumo": "base malteada  venta",
                "Cantidad": 1,
            },
            {"Producto o adición": "Malteada de brownie", "Insumo": "leche venta", "Cantidad": 300},
        ],
    }
    r = revisar(cliente, admin, datos)
    assert errores(r) == []
    assert resumen(r)["Productos"] == {"crear": 0, "actualizar": 0, "igual": 1}
    assert resumen(r)["Recetas"] == {"crear": 0, "actualizar": 0, "igual": 1}


def test_normalizar():
    assert normalizar("  Café   en GRANO ") == "cafe en grano"
    assert normalizar("cafe en grano") == normalizar("Café en grano")
    assert normalizar("Ñame") == "name"


def test_numeros_como_texto(cliente, admin):
    datos = {
        "Insumos": [{"Nombre": "Leche entera", "Unidad": "ml", "Stock mínimo": "1,5"}],
        "Adiciones": [
            {"Nombre": "Chantilly", "Precio": "17.000"},
            {"Nombre": "Fresas", "Precio": "$2.500"},
            {"Nombre": "Arequipe", "Precio": "abc"},
        ],
    }
    r = revisar(cliente, admin, datos)
    assert errores(r) == ['Adiciones, fila 4: «Precio» debe ser un número en pesos y dice "abc".']


def test_numeros_validos_se_leen_bien():
    from app.modules.importar.lector import leer

    contenido = armar(
        {
            "Insumos": [{"Nombre": "Leche entera", "Unidad": "ml", "Stock mínimo": "1,5"}],
            "Adiciones": [{"Nombre": "Chantilly", "Precio": "17.000"}],
            "Productos": [{"Nombre": "Torta", "Precio": "$17.000", "Días de vida útil": 3.0}],
        }
    )
    hojas = leer(contenido)
    assert hojas["Insumos"][0].valores["Stock mínimo"] == Decimal("1.5")
    assert hojas["Adiciones"][0].valores["Precio"] == 17000
    assert hojas["Productos"][0].valores["Precio"] == 17000
    assert hojas["Productos"][0].valores["Días de vida útil"] == 3


def test_formula_sin_resultado(cliente, admin):
    r = revisar(cliente, admin, {"Adiciones": [{"Nombre": "Chantilly", "Precio": "=2*1000"}]})
    assert len(errores(r)) == 1
    assert "fórmula" in errores(r)[0]


def test_negativos_y_ceros(cliente, admin):
    r = revisar(
        cliente,
        admin,
        {
            "Adiciones": [{"Nombre": "Chantilly", "Precio": -100}],
            "Insumos": [{"Nombre": "Harina", "Unidad": "g"}],
            "Presentaciones": [{"Insumo": "Harina", "Nombre": "Bulto", "Equivale a": 0}],
        },
    )
    assert len(errores(r)) == 2


def test_no_es_la_plantilla_hoja_renombrada(cliente, admin):
    r = revisar(cliente, admin, sin_hojas=("Recetas",))
    assert r.status_code == 422
    assert r.json()["codigo"] == "NO_ES_PLANTILLA"
    assert "Recetas" in r.json()["mensaje"]


def test_no_es_la_plantilla_encabezado_cambiado(cliente, admin):
    r = revisar(cliente, admin, encabezados={"Clientes": ["Número", "Nombre completo", "Teléfono"]})
    assert r.status_code == 422
    assert r.json()["codigo"] == "NO_ES_PLANTILLA"
    assert "Nombre" in r.json()["mensaje"] and "Clientes" in r.json()["mensaje"]


def test_no_es_la_plantilla_bytes_basura(cliente, admin):
    r = subir(cliente, admin, "revisar", b"esto no es un excel")
    assert r.status_code == 422
    assert r.json()["codigo"] == "NO_ES_PLANTILLA"


def test_fila_ejemplo_se_ignora(cliente, admin):
    r = revisar(
        cliente,
        admin,
        {
            "Insumos": [
                {"Nombre": MARCA_EJEMPLO, "Unidad": "g"},
                {"Nombre": "Harina", "Unidad": "g"},
            ]
        },
    )
    assert errores(r) == []
    assert resumen(r)["Insumos"]["crear"] == 1


def test_hojas_vacias_se_ignoran(cliente, admin):
    r = revisar(cliente, admin, {"Categorías": [{"Nombre": "Nueva"}, {}, {"Nombre": None}]})
    assert errores(r) == []
    assert resumen(r)["Categorías"]["crear"] == 1
    assert resumen(r)["Productos"] == {"crear": 0, "actualizar": 0, "igual": 0}


def test_nombre_repetido_en_la_hoja(cliente, admin):
    r = revisar(cliente, admin, {"Categorías": [{"Nombre": "Nueva"}, {"Nombre": "nueva "}]})
    assert len(errores(r)) == 1
    assert errores(r)[0].startswith("Categorías, fila 3:")


def test_obligatoria_vacia(cliente, admin):
    r = revisar(cliente, admin, {"Insumos": [{"Nombre": "Harina"}]})
    assert errores(r) == ["Insumos, fila 2: Falta «Unidad»."]


def test_unidad_desconocida(cliente, admin):
    r = revisar(cliente, admin, {"Insumos": [{"Nombre": "Harina", "Unidad": "kg"}]})
    assert len(errores(r)) == 1 and "kg" in errores(r)[0]


def test_aproximado_sin_monto(cliente, admin):
    r = revisar(
        cliente,
        admin,
        {
            "Adiciones": [
                {"Nombre": "Chantilly", "Precio": 2000, "Costo para las cuentas": "Aproximado"}
            ]
        },
    )
    assert len(errores(r)) == 1 and "costo aproximado" in errores(r)[0].lower()


def test_cliente_por_numero_telefono_nombre(cliente, admin):
    def crear(datos):
        r = cliente.post("/api/v1/clientes", headers=admin, json=datos)
        assert r.status_code == 201, r.text
        return r.json()

    ana = crear({"nombre": "Ana Gómez", "telefono": "3001112233"})
    luis = crear({"nombre": "Luis Rojas", "telefono": "3004445566"})
    crear({"nombre": "Sofía Díaz"})
    datos = {
        "Clientes": [
            # Por número: cambia el nombre.
            {"Número": ana["numero"], "Nombre": "Ana María Gómez", "Teléfono": "3001112233"},
            # Por teléfono (con indicativo y espacios): igual.
            {"Nombre": "Luis Rojas", "Teléfono": "+57 300 444 5566"},
            # Por nombre, sin tildes: le agrega el teléfono.
            {"Nombre": "sofia diaz", "Teléfono": "3007778899"},
            # Teléfono que nadie tiene: nuevo, aunque el nombre exista.
            {"Nombre": "Luis Rojas", "Teléfono": "3109998877"},
        ]
    }
    r = revisar(cliente, admin, datos)
    assert errores(r) == []
    assert resumen(r)["Clientes"] == {"crear": 1, "actualizar": 2, "igual": 1}
    assert luis["numero"]


def test_cliente_con_numero_que_no_existe(cliente, admin):
    r = revisar(cliente, admin, {"Clientes": [{"Número": 999, "Nombre": "Nadie"}]})
    assert len(errores(r)) == 1 and "999" in errores(r)[0]


def test_cliente_con_telefono_invalido(cliente, admin):
    r = revisar(cliente, admin, {"Clientes": [{"Nombre": "Ana", "Teléfono": "12"}]})
    assert len(errores(r)) == 1 and "teléfono" in errores(r)[0].lower()


def test_cambiar_unidad_de_insumo_con_movimientos(cliente, admin, carta):
    r = revisar(cliente, admin, {"Insumos": [{"Nombre": "Leche venta", "Unidad": "g"}]})
    assert len(errores(r)) == 1
    assert errores(r)[0].startswith("Insumos, fila 2:")


def test_cambiar_tipo_de_producto_con_movimientos(cliente, admin, carta):
    datos = {
        "Productos": [
            {
                "Categoría": "Salado",
                "Nombre": "Pastel de pollo",
                "Tipo": "Preparado",
                "Precio": 4500,
            }
        ]
    }
    r = revisar(cliente, admin, datos)
    assert len(errores(r)) == 1


def test_producto_y_adicion_con_el_mismo_nombre_en_recetas(cliente, admin, carta):
    datos = {
        "Adiciones": [{"Nombre": "Malteada de brownie", "Precio": 1000}],
        "Recetas": [
            {"Producto o adición": "Malteada de brownie", "Insumo": "Leche venta", "Cantidad": 100}
        ],
    }
    r = revisar(cliente, admin, datos)
    assert len(errores(r)) == 1 and errores(r)[0].startswith("Recetas, fila 2:")


def test_adicion_de_producto_inexistente(cliente, admin, carta):
    datos = {
        "Productos": [
            {
                "Categoría": "Malteadas",
                "Nombre": "Malteada de brownie",
                "Tipo": "Preparado",
                "Precio": 16000,
                "Adiciones": "Bola de helado, Topping fantasma",
            }
        ]
    }
    r = revisar(cliente, admin, datos)
    assert len(errores(r)) == 1 and "Topping fantasma" in errores(r)[0]


def test_archivo_grande(cliente, admin):
    r = subir(cliente, admin, "revisar", b"0" * (5 * 1024 * 1024 + 1))
    assert r.status_code == 413


def test_sin_permiso(cliente, crear_usuario, login):
    cajero = login(crear_usuario("cajero"))
    r = revisar(cliente, cajero, TODO)
    assert r.status_code == 403

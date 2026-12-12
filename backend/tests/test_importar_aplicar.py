"""Aplicar la importación (spec 2026-12-12, §4): todo o nada, sin duplicar al repetir."""

from decimal import Decimal

from sqlalchemy import func, select

from app.modules.auditoria.models import Auditoria
from app.modules.carta.models import Categoria, PrecioHistorial, Producto, Receta
from app.modules.clientes.models import Cliente
from app.modules.compras.models import Proveedor
from app.modules.inventario.models import Insumo, Presentacion
from tests.archivos_importar import armar, errores, resumen, subir
from tests.test_importar_revision import TODO

API = "/api/v1"


def aplicar(cliente, auth, filas, clave="clave-1"):
    return subir(cliente, auth, "aplicar", armar(filas), clave=clave)


def _contar(db, modelo) -> int:
    return db.scalar(select(func.count()).select_from(modelo))


def _producto(db, nombre) -> Producto:
    return db.scalar(select(Producto).where(Producto.nombre == nombre))


def test_aplica_todo(cliente, admin, db):
    r = aplicar(cliente, admin, TODO)
    assert r.status_code == 200, r.text
    assert resumen(r)["Productos"]["crear"] == 1

    torta = _producto(db, "Torta de vainilla")
    assert torta.precio == 17000
    assert db.get(Categoria, torta.categoria_id).nombre == "Tortas importadas"
    assert [m.nombre for m in torta.modificadores] == ["Chantilly"]

    harina = db.scalar(select(Insumo).where(Insumo.nombre == "Harina"))
    assert harina.unidad_base == "g" and harina.stock_minimo == Decimal(5000)
    bulto = db.scalar(select(Presentacion).where(Presentacion.insumo_id == harina.id))
    assert bulto.nombre == "Bulto 50 kg" and bulto.factor == Decimal(50000)

    molinos = db.scalar(select(Proveedor).where(Proveedor.nombre == "Molinos del Valle"))
    assert sorted(i.nombre for i in molinos.insumos) == ["Azúcar", "Harina"]

    receta = db.scalar(select(Receta).where(Receta.producto_id == torta.id, Receta.vigente))
    assert receta.rendimiento == 1
    assert {i.insumo_id: i.cantidad for i in receta.items}[harina.id] == Decimal(250)
    assert len(receta.items) == 2

    maria = db.scalar(select(Cliente).where(Cliente.nombre == "María Pérez"))
    assert maria.telefono == "3001234567" and maria.numero


def test_audita_la_importacion(cliente, admin, db):
    aplicar(cliente, admin, TODO)
    registro = db.scalar(select(Auditoria).where(Auditoria.entidad == "importar"))
    assert registro is not None and registro.accion == "importar"


def test_aplicar_dos_veces_no_duplica(cliente, admin, db):
    aplicar(cliente, admin, TODO, clave="primera")
    conteos = [_contar(db, m) for m in (Categoria, Producto, Insumo, Receta, Cliente, Proveedor)]
    r = aplicar(cliente, admin, TODO, clave="segunda")
    assert r.status_code == 200, r.text
    assert all(v["crear"] == 0 and v["actualizar"] == 0 for v in resumen(r).values())
    assert [
        _contar(db, m) for m in (Categoria, Producto, Insumo, Receta, Cliente, Proveedor)
    ] == conteos


def test_actualiza_precio_con_historial(cliente, admin, db, carta):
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
    r = aplicar(cliente, admin, datos)
    assert r.status_code == 200, r.text
    malteada = _producto(db, "Malteada de brownie")
    assert malteada.precio == 18000
    historial = db.scalars(
        select(PrecioHistorial).where(PrecioHistorial.producto_id == malteada.id)
    ).all()
    assert any(h.precio_anterior == 16000 and h.precio_nuevo == 18000 for h in historial)


def _receta_malteada(leche):
    return {
        "Recetas": [
            {
                "Producto o adición": "Malteada de brownie",
                "Insumo": "Base malteada venta",
                "Cantidad": 1,
            },
            {
                "Producto o adición": "Malteada de brownie",
                "Insumo": "Leche venta",
                "Cantidad": leche,
            },
        ]
    }


def _versiones(db, producto_id):
    return db.scalars(
        select(Receta.version).where(Receta.producto_id == producto_id).order_by(Receta.version)
    ).all()


def test_receta_cambiada_crea_version(cliente, admin, db, carta):
    r = aplicar(cliente, admin, _receta_malteada(350))
    assert r.status_code == 200, r.text
    malteada = _producto(db, "Malteada de brownie")
    assert _versiones(db, malteada.id) == [1, 2]
    vigente = db.scalar(select(Receta).where(Receta.producto_id == malteada.id, Receta.vigente))
    assert sorted(i.cantidad for i in vigente.items) == [Decimal(1), Decimal(350)]


def test_receta_igual_no_crea_version(cliente, admin, db, carta):
    r = aplicar(cliente, admin, _receta_malteada(300))
    assert r.status_code == 200, r.text
    assert _versiones(db, _producto(db, "Malteada de brownie").id) == [1]


def test_receta_de_adicion(cliente, admin, db, carta):
    datos = {
        "Recetas": [
            {
                "Producto o adición": "Bola de helado",
                "Rinde (unidades)": 2,
                "Insumo": "Helado venta",
                "Cantidad": 150,
            }
        ]
    }
    r = aplicar(cliente, admin, datos)
    assert r.status_code == 200, r.text
    vigente = db.scalar(
        select(Receta).where(Receta.modificador_id == carta["helado"]["id"], Receta.vigente)
    )
    assert vigente.rendimiento == 2 and vigente.version == 2


def test_error_en_la_ultima_hoja_no_guarda_nada(cliente, admin, db):
    datos = TODO | {"Clientes": [{"Nombre": "Ana", "Teléfono": "12"}]}
    r = aplicar(cliente, admin, datos)
    assert r.status_code == 422
    assert r.json()["codigo"] == "IMPORTACION_CON_ERRORES"
    assert len(errores(r)) == 1
    assert r.json()["detalle"]["resumen"]
    assert db.scalar(select(Categoria).where(Categoria.nombre == "Tortas importadas")) is None


def test_celda_vacia_conserva_valor(cliente, admin, db, carta):
    cliente.patch(
        f"{API}/productos/{carta['malteada']['id']}",
        headers=admin,
        json={"dias_vida_util": 2, "costo_aproximado": 3000},
    )
    datos = {
        "Productos": [
            {
                "Categoría": "Malteadas",
                "Nombre": "Malteada de brownie",
                "Tipo": "Preparado",
                "Precio": 17000,
            }
        ]
    }
    r = aplicar(cliente, admin, datos)
    assert r.status_code == 200, r.text
    malteada = _producto(db, "Malteada de brownie")
    assert malteada.dias_vida_util == 2 and malteada.costo_aproximado == 3000
    assert [m.nombre for m in malteada.modificadores] == ["Bola de helado"]


def test_lista_escrita_reemplaza(cliente, admin, db, carta):
    datos = {
        "Adiciones": [{"Nombre": "Chantilly", "Precio": 2000}],
        "Productos": [
            {
                "Categoría": "Malteadas",
                "Nombre": "Malteada de brownie",
                "Tipo": "Preparado",
                "Precio": 16000,
                "Adiciones": "Chantilly",
            }
        ],
    }
    r = aplicar(cliente, admin, datos)
    assert r.status_code == 200, r.text
    assert [m.nombre for m in _producto(db, "Malteada de brownie").modificadores] == ["Chantilly"]


def test_actualiza_cliente_por_telefono(cliente, admin, db):
    r = cliente.post(
        f"{API}/clientes", headers=admin, json={"nombre": "Luis Rojas", "telefono": "3004445566"}
    )
    luis = r.json()
    r = aplicar(
        cliente,
        admin,
        {
            "Clientes": [
                {"Nombre": "Luis Rojas", "Teléfono": "3004445566", "Dirección": "Cra 5 # 10-2"}
            ]
        },
    )
    assert r.status_code == 200, r.text
    assert db.get(Cliente, luis["id"]).direccion == "Cra 5 # 10-2"
    assert _contar(db, Cliente) == 1


def test_doble_envio_con_misma_clave(cliente, admin, db):
    contenido = armar(TODO)
    primera = subir(cliente, admin, "aplicar", contenido, clave="doble")
    # El navegador arma otro multipart (otro separador) con el mismo archivo.
    segunda = subir(cliente, admin, "aplicar", contenido, clave="doble")
    assert primera.status_code == segunda.status_code == 200, segunda.text
    assert segunda.headers.get("Idempotent-Replayed") == "true"
    assert segunda.json() == primera.json()
    tortas = (
        select(func.count()).select_from(Producto).where(Producto.nombre == "Torta de vainilla")
    )
    assert db.scalar(tortas) == 1


def test_sin_clave_se_rechaza(cliente, admin):
    r = subir(cliente, admin, "aplicar", armar(TODO))
    assert r.status_code == 400


def test_sin_permiso(cliente, crear_usuario, login):
    cajero = login(crear_usuario("cajero"))
    r = aplicar(cliente, cajero, TODO)
    assert r.status_code == 403

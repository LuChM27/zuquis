"""«Ver dónde se usa» (Entrega 3c): documentos donde se usa un registro, agrupados y paginados."""

import uuid

from tests.fixtures_encargos import crear_encargo, torta
from tests.fixtures_pedidos import tomar
from tests.fixtures_ventas import API, post
from tests.test_borrado_todo import (
    comprar,
    insumo_nuevo,
    preparado,
    solo_pastel,
    vender_a_domicilio,
    venta_simple,
)


def donde(cliente, headers, tipo, id_, modo=None):
    params = {"modo": modo} if modo else {}
    return cliente.get(f"{API}/borrado/{tipo}/{id_}/donde-se-usa", headers=headers, params=params)


def usos(cliente, headers, tipo, id_, modo=None) -> dict:
    r = donde(cliente, headers, tipo, id_, modo)
    assert r.status_code == 200, r.text
    return r.json()


def grupo(datos: dict, nombre: str) -> dict:
    return next(g for g in datos["grupos"] if g["grupo"] == nombre)


def claves(datos: dict) -> list[str]:
    return [g["grupo"] for g in datos["grupos"]]


def pagina(cliente, headers, tipo, id_, nombre, page, modo="directo"):
    return cliente.get(
        f"{API}/borrado/{tipo}/{id_}/donde-se-usa/{nombre}",
        headers=headers,
        params={"modo": modo, "page": page},
    )


def test_producto_una_venta_con_dos_lineas_sale_una_vez(
    cliente, admin, carta, metodos, caja_abierta
):
    croissant = carta["croissant"]
    venta = venta_simple(cliente, admin, metodos, [(croissant, 1), (croissant, 2)], 22500)
    datos = usos(cliente, admin, "productos", croissant["id"])
    ventas = grupo(datos, "ventas")
    assert ventas["cantidad"] == 1
    assert len(ventas["filas"]) == 1
    fila = ventas["filas"][0]
    assert fila["id"] == venta["id"]
    assert fila["numero"] == str(venta["numero"])
    assert fila["total"] == 22500


def test_insumo_lista_compras_y_recetas_vigentes(cliente, admin, carta, metodos, caja_abierta):
    cacao = insumo_nuevo(cliente, admin, "Cacao dónde")
    comprar(cliente, admin, cacao, "1000", 10000, metodo=metodos["Efectivo"])
    chocolate = preparado(
        cliente, admin, carta, "Chocolate dónde", [{"insumo_id": cacao["id"], "cantidad": "10"}]
    )
    datos = usos(cliente, admin, "insumos", cacao["id"])
    assert grupo(datos, "compras")["cantidad"] == 1
    recetas = grupo(datos, "recetas")
    assert recetas["cantidad"] == 1
    assert recetas["filas"][0]["id"] == chocolate["id"]
    assert recetas["filas"][0]["descripcion"] == "Chocolate dónde"
    assert recetas["filas"][0]["de"] == "producto"
    assert "lotes" in [c["etiqueta"] for c in datos["conteos"]]


def test_receta_vieja_no_cuenta(cliente, admin, carta):
    cacao = insumo_nuevo(cliente, admin, "Cacao viejo")
    chocolate = preparado(
        cliente, admin, carta, "Chocolate viejo", [{"insumo_id": cacao["id"], "cantidad": "10"}]
    )
    r = cliente.put(
        f"{API}/productos/{chocolate['id']}/receta",
        headers=admin,
        json={
            "rendimiento": "1",
            "items": [{"insumo_id": carta["insumos"]["Jarabe venta"], "cantidad": "5"}],
        },
    )
    assert r.status_code == 200, r.text
    assert "recetas" not in claves(usos(cliente, admin, "insumos", cacao["id"]))


def test_receta_de_adicion(cliente, admin, carta):
    helado = carta["insumos"]["Helado venta"]
    recetas = grupo(usos(cliente, admin, "insumos", helado), "recetas")
    assert [(f["id"], f["de"]) for f in recetas["filas"]] == [(carta["helado"]["id"], "adicion")]


def test_pedido_cobrado_sale_como_su_venta(cliente, admin, carta, metodos, caja_abierta):
    item = [{"producto_id": carta["pastel"]["id"], "cantidad": "1"}]
    abierto = tomar(cliente, admin, item, identificacion="Mesa 1").json()
    cobrado = tomar(cliente, admin, item, identificacion="Mesa 2").json()
    r = cliente.post(
        f"{API}/pedidos/{cobrado['id']}/cobrar",
        headers=admin | {"Idempotency-Key": str(uuid.uuid4())},
        json={"pagos": [{"metodo_pago_id": metodos["Efectivo"], "monto": 4500}]},
    )
    assert r.status_code == 201, r.text
    venta = r.json()
    datos = usos(cliente, admin, "productos", carta["pastel"]["id"])
    pedidos = grupo(datos, "pedidos")
    assert pedidos["cantidad"] == 1
    assert pedidos["filas"][0]["id"] == abierto["id"]
    assert pedidos["filas"][0]["abierto"] is True
    assert venta["id"] in [f["id"] for f in grupo(datos, "ventas")["filas"]]


def test_cliente_lista_ventas_y_encargos(cliente, admin, carta, metodos, cliente_a, caja_abierta):
    venta = solo_pastel(cliente, admin, carta, metodos, cliente_id=cliente_a["id"])
    e = crear_encargo(cliente, admin, torta(cliente_a["id"])).json()
    datos = usos(cliente, admin, "clientes", cliente_a["id"])
    assert [f["id"] for f in grupo(datos, "ventas")["filas"]] == [venta["id"]]
    encargo = grupo(datos, "encargos")["filas"][0]
    assert encargo["id"] == e["id"]
    assert encargo["dia"] == "2026-10-16"


def test_proveedor_lista_compras_y_gastos(cliente, admin, carta, metodos, caja_abierta):
    proveedor = post(cliente, admin, "/proveedores", {"nombre": "Proveedor dónde"})
    cacao = insumo_nuevo(cliente, admin, "Cacao proveedor dónde")
    compra = comprar(cliente, admin, cacao, "500", 5000, proveedor=proveedor)
    cats = cliente.get(f"{API}/categorias-gasto", headers=admin).json()
    cat = next(c for c in cats if not c["sistema"])
    gasto = post(
        cliente,
        admin,
        "/gastos",
        {
            "categoria_id": cat["id"],
            "descripcion": "Transporte",
            "monto": 8000,
            "metodo_pago_id": metodos["Efectivo"],
            "fuente": "caja",
            "proveedor_id": proveedor["id"],
        },
    )
    datos = usos(cliente, admin, "proveedores", proveedor["id"])
    assert [f["id"] for f in grupo(datos, "compras")["filas"]] == [compra["id"]]
    gastos = grupo(datos, "gastos")["filas"]
    assert [(f["id"], f["descripcion"], f["total"]) for f in gastos] == [
        (gasto["id"], "Transporte", 8000)
    ]


def test_domiciliario_lista_ventas_de_sus_domicilios(
    cliente, admin, carta, metodos, domiciliario, caja_abierta
):
    venta = vender_a_domicilio(cliente, admin, carta, metodos, domiciliario)
    datos = usos(cliente, admin, "domiciliarios", domiciliario["id"])
    assert [f["id"] for f in grupo(datos, "ventas")["filas"]] == [venta["id"]]


def test_categoria_lista_productos(cliente, admin, carta):
    datos = usos(cliente, admin, "categorias", carta["pastel"]["categoria_id"])
    productos = grupo(datos, "productos")
    assert [(f["id"], f["descripcion"]) for f in productos["filas"]] == [
        (carta["pastel"]["id"], "Pastel de pollo")
    ]


def test_metodo_lista_cierres_de_movimientos_sueltos(cliente, admin, carta, metodos, caja_abierta):
    r = cliente.post(
        f"{API}/caja/movimientos",
        headers=admin,
        json={
            "tipo": "entrada_manual",
            "metodo_pago_id": metodos["Nequi"],
            "monto": 5000,
            "motivo": "Cambio",
        },
    )
    assert r.status_code == 201, r.text
    datos = usos(cliente, admin, "metodos-pago", metodos["Nequi"])
    cierres = grupo(datos, "cierres")
    sesion = cliente.get(f"{API}/caja/actual", headers=admin).json()["sesion"]["id"]
    assert [f["id"] for f in cierres["filas"]] == [sesion]
    assert cierres["filas"][0]["fecha"] is not None


def test_usuario_solo_conteos(cliente, admin, carta, metodos, caja_abierta, crear_usuario, login):
    cajero = crear_usuario("cajero")
    login(cajero)  # entrar deja sesiones: cuenta como uso
    datos = usos(cliente, admin, "usuarios", cajero.id)
    assert datos["grupos"] == []
    assert datos["conteos"] != []


def test_paginas_de_20_sin_repetir(cliente, admin, carta, metodos, caja_abierta, db):
    ids = []
    for _ in range(25):
        ids.append(venta_simple(cliente, admin, metodos, [(carta["soda"], 1)], 12000)["id"])
    datos = usos(cliente, admin, "productos", carta["soda"]["id"])
    ventas = grupo(datos, "ventas")
    assert ventas["cantidad"] == 25
    assert len(ventas["filas"]) == 20
    r = pagina(cliente, admin, "productos", carta["soda"]["id"], "ventas", 2)
    assert r.status_code == 200, r.text
    segunda = r.json()
    assert segunda["page"] == 2
    assert segunda["cantidad"] == 25
    assert len(segunda["filas"]) == 5
    vistas = [f["id"] for f in ventas["filas"] + segunda["filas"]]
    assert sorted(vistas) == sorted(ids)
    numeros = [int(f["numero"]) for f in ventas["filas"] + segunda["filas"]]
    assert numeros == sorted(numeros, reverse=True)


def test_grupo_desconocido_404(cliente, admin, carta):
    r = pagina(cliente, admin, "productos", carta["soda"]["id"], "lotes", 1)
    assert r.status_code == 404
    assert r.json()["codigo"] == "GRUPO_DESCONOCIDO"


def test_tipo_desconocido_404(cliente, admin):
    r = donde(cliente, admin, "ventas", uuid.uuid4())
    assert r.status_code == 404
    assert r.json()["codigo"] == "TIPO_DESCONOCIDO"


def test_registro_borrado_404(cliente, admin):
    i = insumo_nuevo(cliente, admin, "Insumo que se va")
    r = cliente.delete(
        f"{API}/borrado/insumos/{i['id']}", headers=admin, params={"modo": "definitivo"}
    )
    assert r.status_code == 204, r.text
    r = donde(cliente, admin, "insumos", i["id"])
    assert r.status_code == 404
    assert r.json()["codigo"] == "NO_EXISTE"


def test_sin_permiso_403(cliente, admin, carta, crear_usuario, login):
    cajero = login(crear_usuario("cajero"))
    r = donde(cliente, cajero, "productos", carta["soda"]["id"])
    assert r.status_code == 403


# --- Con todo su historial (Task 3) -------------------------------------------------------------


def coincide_con_impacto_todo(cliente, headers, tipo, id_) -> dict:
    r = cliente.get(f"{API}/borrado/{tipo}/{id_}/impacto-todo", headers=headers)
    assert r.status_code == 200, r.text
    esperado_ = {d["tipo"]: d["cantidad"] for d in r.json()["documentos"]}
    datos = usos(cliente, headers, tipo, id_, modo="todo")
    assert {g["grupo"]: g["cantidad"] for g in datos["grupos"]} == esperado_
    assert datos["conteos"] == []
    return datos


def test_todo_coincide_con_impacto_todo(cliente, admin, carta, metodos, caja_abierta):
    item = [{"producto_id": carta["pastel"]["id"], "cantidad": "1"}]
    tomar(cliente, admin, item, identificacion="Mesa 1")
    cobrado = tomar(cliente, admin, item, identificacion="Mesa 2").json()
    r = cliente.post(
        f"{API}/pedidos/{cobrado['id']}/cobrar",
        headers=admin | {"Idempotency-Key": str(uuid.uuid4())},
        json={"pagos": [{"metodo_pago_id": metodos["Efectivo"], "monto": 4500}]},
    )
    assert r.status_code == 201, r.text
    datos = coincide_con_impacto_todo(cliente, admin, "productos", carta["pastel"]["id"])
    pedidos = {f["id"]: f for f in grupo(datos, "pedidos")["filas"]}
    assert pedidos[cobrado["id"]]["abierto"] is False
    assert pedidos[cobrado["id"]]["venta_numero"] == str(r.json()["numero"])


def test_todo_con_gastos_compuestos(cliente, admin, metodos, arriendo_cat, caja_abierta):
    from tests.fixtures_compuestos import crear_compuesto

    r = crear_compuesto(cliente, admin, arriendo_cat)
    assert r.status_code == 201, r.text
    datos = coincide_con_impacto_todo(cliente, admin, "categorias-gasto", arriendo_cat)
    assert grupo(datos, "compuestos")["filas"][0]["descripcion"] == "Arriendo diciembre"


def test_todo_pagina_con_el_mismo_conjunto(cliente, admin, carta, metodos, caja_abierta):
    item = [{"producto_id": carta["pastel"]["id"], "cantidad": "1"}]
    cobrado = tomar(cliente, admin, item).json()
    r = cliente.post(
        f"{API}/pedidos/{cobrado['id']}/cobrar",
        headers=admin | {"Idempotency-Key": str(uuid.uuid4())},
        json={"pagos": [{"metodo_pago_id": metodos["Efectivo"], "monto": 4500}]},
    )
    assert r.status_code == 201, r.text
    directo = pagina(cliente, admin, "productos", carta["pastel"]["id"], "pedidos", 1).json()
    todo = pagina(cliente, admin, "productos", carta["pastel"]["id"], "pedidos", 1, "todo").json()
    assert (directo["cantidad"], todo["cantidad"]) == (0, 1)


def test_todo_en_usuarios_409(cliente, admin, crear_usuario, login):
    u = crear_usuario("cajero")
    login(u)
    r = donde(cliente, admin, "usuarios", u.id, modo="todo")
    assert r.status_code == 409
    assert r.json()["codigo"] == "NO_SE_PUEDE_BORRAR"


def test_el_aviso_cuenta_documentos_como_la_lista(cliente, admin, carta, metodos, caja_abierta):
    croissant = carta["croissant"]
    venta_simple(cliente, admin, metodos, [(croissant, 1), (croissant, 2)], 22500)
    r = cliente.get(f"{API}/borrado/productos/{croissant['id']}/impacto", headers=admin)
    assert r.status_code == 200, r.text
    usos_aviso = {u["etiqueta"]: u["cantidad"] for u in r.json()["usos"]}
    assert usos_aviso["ventas"] == 1
    assert r.json()["en_uso"] is True


def test_pedido_cancelado_no_se_lista(cliente, admin, carta, caja_abierta):
    item = [{"producto_id": carta["pastel"]["id"], "cantidad": "1"}]
    p = tomar(cliente, admin, item).json()
    r = cliente.post(
        f"{API}/pedidos/{p['id']}/cancelar",
        headers=admin,
        json={"motivo": "Se fueron sin pedir", "destino": "inventario"},
    )
    assert r.status_code == 200, r.text
    assert "pedidos" not in claves(usos(cliente, admin, "productos", carta["pastel"]["id"]))

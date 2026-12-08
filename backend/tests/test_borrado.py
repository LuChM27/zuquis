"""Borrar registros: definitivo si nunca se usaron, o manteniendo el historial (Entrega 3a)."""

from tests.fixtures_ventas import API


def insumo(cliente, admin, nombre="Azúcar glas"):
    r = cliente.post(f"{API}/insumos", headers=admin, json={"nombre": nombre, "unidad_base": "g"})
    assert r.status_code == 201, r.text
    return r.json()


def impacto(cliente, headers, tipo, id_):
    return cliente.get(f"{API}/borrado/{tipo}/{id_}/impacto", headers=headers)


def borrar(cliente, headers, tipo, id_, modo):
    return cliente.delete(f"{API}/borrado/{tipo}/{id_}", headers=headers, params={"modo": modo})


def test_insumo_sin_uso_se_borra_de_verdad(cliente, admin):
    i = insumo(cliente, admin)
    r = impacto(cliente, admin, "insumos", i["id"])
    assert r.status_code == 200, r.text
    assert r.json() == {"nombre": "Azúcar glas", "usos": [], "en_uso": False}
    assert borrar(cliente, admin, "insumos", i["id"], "definitivo").status_code == 204
    assert impacto(cliente, admin, "insumos", i["id"]).status_code == 404


def test_insumo_en_receta_no_se_borra_definitivo(cliente, admin, carta):
    # La carta de pruebas tiene recetas: algún insumo suyo está en uso.
    insumos = cliente.get(f"{API}/insumos", headers=admin).json()
    harina = next(
        x for x in insumos if impacto(cliente, admin, "insumos", x["id"]).json()["en_uso"]
    )
    datos = impacto(cliente, admin, "insumos", harina["id"]).json()
    assert datos["en_uso"] is True
    assert any(u["etiqueta"] == "recetas" and u["cantidad"] > 0 for u in datos["usos"])
    r = borrar(cliente, admin, "insumos", harina["id"], "definitivo")
    assert r.status_code == 409
    assert r.json()["codigo"] == "EN_USO"


def test_mantener_oculta_y_desactiva(cliente, admin):
    i = insumo(cliente, admin, "Colorante viejo")
    assert borrar(cliente, admin, "insumos", i["id"], "mantener").status_code == 204
    todos = cliente.get(f"{API}/insumos", headers=admin, params={"incluir_inactivos": True}).json()
    assert i["id"] not in [x["id"] for x in todos]


def test_cajero_no_puede_borrar(cliente, admin, crear_usuario, login):
    i = insumo(cliente, admin)
    cajero = login(crear_usuario("cajero"))
    assert borrar(cliente, cajero, "insumos", i["id"], "definitivo").status_code == 403
    assert impacto(cliente, cajero, "insumos", i["id"]).status_code == 403


def test_no_se_borra_el_propio_usuario(cliente, admin):
    yo = cliente.get(f"{API}/auth/me", headers=admin).json()["usuario"]
    r = borrar(cliente, admin, "usuarios", yo["id"], "mantener")
    assert r.status_code == 409
    assert r.json()["codigo"] == "NO_SE_PUEDE_BORRAR"


def test_categoria_de_gasto_del_sistema_no_se_borra(cliente, admin):
    cats = cliente.get(f"{API}/categorias-gasto", headers=admin).json()
    sistema = next(c for c in cats if c["sistema"])
    r = borrar(cliente, admin, "categorias-gasto", sistema["id"], "mantener")
    assert r.status_code == 409


def test_tipo_desconocido_404(cliente, admin):
    i = insumo(cliente, admin)
    assert borrar(cliente, admin, "ventas", i["id"], "definitivo").status_code == 404


def test_borrado_queda_en_auditoria(cliente, admin):
    i = insumo(cliente, admin, "Para auditar")
    borrar(cliente, admin, "insumos", i["id"], "definitivo")
    eventos = cliente.get(f"{API}/auditoria", headers=admin, params={"entidad_id": i["id"]}).json()[
        "items"
    ]
    assert any(e["accion"] == "borrar" for e in eventos)


def test_un_oculto_no_ocupa_su_nombre(cliente, admin):
    i = insumo(cliente, admin, "Harina vieja")
    assert borrar(cliente, admin, "insumos", i["id"], "mantener").status_code == 204
    r = cliente.post(
        f"{API}/insumos", headers=admin, json={"nombre": "Harina vieja", "unidad_base": "g"}
    )
    assert r.status_code == 201, r.text


def test_un_usuario_que_ya_entro_cuenta_como_usado(cliente, admin, crear_usuario, login):
    u = crear_usuario("cajero")
    login(u)
    datos = impacto(cliente, admin, "usuarios", str(u.id)).json()
    assert datos["en_uso"] is True


def test_borrar_usuarios_y_sedes_pide_sus_permisos(cliente, admin, crear_usuario, db):
    from types import SimpleNamespace

    from app.modules.borrado import service
    from app.shared.errores import ErrorNegocio
    from tests.conftest import SEDE_PRINCIPAL

    otro = crear_usuario("cajero")
    solo_borra = SimpleNamespace(
        usuario_id=None, sede_id=SEDE_PRINCIPAL, permisos={"registros.borrar"}
    )
    try:
        service.borrar(db, solo_borra, "usuarios", otro.id, "mantener")
    except ErrorNegocio as e:
        assert e.codigo == "SIN_PERMISO"
    else:
        raise AssertionError("debió pedir usuarios.gestionar")


def test_lo_oculto_no_se_edita_por_su_direccion(cliente, admin):
    i = insumo(cliente, admin, "Oculto")
    borrar(cliente, admin, "insumos", i["id"], "mantener")
    r = cliente.patch(f"{API}/insumos/{i['id']}", headers=admin, json={"activo": True})
    assert r.status_code == 404


def test_ocultar_un_usuario_cierra_sus_sesiones(cliente, admin, crear_usuario, login, db):
    from sqlalchemy import select

    from app.modules.auth.models import SesionRefresh

    u = crear_usuario("cajero")
    login(u)
    borrar(cliente, admin, "usuarios", str(u.id), "mantener")
    vivas = db.scalars(
        select(SesionRefresh).where(
            SesionRefresh.usuario_id == u.id, SesionRefresh.revocado_en.is_(None)
        )
    ).all()
    assert vivas == []

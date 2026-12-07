"""Cola de impresión para la impresora POS: lo que piden los usuarios (#63)."""

import uuid

import pytest
from sqlalchemy import select

from app.core.deps import Contexto
from app.modules.impresion.models import TrabajoImpresion
from app.modules.ventas import service as ventas
from app.modules.ventas import ticket
from tests.conftest import SEDE_PRINCIPAL
from tests.fixtures_ventas import API, vender, venta_mockup
from tests.test_escpos import SIN_CUCHILLA

pytestmark = pytest.mark.usefixtures("caja_abierta")


@pytest.fixture
def venta(cliente, admin, carta, metodos):
    datos = venta_mockup(carta, metodos)
    datos["pagos"] = [{"metodo_pago_id": metodos["Efectivo"], "monto": 48500, "recibido": 50000}]
    return vender(cliente, admin, datos).json()


def encolar(cliente, headers, tipo, referencia_id=None, clave=None):
    return cliente.post(
        f"{API}/impresion/trabajos",
        headers=headers | {"Idempotency-Key": clave or str(uuid.uuid4())},
        json={"tipo": tipo, "referencia_id": referencia_id},
    )


def test_encolar_comprobante_guarda_el_ticket(cliente, admin, db, venta):
    cliente.patch(f"{API}/configuracion", headers=admin, json={"impresora": {"papel": "58mm"}})
    r = encolar(cliente, admin, "comprobante", venta["id"])
    assert r.status_code == 201, r.text
    assert r.json()["estado"] == "pendiente"
    trabajo = db.get(TrabajoImpresion, uuid.UUID(r.json()["id"]))
    ctx = Contexto(usuario_id=None, sede_id=SEDE_PRINCIPAL)
    v = ventas.salida(db, ventas.obtener(db, ctx, uuid.UUID(venta["id"])))
    assert trabajo.contenido == ticket.comprobante(db, ctx, v, "58mm", 19)


def test_copias_repite_el_ticket(cliente, admin, db, venta):
    cliente.patch(f"{API}/configuracion", headers=admin, json={"impresora": {"copias": 2}})
    r = encolar(cliente, admin, "comprobante", venta["id"])
    contenido = db.get(TrabajoImpresion, uuid.UUID(r.json()["id"])).contenido
    mitad = len(contenido) // 2
    assert contenido[:mitad] == contenido[mitad:]


def test_doble_toque_un_solo_trabajo(cliente, admin, db, venta):
    clave = str(uuid.uuid4())
    a = encolar(cliente, admin, "comprobante", venta["id"], clave)
    b = encolar(cliente, admin, "comprobante", venta["id"], clave)
    assert a.json()["id"] == b.json()["id"]
    assert len(db.scalars(select(TrabajoImpresion)).all()) == 1


def test_sin_idempotency_key_se_rechaza(cliente, admin, venta):
    r = cliente.post(
        f"{API}/impresion/trabajos",
        headers=admin,
        json={"tipo": "comprobante", "referencia_id": venta["id"]},
    )
    assert r.status_code == 400, r.text


def test_sin_permiso_403(cliente, crear_usuario, login, venta):
    cocina = login(crear_usuario("produccion"))
    assert encolar(cliente, cocina, "comprobante", venta["id"]).status_code == 403


def test_referencia_de_otra_sede_404(cliente, crear_usuario, login, db, venta):
    from app.modules.configuracion.models import Sede

    otra = Sede(nombre="Sede Norte")
    db.add(otra)
    db.commit()
    headers = login(crear_usuario("admin", sede_id=otra.id), sede_id=otra.id)
    assert encolar(cliente, headers, "comprobante", venta["id"]).status_code == 404


def test_comprobante_sin_referencia_422(cliente, admin):
    assert encolar(cliente, admin, "comprobante").status_code == 422


def test_cierre_se_encola(cliente, admin, metodos):
    cliente.post(
        f"{API}/caja/cerrar",
        headers=admin,
        json={"contado": [{"metodo_pago_id": metodos["Efectivo"], "contado": 100000}]},
    )
    sesion = cliente.get(f"{API}/caja/sesiones", headers=admin).json()["items"][0]
    r = encolar(cliente, admin, "cierre", sesion["id"])
    assert r.status_code == 201, r.text


def test_prueba_solo_config(cliente, admin, crear_usuario, login):
    assert encolar(cliente, admin, "prueba").status_code == 201
    cajero = login(crear_usuario("cajero"))
    assert encolar(cliente, cajero, "prueba").status_code == 403


def test_consultar_trabajo(cliente, admin, venta):
    trabajo = encolar(cliente, admin, "comprobante", venta["id"]).json()
    r = cliente.get(f"{API}/impresion/trabajos/{trabajo['id']}", headers=admin)
    assert r.status_code == 200
    assert r.json()["estado"] == "pendiente"
    assert "contenido" not in r.json()


def test_reintentar_solo_desde_fallido(cliente, admin, db, venta):
    trabajo = encolar(cliente, admin, "comprobante", venta["id"]).json()
    url = f"{API}/impresion/trabajos/{trabajo['id']}/reintentar"
    assert cliente.post(url, headers=admin).status_code == 409
    fila = db.get(TrabajoImpresion, uuid.UUID(trabajo["id"]))
    fila.estado, fila.intentos, fila.ultimo_error = "fallido", 3, "Sin papel"
    db.commit()
    r = cliente.post(url, headers=admin)
    assert r.status_code == 200, r.text
    assert (r.json()["estado"], r.json()["intentos"]) == ("pendiente", 0)


def test_config_impresora_valida(cliente, admin):
    r = cliente.patch(f"{API}/configuracion", headers=admin, json={"impresora": {"papel": "70mm"}})
    assert r.status_code == 422
    defecto = cliente.get(f"{API}/configuracion", headers=admin).json()["impresora"]
    assert defecto == {
        "papel": "80mm",
        "copias": 1,
        "imprimir_al_cobrar": False,
        "tabla_caracteres": 19,
        "cortar_papel": True,
    }


def test_sin_cuchilla_ningun_ticket_corta(cliente, admin, db, venta):
    cliente.patch(
        f"{API}/configuracion", headers=admin, json={"impresora": {"cortar_papel": False}}
    )
    for tipo, ref in (("comprobante", venta["id"]), ("prueba", None)):
        r = encolar(cliente, admin, tipo, ref)
        assert r.status_code == 201, r.text
        contenido = db.get(TrabajoImpresion, uuid.UUID(r.json()["id"])).contenido
        assert b"V" not in contenido
        assert contenido.endswith(SIN_CUCHILLA)


def test_cierre_ajeno_no_se_consulta_ni_reintenta(cliente, admin, crear_usuario, login, metodos):
    """Un cajero no ve, ni reimprime, el cierre de una caja que no fue suya."""
    cliente.post(
        f"{API}/caja/cerrar",
        headers=admin,
        json={"contado": [{"metodo_pago_id": metodos["Efectivo"], "contado": 100000}]},
    )
    sesion = cliente.get(f"{API}/caja/sesiones", headers=admin).json()["items"][0]
    trabajo = encolar(cliente, admin, "cierre", sesion["id"]).json()
    otro = login(crear_usuario("cajero"))
    assert cliente.get(f"{API}/impresion/trabajos/{trabajo['id']}", headers=otro).status_code == 404
    url = f"{API}/impresion/trabajos/{trabajo['id']}/reintentar"
    assert cliente.post(url, headers=otro).status_code == 404


def test_comprobante_se_consulta_con_permiso_de_ventas(cliente, admin, crear_usuario, login, venta):
    trabajo = encolar(cliente, admin, "comprobante", venta["id"]).json()
    cajero = login(crear_usuario("cajero"))
    assert (
        cliente.get(f"{API}/impresion/trabajos/{trabajo['id']}", headers=cajero).status_code == 200
    )


def test_purga_quita_el_contenido_de_lo_impreso_hace_un_mes(cliente, admin, db, venta):
    from datetime import timedelta

    from app.modules.impresion.service import purgar_contenido_viejo
    from app.shared.fechas import ahora

    viejo = encolar(cliente, admin, "comprobante", venta["id"]).json()
    nuevo = encolar(cliente, admin, "comprobante", venta["id"]).json()
    for t, dias in ((viejo, 31), (nuevo, 1)):
        fila = db.get(TrabajoImpresion, uuid.UUID(t["id"]))
        fila.estado, fila.impreso_en = "impreso", ahora() - timedelta(days=dias)
        fila.creado_en = ahora() - timedelta(days=dias)
    db.commit()
    assert purgar_contenido_viejo(db) == 1
    assert db.get(TrabajoImpresion, uuid.UUID(viejo["id"])).contenido == b""
    assert db.get(TrabajoImpresion, uuid.UUID(nuevo["id"])).contenido != b""
    # El registro queda: nada se borra.
    assert cliente.get(f"{API}/impresion/trabajos/{viejo['id']}", headers=admin).status_code == 200

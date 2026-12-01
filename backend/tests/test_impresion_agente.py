"""Programas de impresión: token, tomar trabajos e informar el resultado (#63)."""

import base64
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import engine
from app.core.seguridad import hash_refresh
from app.modules.impresion import service
from app.modules.impresion.models import AgenteImpresion, TrabajoImpresion
from app.shared.fechas import ahora
from tests.fixtures_ventas import API


def encolar_prueba(cliente, admin) -> str:
    r = cliente.post(
        f"{API}/impresion/trabajos",
        headers=admin | {"Idempotency-Key": str(uuid.uuid4())},
        json={"tipo": "prueba"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture
def agente(cliente, admin) -> dict:
    r = cliente.post(f"{API}/impresion/agentes", headers=admin, json={"nombre": "PC de caja"})
    assert r.status_code == 201, r.text
    return r.json()


def tomar(cliente, agente):
    return cliente.post(
        f"{API}/impresion/agente/siguiente", headers={"X-Agente-Token": agente["token"]}
    )


def informar(cliente, agente, trabajo_id, ok=True, error=None):
    return cliente.post(
        f"{API}/impresion/agente/trabajos/{trabajo_id}/resultado",
        headers={"X-Agente-Token": agente["token"]},
        json={"ok": ok, "error": error},
    )


def test_token_se_muestra_una_vez(cliente, admin, db, agente):
    assert len(agente["token"]) >= 40
    lista = cliente.get(f"{API}/impresion/agentes", headers=admin).json()
    assert [a["nombre"] for a in lista] == ["PC de caja"]
    assert "token" not in lista[0]
    guardado = db.get(AgenteImpresion, uuid.UUID(agente["id"]))
    assert guardado.token_hash == hash_refresh(agente["token"])


def test_gestion_solo_config(cliente, crear_usuario, login):
    cajero = login(crear_usuario("cajero"))
    r = cliente.post(f"{API}/impresion/agentes", headers=cajero, json={"nombre": "X"})
    assert r.status_code == 403


def test_agente_toma_en_orden_y_204_si_no_hay(cliente, admin, agente):
    assert tomar(cliente, agente).status_code == 204
    primero = encolar_prueba(cliente, admin)
    encolar_prueba(cliente, admin)
    r = tomar(cliente, agente)
    assert r.status_code == 200, r.text
    assert r.json()["id"] == primero
    assert base64.b64decode(r.json()["contenido_b64"]).startswith(b"\x1b@")
    estado = cliente.get(f"{API}/impresion/trabajos/{primero}", headers=admin).json()["estado"]
    assert estado == "imprimiendo"


def test_impreso_ok(cliente, admin, agente):
    trabajo = encolar_prueba(cliente, admin)
    tomar(cliente, agente)
    assert informar(cliente, agente, trabajo).status_code == 200
    r = cliente.get(f"{API}/impresion/trabajos/{trabajo}", headers=admin).json()
    assert r["estado"] == "impreso" and r["impreso_en"]


def test_resultado_de_trabajo_no_tomado_409(cliente, admin, agente):
    trabajo = encolar_prueba(cliente, admin)
    assert informar(cliente, agente, trabajo).status_code == 409


def test_error_reintenta_y_al_tercero_falla(cliente, admin, db, agente):
    trabajo = encolar_prueba(cliente, admin)
    fila = db.get(TrabajoImpresion, uuid.UUID(trabajo))
    for intento in (1, 2):
        assert tomar(cliente, agente).status_code == 200
        informar(cliente, agente, trabajo, ok=False, error="Sin papel")
        db.refresh(fila)
        assert (fila.estado, fila.intentos, fila.ultimo_error) == (
            "pendiente",
            intento,
            "Sin papel",
        )
        # Espera 15 s antes de volver a intentarlo.
        assert fila.disponible_desde > ahora() + timedelta(seconds=10)
        assert tomar(cliente, agente).status_code == 204
        fila.disponible_desde = ahora() - timedelta(seconds=1)
        db.commit()
    tomar(cliente, agente)
    informar(cliente, agente, trabajo, ok=False, error="x" * 500)
    db.refresh(fila)
    assert (fila.estado, fila.intentos, len(fila.ultimo_error)) == ("fallido", 3, 200)


def test_trabajo_colgado_vuelve_a_los_60s(cliente, admin, db, agente):
    trabajo = encolar_prueba(cliente, admin)
    tomar(cliente, agente)
    assert tomar(cliente, agente).status_code == 204
    fila = db.get(TrabajoImpresion, uuid.UUID(trabajo))
    fila.tomado_en = ahora() - timedelta(seconds=61)
    db.commit()
    r = tomar(cliente, agente)
    assert r.status_code == 200 and r.json()["id"] == trabajo


def test_token_invalido_o_revocado_401(cliente, admin, agente):
    assert tomar(cliente, {"token": "inventado"}).status_code == 401
    r = cliente.post(f"{API}/impresion/agentes/{agente['id']}/revocar", headers=admin)
    assert r.status_code == 200
    assert tomar(cliente, agente).status_code == 401
    lista = cliente.get(f"{API}/impresion/agentes", headers=admin).json()
    assert lista[0]["revocado"] is True


def test_token_otra_sede_no_ve_trabajos(cliente, admin, crear_usuario, login, db):
    from app.modules.configuracion.models import Sede

    encolar_prueba(cliente, admin)
    otra = Sede(nombre="Sede Norte")
    db.add(otra)
    db.commit()
    admin_norte = login(crear_usuario("admin", sede_id=otra.id), sede_id=otra.id)
    r = cliente.post(f"{API}/impresion/agentes", headers=admin_norte, json={"nombre": "Norte"})
    assert tomar(cliente, r.json()).status_code == 204


def test_conectado_segun_ultimo_contacto(cliente, admin, db, agente):
    fila = db.get(AgenteImpresion, uuid.UUID(agente["id"]))
    fila.ultimo_contacto = ahora() - timedelta(seconds=9)
    db.commit()
    assert cliente.get(f"{API}/impresion/agentes", headers=admin).json()[0]["conectado"] is True
    fila.ultimo_contacto = ahora() - timedelta(seconds=11)
    db.commit()
    assert cliente.get(f"{API}/impresion/agentes", headers=admin).json()[0]["conectado"] is False
    tomar(cliente, agente)
    assert cliente.get(f"{API}/impresion/agentes", headers=admin).json()[0]["conectado"] is True


def test_dos_tomas_simultaneas_un_solo_ganador():
    """Dos programas (o dos consultas) a la vez: solo uno recibe el trabajo."""
    sede = uuid.uuid4()
    with Session(engine) as prep:
        from app.modules.configuracion.models import Sede

        prep.add(Sede(id=sede, nombre=f"Concurrencia {sede.hex[:6]}"))
        prep.flush()
        a = AgenteImpresion(sede_id=sede, nombre="A", token_hash=uuid.uuid4().hex)
        b = AgenteImpresion(sede_id=sede, nombre="B", token_hash=uuid.uuid4().hex)
        prep.add_all([a, b])
        prep.add(TrabajoImpresion(sede_id=sede, tipo="prueba", contenido=b"x", estado="pendiente"))
        prep.commit()
        ids = (a.id, b.id)
    try:
        with Session(engine) as s1, Session(engine) as s2:
            uno = service.tomar_siguiente(s1, s1.get(AgenteImpresion, ids[0]))
            dos = service.tomar_siguiente(s2, s2.get(AgenteImpresion, ids[1]))
            assert (uno is None) != (dos is None)
            s1.rollback()
            s2.rollback()
    finally:
        with Session(engine) as limpiar:
            for modelo in (TrabajoImpresion, AgenteImpresion):
                for fila in limpiar.scalars(select(modelo).where(modelo.sede_id == sede)):
                    limpiar.delete(fila)
            limpiar.flush()
            limpiar.execute(Sede.__table__.delete().where(Sede.id == sede))
            limpiar.commit()


def test_trabajo_viejo_en_cola_vence_y_no_se_imprime(cliente, admin, db, agente):
    """Si el PC estuvo apagado, al volver no salen los tickets de hace horas."""
    trabajo = encolar_prueba(cliente, admin)
    fila = db.get(TrabajoImpresion, uuid.UUID(trabajo))
    fila.creado_en = fila.disponible_desde = ahora() - timedelta(minutes=11)
    db.commit()
    assert tomar(cliente, agente).status_code == 204
    db.refresh(fila)
    assert (fila.estado, fila.ultimo_error) == (
        "fallido",
        "Venció en la cola: no se imprimió a tiempo.",
    )
    # Reintentar lo vuelve a poner en la cola y ya no vence de inmediato.
    assert (
        cliente.post(f"{API}/impresion/trabajos/{trabajo}/reintentar", headers=admin).status_code
        == 200
    )
    assert tomar(cliente, agente).status_code == 200


def test_trabajo_que_cuelga_siempre_termina_fallido(cliente, admin, db, agente):
    """Si el programa se cae cada vez que lo imprime, no se reintenta sin fin."""
    trabajo = encolar_prueba(cliente, admin)
    fila = db.get(TrabajoImpresion, uuid.UUID(trabajo))
    for _ in range(3):
        assert tomar(cliente, agente).status_code == 200
        fila.tomado_en = ahora() - timedelta(seconds=61)
        db.commit()
    assert tomar(cliente, agente).status_code == 204
    db.refresh(fila)
    assert fila.estado == "fallido"
    assert fila.intentos == 3
    assert "dejó de responder" in fila.ultimo_error

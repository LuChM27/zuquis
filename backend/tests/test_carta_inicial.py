"""Carta inicial del menú del local: la carga el instalador solo al instalar desde cero."""

import uuid

from sqlalchemy import func, select

from app.core.deps import Contexto
from app.modules.carta.inicial import ADICIONES, PRODUCTOS, cargar_carta_inicial
from app.modules.carta.models import Modificador, Producto
from tests.conftest import SEDE_PRINCIPAL

API = "/api/v1"


def _ctx(crear_usuario) -> Contexto:
    return Contexto(usuario_id=crear_usuario("admin").id, sede_id=SEDE_PRINCIPAL)


def _contar(db, modelo) -> int:
    return db.scalar(
        select(func.count()).select_from(modelo).where(modelo.sede_id == SEDE_PRINCIPAL)
    )


def test_carga_todos_los_productos_y_adiciones_del_menu(cliente, admin, db, crear_usuario):
    assert cargar_carta_inicial(db, _ctx(crear_usuario)) == (len(PRODUCTOS), len(ADICIONES))
    db.commit()
    productos = {p["nombre"]: p for p in cliente.get(f"{API}/productos", headers=admin).json()}
    assert len(productos) == len(PRODUCTOS)
    assert productos["Palito de queso"]["precio"] == 2500
    assert productos["Agua Brisa pequeña"]["precio"] == 1500
    cafe = productos["Capuchino"]
    assert {m["nombre"] for m in cafe["modificadores"]} == {"Amaretto", "Vainilla"}
    categorias = {
        c["id"]: c["nombre"] for c in cliente.get(f"{API}/categorias", headers=admin).json()
    }
    assert categorias[cafe["categoria_id"]] == "Bebidas calientes"
    # Nada se crea sin precio ni con el «Disponible» del menú.
    assert "Torta del día" not in productos and "Postre del día" not in productos


def test_no_carga_nada_si_ya_hay_productos(db, crear_usuario):
    ctx = _ctx(crear_usuario)
    cargar_carta_inicial(db, ctx)
    db.commit()
    producto = db.scalar(select(Producto).where(Producto.nombre == "Palito de queso"))
    producto.precio = 3000
    db.commit()
    assert cargar_carta_inicial(db, ctx) is None
    assert _contar(db, Producto) == len(PRODUCTOS)
    assert _contar(db, Modificador) == len(ADICIONES)
    db.refresh(producto)
    assert producto.precio == 3000


def test_no_carga_nada_si_ya_hay_adiciones(db, crear_usuario):
    ctx = _ctx(crear_usuario)
    db.add(Modificador(id=uuid.uuid4(), sede_id=SEDE_PRINCIPAL, nombre="Chispas", precio=1000))
    db.commit()
    assert cargar_carta_inicial(db, ctx) is None
    assert _contar(db, Producto) == 0


def test_los_nombres_no_se_repiten():
    nombres = [p.nombre for p in PRODUCTOS]
    assert len(nombres) == len(set(nombres))
    assert len({a.nombre for a in ADICIONES}) == len(ADICIONES)

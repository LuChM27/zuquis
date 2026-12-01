"""Ayudas para pedidos y comandas (#64), sobre la carta de fixtures_ventas."""

import uuid

from app.modules.usuarios.models import Rol, UsuarioRol
from tests.conftest import SEDE_PRINCIPAL
from tests.fixtures_ventas import API


def items_mesa(carta):
    """1 malteada con bola de helado y 2 pasteles de pollo: 16.000 + 5.000 + 9.000."""
    return [
        {
            "producto_id": carta["malteada"]["id"],
            "cantidad": "1",
            "modificador_ids": [carta["helado"]["id"]],
            "nota": "Sin crema",
        },
        {"producto_id": carta["pastel"]["id"], "cantidad": "2"},
    ]


def tomar(cliente, headers, items, identificacion="Mesa 4", clave=None, **extra):
    return cliente.post(
        f"{API}/pedidos",
        headers=headers | {"Idempotency-Key": clave or str(uuid.uuid4())},
        json={"identificacion": identificacion, "items": items} | extra,
    )


def agregar(cliente, headers, pedido_id, items):
    return cliente.post(
        f"{API}/pedidos/{pedido_id}/items",
        headers=headers | {"Idempotency-Key": str(uuid.uuid4())},
        json={"items": items},
    )


def quitar(cliente, headers, pedido_id, item_id, destino, motivo="Se equivocó de producto"):
    return cliente.post(
        f"{API}/pedidos/{pedido_id}/items/{item_id}/quitar",
        headers=headers,
        json={"motivo": motivo, "destino": destino},
    )


def usuario_con_permisos(db, crear_usuario, cliente, admin, permisos, nombre="Solo pedidos"):
    """Un usuario con un rol hecho a la medida (no un rol base)."""
    r = cliente.post(f"{API}/roles", headers=admin, json={"nombre": nombre, "permisos": permisos})
    assert r.status_code == 201, r.text
    usuario = crear_usuario()
    db.add(
        UsuarioRol(
            usuario_id=usuario.id,
            rol_id=db.get(Rol, uuid.UUID(r.json()["id"])).id,
            sede_id=SEDE_PRINCIPAL,
        )
    )
    db.commit()
    return usuario

"""Tickets de comprobante y de cierre de caja para la impresora POS (#63)."""

import uuid

import pytest

from app.core.deps import Contexto
from app.modules.caja import cierre
from app.modules.caja import ticket as ticket_caja
from app.modules.ventas import service
from app.modules.ventas import ticket as ticket_venta
from app.shared.pdf import pesos
from tests.conftest import SEDE_PRINCIPAL
from tests.fixtures_ventas import API, vender, venta_mockup
from tests.test_escpos import COMANDOS

pytestmark = pytest.mark.usefixtures("caja_abierta")
CTX = Contexto(usuario_id=None, sede_id=SEDE_PRINCIPAL)


def texto(datos: bytes) -> list[str]:
    return COMANDOS.sub("", datos.decode("cp858")).split("\n")


@pytest.fixture
def venta(cliente, admin, carta, metodos):
    datos = venta_mockup(carta, metodos)
    datos["pagos"] = [{"metodo_pago_id": metodos["Efectivo"], "monto": 48500, "recibido": 50000}]
    return vender(cliente, admin, datos).json()


def ticket_de(db, venta, papel="80mm"):
    v = service.salida(db, service.obtener(db, CTX, venta["id"]))
    return ticket_venta.comprobante(db, CTX, v, papel, 19)


def test_comprobante_80mm_trae_lo_de_la_venta(db, venta):
    datos = ticket_de(db, venta)
    lineas = texto(datos)
    completo = "\n".join(lineas)
    for t in (
        f"Comprobante n.º {venta['numero']:04d}",
        "Zuqui",
        "1 × Malteada de brownie",
        "+ Bola de helado",
        "Sin hielo",
        "$46.500",
        "Cambio",
        "$1.500",
        "recibido $50.000",
        "Documento interno, no es factura electrónica.",
    ):
        assert t in completo, t
    assert all(len(x) <= 48 for x in lineas)
    assert datos.endswith(b"\x1dV\x42\x00")


def test_comprobante_58mm_no_pasa_de_32(db, venta):
    assert all(len(x) <= 32 for x in texto(ticket_de(db, venta, "58mm")))


def test_comprobante_anulado_lo_dice(cliente, admin, db, venta):
    cliente.post(
        f"{API}/ventas/{venta['id']}/anular", headers=admin, json={"motivo": "Error de cobro"}
    )
    assert "ANULADA · Error de cobro" in "\n".join(texto(ticket_de(db, venta)))


def test_cierre_trae_arqueo_y_efectivo(cliente, admin, db, venta, metodos):
    cliente.post(
        f"{API}/caja/cerrar",
        headers=admin,
        json={
            "contado": [{"metodo_pago_id": metodos["Efectivo"], "contado": 100000}],
            "observacion": "Faltó plata",
        },
    )
    sesion = cliente.get(f"{API}/caja/sesiones", headers=admin).json()["items"][0]
    ctx = Contexto(usuario_id=None, sede_id=SEDE_PRINCIPAL, permisos=frozenset({"reportes.ver"}))
    d = cierre.detalle(db, ctx, uuid.UUID(sesion["id"]))
    lineas = texto(ticket_caja.cierre(db, CTX, d, "58mm", 19))
    completo = "\n".join(lineas)
    efectivo = next(a for a in d.arqueos if a.es_efectivo)
    assert "Resumen de caja" in completo
    assert "Efectivo" in completo
    assert pesos(efectivo.diferencia).replace("−", "-") in completo
    assert "Ventas en efectivo" in completo
    assert "Faltó plata" in completo
    assert all(len(x) <= 32 for x in lineas)


def test_comanda_cabe_en_58mm(cliente, admin, db, carta):
    from app.modules.pedidos import service as pedidos
    from app.modules.pedidos import ticket as ticket_pedido
    from tests.fixtures_pedidos import items_mesa, tomar

    p = tomar(cliente, admin, items_mesa(carta), "Mesa de la terraza junto a la ventana").json()
    comanda = pedidos.obtener(db, CTX, uuid.UUID(p["id"])).comandas[0]
    lineas = texto(ticket_pedido.comanda(db, CTX, comanda, "58mm", 19))
    assert all(len(linea) <= 32 for linea in lineas), [x for x in lineas if len(x) > 32]

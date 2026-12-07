"""Dirección del túnel de Cloudflare para el QR del celular, e IP real detrás del túnel (#70)."""

import asyncio
from types import SimpleNamespace

import httpx
import pytest
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.arranque import IPS_CONFIABLES
from app.modules.sistema import tunel

API = "/api/v1"


@pytest.fixture(autouse=True)
def _sin_cache():
    tunel._cache_clear()
    yield
    tunel._cache_clear()


def _responde(cuerpo: bytes):
    return lambda url, timeout: cuerpo


def test_toma_el_hostname_de_las_metricas(monkeypatch):
    monkeypatch.setattr(
        tunel, "_pedir_metricas", _responde(b'{"hostname":"abc-def.trycloudflare.com"}')
    )
    assert tunel.direccion() == "https://abc-def.trycloudflare.com"


def test_pide_la_pagina_quicktunnel_de_127(monkeypatch):
    vistas = []

    def pedir(url, timeout):
        vistas.append((url, timeout))
        return b'{"hostname":"x.trycloudflare.com"}'

    monkeypatch.setattr(tunel, "_pedir_metricas", pedir)
    tunel.direccion()
    assert vistas == [("http://127.0.0.1:20241/quicktunnel", 1.0)]


@pytest.mark.parametrize(
    "respuesta", [b'{"hostname":""}', b"no es json", b'{"otro":1}', b"[]", b'{"hostname":5}']
)
def test_respuesta_rara_da_none(monkeypatch, respuesta):
    monkeypatch.setattr(tunel, "_pedir_metricas", _responde(respuesta))
    assert tunel.direccion() is None


def test_sin_cloudflared_da_none(monkeypatch):
    def falla(url, timeout):
        raise OSError("conexión rechazada")

    monkeypatch.setattr(tunel, "_pedir_metricas", falla)
    assert tunel.direccion() is None


@pytest.mark.parametrize(
    "valor", ["https://local.zuquis.com", "https://local.zuquis.com/", "local.zuquis.com"]
)
def test_tunel_url_manda_y_se_normaliza(monkeypatch, valor):
    monkeypatch.setattr(
        tunel,
        "obtener_config",
        lambda: SimpleNamespace(tunel_url=valor, tunel_metricas="127.0.0.1:20241"),
    )

    def no_consulta(url, timeout):
        pytest.fail("no debe consultar las métricas")

    monkeypatch.setattr(tunel, "_pedir_metricas", no_consulta)
    assert tunel.direccion() == "https://local.zuquis.com"


def test_guarda_unos_segundos(monkeypatch):
    llamadas = []

    def pedir(url, timeout):
        llamadas.append(1)
        return b'{"hostname":"x.trycloudflare.com"}'

    monkeypatch.setattr(tunel, "_pedir_metricas", pedir)
    tunel.direccion()
    tunel.direccion()
    assert len(llamadas) == 1


def test_acceso_incluye_tunel(cliente, admin, monkeypatch):
    monkeypatch.setattr(tunel, "direccion", lambda: "https://x.trycloudflare.com")
    r = cliente.get(f"{API}/sistema/acceso", headers=admin)
    assert r.json()["tunel"] == "https://x.trycloudflare.com"


def test_acceso_sin_tunel_es_null(cliente, admin, monkeypatch):
    monkeypatch.setattr(tunel, "direccion", lambda: None)
    assert cliente.get(f"{API}/sistema/acceso", headers=admin).json()["tunel"] is None


@pytest.mark.parametrize(
    ("origen", "esperada"), [("127.0.0.1", "190.1.2.3"), ("192.168.1.50", "192.168.1.50")]
)
def test_ip_real_solo_desde_127(origen, esperada):
    """El mismo middleware y la misma configuración que arranque.py le pasa a uvicorn: la IP de
    Cloudflare cuenta solo si la petición entra por 127.0.0.1 (cloudflared)."""

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": scope["client"][0].encode()})

    async def pedir() -> str:
        transporte = httpx.ASGITransport(
            app=ProxyHeadersMiddleware(app, trusted_hosts=IPS_CONFIABLES), client=(origen, 5000)
        )
        async with httpx.AsyncClient(transport=transporte, base_url="http://t") as c:
            r = await c.get("/", headers={"X-Forwarded-For": "190.1.2.3"})
        return r.text

    assert asyncio.run(pedir()) == esperada

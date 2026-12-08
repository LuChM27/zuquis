"""Dirección del túnel de Cloudflare para el QR del celular, e IP real detrás del túnel (#70)."""

import asyncio
import http.client
import http.server
import threading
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


READY = "http://127.0.0.1:20241/ready"
QUICKTUNNEL = "http://127.0.0.1:20241/quicktunnel"


def _responde(cuerpo: bytes):
    """cloudflared conectado (/ready da 200) y /quicktunnel responde `cuerpo`."""
    return lambda url, timeout: b'{"status":200}' if url == READY else cuerpo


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
    assert vistas == [(READY, 0.5), (QUICKTUNNEL, 0.5)]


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
    "valor",
    [
        "https://local.zuquis.com",
        "https://local.zuquis.com/",
        "local.zuquis.com",
        "HTTPS://local.zuquis.com",
        "Http://local.zuquis.com",
        " https://local.zuquis.com/ ",
    ],
)
def test_tunel_url_manda_y_se_normaliza(monkeypatch, valor):
    monkeypatch.setattr(
        tunel,
        "obtener_config",
        lambda: SimpleNamespace(tunel_url=valor, tunel_metricas="127.0.0.1:20241"),
    )

    def solo_ready(url, timeout):
        assert url == READY, "con TUNEL_URL solo se pregunta si el túnel está conectado"
        return b'{"status":200}'

    monkeypatch.setattr(tunel, "_pedir_metricas", solo_ready)
    assert tunel.direccion() == "https://local.zuquis.com"


@pytest.mark.parametrize(
    "error",
    [http.client.BadStatusLine("garbage"), http.client.RemoteDisconnected("x"), RuntimeError("?")],
)
def test_cualquier_falla_de_las_metricas_da_none(monkeypatch, error):
    # Otro programa en el puerto de métricas: el QR no debe caerse (500), solo quedar sin túnel.
    def falla(url, timeout):
        raise error

    monkeypatch.setattr(tunel, "_pedir_metricas", falla)
    assert tunel.direccion() is None


@pytest.mark.parametrize("con_url", [False, True])
def test_sin_conexion_con_cloudflare_da_none(monkeypatch, con_url):
    """Sin internet, cloudflared sigue dando el hostname viejo pero /ready responde 503
    (urlopen lo lanza como HTTPError): el QR debe usar la IP."""
    if con_url:
        monkeypatch.setattr(
            tunel,
            "obtener_config",
            lambda: SimpleNamespace(tunel_url="local.zuquis.com", tunel_metricas="127.0.0.1:20241"),
        )

    def pedir(url, timeout):
        if url == READY:
            raise OSError("HTTP Error 503: Service Unavailable")
        return b'{"hostname":"x.trycloudflare.com"}'

    monkeypatch.setattr(tunel, "_pedir_metricas", pedir)
    assert tunel.direccion() is None


def test_no_usa_el_proxy_de_windows(monkeypatch):
    """Un proxy configurado (HTTP_PROXY o el de Windows) no debe recibir la consulta a 127.0.0.1."""

    class Metricas(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"directo")

        def log_message(self, *args):
            pass

    servidor = http.server.HTTPServer(("127.0.0.1", 0), Metricas)
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")  # nadie escucha: falla si lo usa
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    try:
        url = f"http://127.0.0.1:{servidor.server_port}/ready"
        assert tunel._pedir_metricas(url, 2.0) == b"directo"
    finally:
        servidor.shutdown()
        servidor.server_close()


def test_guarda_unos_segundos(monkeypatch):
    llamadas = []

    def pedir(url, timeout):
        llamadas.append(url)
        return b'{"status":200}' if url == READY else b'{"hostname":"x.trycloudflare.com"}'

    monkeypatch.setattr(tunel, "_pedir_metricas", pedir)
    tunel.direccion()
    tunel.direccion()
    assert llamadas == [READY, QUICKTUNNEL]


def test_acceso_incluye_tunel(cliente, admin, monkeypatch):
    monkeypatch.setattr(tunel, "direccion", lambda: "https://x.trycloudflare.com")
    r = cliente.get(f"{API}/sistema/acceso", headers=admin)
    assert r.json()["tunel"] == "https://x.trycloudflare.com"


def test_acceso_sin_tunel_es_null(cliente, admin, monkeypatch):
    monkeypatch.setattr(tunel, "direccion", lambda: None)
    assert cliente.get(f"{API}/sistema/acceso", headers=admin).json()["tunel"] is None


@pytest.mark.parametrize(
    ("origen", "reenviada", "esperada"),
    [
        ("127.0.0.1", "190.1.2.3", "190.1.2.3"),
        ("192.168.1.50", "190.1.2.3", "192.168.1.50"),
        # El celular puede mandar su propio X-Forwarded-For; Cloudflare agrega la IP real al
        # final: cuenta esa, no la que inventó el cliente.
        ("127.0.0.1", "10.9.9.9, 190.1.2.3", "190.1.2.3"),
    ],
)
def test_ip_real_solo_desde_127(origen, reenviada, esperada):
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
            r = await c.get("/", headers={"X-Forwarded-For": reenviada})
        return r.text

    assert asyncio.run(pedir()) == esperada

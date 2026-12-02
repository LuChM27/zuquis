"""Programa de impresión: toma trabajos de la API, los imprime e informa (#63)."""

import base64
import json
import logging

import httpx

from agente.api import ApiCola
from agente.bucle import una_vuelta
from agente.config import leer

URL = "http://pc-local:8000/api/v1"


class ImpresoraFalsa:
    def __init__(self, error: Exception | None = None) -> None:
        self.impreso: list[bytes] = []
        self.error = error

    def imprimir(self, datos: bytes) -> None:
        if self.error:
            raise self.error
        self.impreso.append(datos)


class ApiFalsa:
    """Responde como la API: un trabajo pendiente (o ninguno) y guarda los resultados."""

    def __init__(self, trabajo: bytes | None = b"\x1b@hola") -> None:
        self.trabajo = trabajo
        self.resultados: list[dict] = []
        self.cabeceras: list[httpx.Headers] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.cabeceras.append(request.headers)
        if request.url.path.endswith("/impresion/agente/siguiente"):
            if self.trabajo is None:
                return httpx.Response(204)
            contenido = base64.b64encode(self.trabajo).decode()
            return httpx.Response(200, json={"id": "t1", "contenido_b64": contenido})
        if request.url.path.endswith("/impresion/agente/trabajos/t1/resultado"):
            self.resultados.append(json.loads(request.content))
            return httpx.Response(200, json={"estado": "impreso"})
        return httpx.Response(404)


def cola(api: ApiFalsa) -> ApiCola:
    return ApiCola(URL, "secreto", httpx.Client(transport=httpx.MockTransport(api)))


def test_imprime_e_informa_ok():
    api, impresora = ApiFalsa(), ImpresoraFalsa()
    assert una_vuelta(cola(api), impresora) is True
    assert impresora.impreso == [b"\x1b@hola"]
    assert api.resultados == [{"ok": True, "error": None}]


def test_error_de_impresora_se_informa_con_el_mensaje():
    api, impresora = ApiFalsa(), ImpresoraFalsa(OSError("La impresora no responde"))
    assert una_vuelta(cola(api), impresora) is False
    assert api.resultados == [{"ok": False, "error": "La impresora no responde"}]


def test_sin_trabajos_no_imprime():
    api, impresora = ApiFalsa(trabajo=None), ImpresoraFalsa()
    assert una_vuelta(cola(api), impresora) is False
    assert impresora.impreso == [] and api.resultados == []


def test_api_caida_no_rompe_el_bucle(caplog):
    def caida(request):
        raise httpx.ConnectError("sin red", request=request)

    api = ApiCola(URL, "secreto", httpx.Client(transport=httpx.MockTransport(caida)))
    with caplog.at_level(logging.WARNING):
        assert una_vuelta(api, ImpresoraFalsa()) is False
    assert "sin red" in caplog.text


def test_token_rechazado_se_registra(caplog):
    api = ApiCola(
        URL, "malo", httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401)))
    )
    with caplog.at_level(logging.WARNING):
        assert una_vuelta(api, ImpresoraFalsa()) is False
    assert "token" in caplog.text.lower()


def test_envia_el_token():
    api = ApiFalsa()
    una_vuelta(cola(api), ImpresoraFalsa())
    assert all(c["X-Agente-Token"] == "secreto" for c in api.cabeceras)


def test_leer_config(tmp_path):
    ruta = tmp_path / "agente.ini"
    ruta.write_text(
        "[agente]\nurl_api = http://127.0.0.1:8000/api/v1\ntoken = abc\n"
        "impresora = POS-80\nmodo = archivo\ncarpeta_archivo = C:/tickets\n",
        encoding="utf-8",
    )
    c = leer(ruta)
    assert (c.url_api, c.token, c.impresora, c.modo, c.intervalo) == (
        "http://127.0.0.1:8000/api/v1",
        "abc",
        "POS-80",
        "archivo",
        1.5,
    )
    assert str(c.carpeta_archivo).replace("\\", "/") == "C:/tickets"


def test_impresora_archivo_guarda_cada_ticket(tmp_path):
    from agente.impresoras import Archivo

    impresora = Archivo(tmp_path)
    impresora.imprimir(b"uno")
    impresora.imprimir(b"dos")
    assert sorted(p.read_bytes() for p in tmp_path.glob("*.bin")) == [b"dos", b"uno"]


def test_respuesta_rara_no_cierra_el_programa(caplog):
    """Una página que no es JSON (proxy, portal cautivo) no tumba el programa."""
    api = ApiCola(
        URL,
        "secreto",
        httpx.Client(
            transport=httpx.MockTransport(lambda r: httpx.Response(200, text="<html>hola"))
        ),
    )
    with caplog.at_level(logging.WARNING):
        assert una_vuelta(api, ImpresoraFalsa()) is False
    assert "respuesta" in caplog.text.lower()

"""La API sirve el frontend compilado cuando hay WEB_DIR (instalación en el local, #50)."""

import pytest
from fastapi.testclient import TestClient

from app.core.web import montar_web
from app.main import crear_app


@pytest.fixture
def cliente_web(tmp_path):
    (tmp_path / "secreto.txt").write_text("SECRETO", encoding="utf-8")
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text('<div id="root"></div><h1>Zuquis</h1>', encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (dist / "manifest.webmanifest").write_text("{}", encoding="utf-8")
    app = crear_app(sincronizar_al_iniciar=False)
    montar_web(app, dist)
    return TestClient(app)


def test_raiz_devuelve_index(cliente_web):
    r = cliente_web.get("/")
    assert r.status_code == 200 and "Zuquis" in r.text
    assert r.headers["cache-control"] == "no-cache"


def test_ruta_de_la_app_devuelve_index(cliente_web):
    r = cliente_web.get("/ventas/historial")
    assert r.status_code == 200 and "Zuquis" in r.text


def test_archivo_estatico(cliente_web):
    assert cliente_web.get("/assets/app.js").text == "console.log(1)"
    assert cliente_web.get("/manifest.webmanifest").text == "{}"


def test_api_inexistente_sigue_siendo_404_json(cliente_web):
    r = cliente_web.get("/api/v1/no-existe")
    assert r.status_code == 404 and "Zuquis" not in r.text


def test_la_api_sigue_respondiendo(cliente_web):
    assert cliente_web.get("/api/v1/openapi.json").status_code == 200


def test_no_sale_de_la_carpeta(cliente_web):
    for ruta in ("/../secreto.txt", "/..%2fsecreto.txt", "/assets/..%2f..%2fsecreto.txt"):
        assert "SECRETO" not in cliente_web.get(ruta).text


def test_sin_web_dir_no_hay_raiz():
    assert TestClient(crear_app(sincronizar_al_iniciar=False)).get("/").status_code == 404

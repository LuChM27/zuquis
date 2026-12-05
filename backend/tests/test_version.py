"""Versión instalada y aviso de versión nueva en GitHub Releases (#50). Nunca usa la red."""

from datetime import datetime, timedelta

import pytest

from app import version
from app.modules.sistema import actualizaciones
from app.modules.sistema.actualizaciones import es_mayor, ultima_version

URL = "/api/v1/sistema/version"
ENLACE = "https://github.com/LuChM27/zuquis/releases/tag/v1.1.0"


@pytest.fixture(autouse=True)
def sin_cache(monkeypatch):
    monkeypatch.setattr(actualizaciones, "_cache", None)


def test_salud_dice_la_version(cliente, monkeypatch):
    monkeypatch.setattr(version, "VERSION", "1.2.3")
    assert cliente.get("/api/v1/salud").json() == {"api": "ok", "db": "ok", "version": "1.2.3"}


def test_sin_archivo_version_es_dev(tmp_path):
    assert version.leer_version(tmp_path / "VERSION") == "0.0.0-dev"
    (tmp_path / "VERSION").write_text("1.4.0\n", encoding="utf-8")
    assert version.leer_version(tmp_path / "VERSION") == "1.4.0"


@pytest.mark.parametrize(
    "a,b,esperado",
    [
        ("1.0.1", "1.0.0", True),
        ("v1.10.0", "1.9.9", True),
        ("1.0.0", "1.0.0", False),
        ("0.9.0", "1.0.0", False),
        ("basura", "1.0.0", False),
        ("1.0.0", "0.0.0-dev", True),
        ("0.0.0-dev", "0.0.0", False),
    ],
)
def test_es_mayor(a, b, esperado):
    assert es_mayor(a, b) is esperado


def test_hay_version_nueva(cliente, admin, monkeypatch):
    monkeypatch.setattr(version, "VERSION", "1.0.0")
    monkeypatch.setattr(
        actualizaciones, "consultar_ultima", lambda: {"version": "1.1.0", "enlace": ENLACE}
    )
    assert cliente.get(URL, headers=admin).json() == {
        "instalada": "1.0.0",
        "ultima": "1.1.0",
        "hay_nueva": True,
        "enlace": ENLACE,
    }


def test_la_misma_version_no_avisa(cliente, admin, monkeypatch):
    monkeypatch.setattr(version, "VERSION", "1.1.0")
    monkeypatch.setattr(
        actualizaciones, "consultar_ultima", lambda: {"version": "1.1.0", "enlace": ENLACE}
    )
    assert cliente.get(URL, headers=admin).json()["hay_nueva"] is False


def test_sin_internet_no_hay_aviso(cliente, admin, monkeypatch):
    monkeypatch.setattr(actualizaciones, "consultar_ultima", lambda: None)
    r = cliente.get(URL, headers=admin)
    assert r.status_code == 200
    assert (r.json()["hay_nueva"], r.json()["ultima"], r.json()["enlace"]) == (False, None, None)


def test_consulta_a_github_maximo_una_vez_al_dia(monkeypatch):
    consultas = []
    monkeypatch.setattr(
        actualizaciones, "consultar_ultima", lambda: consultas.append(1) or {"version": "1.0.0"}
    )
    t0 = datetime(2026, 12, 3, 8, 0)
    ultima_version(t0)
    ultima_version(t0 + timedelta(hours=23))
    assert len(consultas) == 1
    ultima_version(t0 + timedelta(hours=25))
    assert len(consultas) == 2


def test_un_error_tambien_se_guarda_un_dia(monkeypatch):
    consultas = []
    monkeypatch.setattr(actualizaciones, "consultar_ultima", lambda: consultas.append(1))
    t0 = datetime(2026, 12, 3, 8, 0)
    assert ultima_version(t0) is None
    assert ultima_version(t0 + timedelta(hours=1)) is None
    assert len(consultas) == 1


def test_consultar_ultima_ignora_borradores_y_errores(monkeypatch):
    respuestas = iter(
        [
            {"tag_name": "v2.0.0", "html_url": ENLACE, "draft": False, "prerelease": True},
            {"tag_name": "v1.1.0", "html_url": ENLACE, "draft": False, "prerelease": False},
        ]
    )
    monkeypatch.setattr(actualizaciones, "_pedir_json", lambda url: next(respuestas))
    assert actualizaciones.consultar_ultima() is None
    assert actualizaciones.consultar_ultima() == {"version": "1.1.0", "enlace": ENLACE}

    def falla(url):
        raise OSError("sin red")

    monkeypatch.setattr(actualizaciones, "_pedir_json", falla)
    assert actualizaciones.consultar_ultima() is None


def test_solo_administracion(cliente, crear_usuario, login):
    cajero = login(crear_usuario("cajero"))
    assert cliente.get(URL, headers=cajero).status_code == 403

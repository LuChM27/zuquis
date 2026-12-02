"""Dirección del PC en la red del local para el QR del celular (#65)."""

from app.modules.sistema import red

API = "/api/v1"


def test_solo_privadas_y_principal_primero():
    candidatas = [
        "8.8.8.8",
        "127.0.0.1",
        "192.168.1.20",
        "10.0.0.5",
        "169.254.1.1",
        "172.20.0.2",
        "192.168.1.20",
    ]
    assert red.privadas(candidatas, "10.0.0.5") == ["10.0.0.5", "192.168.1.20", "172.20.0.2"]


def test_principal_publica_no_se_publica():
    assert red.privadas(["192.168.1.20"], "200.1.1.1") == ["192.168.1.20"]


def test_basura_no_rompe():
    assert red.privadas(["no-es-ip", "::1", "fe80::1"], None) == []


def test_endpoint_exige_permiso(cliente, crear_usuario, login):
    url = f"{API}/sistema/acceso"
    assert cliente.get(url, headers=login(crear_usuario("mesero"))).status_code == 403
    assert cliente.get(url, headers=login(crear_usuario("cajero"))).status_code == 200


def test_endpoint_sin_cache_y_solo_direcciones(cliente, admin, monkeypatch):
    monkeypatch.setattr(red, "direcciones", lambda: ["192.168.1.20"])
    r = cliente.get(f"{API}/sistema/acceso", headers=admin)
    assert r.headers["cache-control"] == "no-store"
    assert r.json() == {"direcciones": ["192.168.1.20"]}


def test_sin_red_lista_vacia(cliente, admin, monkeypatch):
    monkeypatch.setattr(red, "direcciones", lambda: [])
    assert cliente.get(f"{API}/sistema/acceso", headers=admin).json() == {"direcciones": []}


def test_sin_sesion_401(cliente):
    assert cliente.get(f"{API}/sistema/acceso").status_code == 401

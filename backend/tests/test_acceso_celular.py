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
    assert r.json()["direcciones"] == ["192.168.1.20"]


def test_sin_red_lista_vacia(cliente, admin, monkeypatch):
    monkeypatch.setattr(red, "direcciones", lambda: [])
    assert cliente.get(f"{API}/sistema/acceso", headers=admin).json()["direcciones"] == []


def test_sin_sesion_401(cliente):
    assert cliente.get(f"{API}/sistema/acceso").status_code == 401


def test_otros_rangos_no_se_publican():
    # CGNAT/Tailscale, IPv4 dentro de IPv6, justo fuera de 172.16/12.
    candidatas = ["100.64.0.1", "::ffff:192.168.1.1", "172.32.0.1", "0.0.0.0", "172.31.0.9"]  # noqa: S104
    assert red.privadas(candidatas, None) == ["172.31.0.9"]


def test_falla_de_red_o_nombre_raro_no_rompe(monkeypatch):
    def nombre_malo(*_):
        raise UnicodeError("label empty or too long")

    monkeypatch.setattr(red.socket, "getaddrinfo", nombre_malo)
    monkeypatch.setattr(red, "_principal", lambda: None)
    assert red.direcciones() == []


def test_la_ip_principal_sale_de_la_ruta_por_defecto(monkeypatch):
    conectado = {}

    class Socket:
        def __init__(self, *_):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def connect(self, destino):
            conectado["a"] = destino

        def getsockname(self):
            return ("192.168.1.20", 5000)

    monkeypatch.setattr(red.socket, "socket", Socket)
    assert red._principal() == "192.168.1.20"
    # Una dirección pública fuera de 10/8: elige la ruta por defecto, no la de una VPN 10.x.
    assert not conectado["a"][0].startswith("10.")


def test_avisa_si_la_sesion_no_aguanta_en_el_celular(cliente, admin, monkeypatch):
    from app.core.config import obtener_config

    def con_cookie_secure(valor: str) -> bool:
        monkeypatch.setenv("COOKIE_SECURE", valor)
        obtener_config.cache_clear()
        return cliente.get(f"{API}/sistema/acceso", headers=admin).json()["sesion_celular"]

    try:
        assert con_cookie_secure("true") is False
        assert con_cookie_secure("false") is True
    finally:
        monkeypatch.setenv("COOKIE_SECURE", "false")
        obtener_config.cache_clear()


def test_cookie_de_sesion_por_http_en_el_local(cliente, crear_usuario):
    """Con COOKIE_SECURE=false (instalación del local) la cookie sirve por HTTP, pero sigue
    siendo HttpOnly, SameSite=Strict y solo para la ruta de sesión."""
    from tests.conftest import CLAVE

    usuario = crear_usuario("mesero")
    r = cliente.post(f"{API}/auth/login", json={"email": usuario.email, "password": CLAVE})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert "path=/api/v1/auth" in cookie
    assert "secure" not in cookie.replace("samesite", "")

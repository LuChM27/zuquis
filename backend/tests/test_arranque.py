"""Arranque del servicio ZuquisAPI en Windows: migraciones y luego el servidor (#50)."""

import pytest

from app import arranque


def test_migra_y_luego_sirve_en_el_puerto_configurado(monkeypatch):
    pasos = []
    monkeypatch.setattr(arranque, "migrar", lambda: pasos.append("migrar"))
    monkeypatch.setattr(
        arranque.uvicorn,
        "run",
        lambda app, host, port, **kw: pasos.append(("servir", app, host, port)),
    )
    monkeypatch.setattr(arranque, "obtener_config", lambda: type("C", (), {"puerto": 8080})())
    arranque.main()
    assert pasos == ["migrar", ("servir", "app.main:app", "0.0.0.0", 8080)]  # noqa: S104


def test_solo_confia_en_la_ip_reenviada_desde_127(monkeypatch):
    # cloudflared (#70) entra por 127.0.0.1 con la IP real en X-Forwarded-For.
    visto = {}
    monkeypatch.setattr(arranque, "migrar", lambda: None)
    monkeypatch.setattr(arranque.uvicorn, "run", lambda *a, **kw: visto.update(kw))
    monkeypatch.setattr(arranque, "obtener_config", lambda: type("C", (), {"puerto": 80})())
    arranque.main()
    assert arranque.IPS_CONFIABLES == "127.0.0.1"
    assert visto["proxy_headers"] is True
    assert visto["forwarded_allow_ips"] == "127.0.0.1"


def test_si_la_migracion_falla_no_sirve(monkeypatch):
    def falla():
        raise RuntimeError("migración rota")

    servido = []
    monkeypatch.setattr(arranque, "migrar", falla)
    monkeypatch.setattr(arranque.uvicorn, "run", lambda *a, **k: servido.append(1))
    with pytest.raises(RuntimeError, match="migración rota"):
        arranque.main()
    assert servido == []

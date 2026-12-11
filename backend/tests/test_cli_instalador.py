"""Comandos que usa el instalador de Windows (#50): admin con clave por stdin e impresora."""

import configparser
import io

import pytest

from app.cli import cargar_carta, conectar_impresora, leer_clave, registrar_admin

API = "/api/v1"
CLAVE_RARA = 'a "b" $c ñ1'


def test_la_clave_por_stdin_llega_tal_cual():
    assert leer_clave(io.StringIO(CLAVE_RARA + "\r\n")) == CLAVE_RARA
    assert leer_clave(io.StringIO(CLAVE_RARA)) == CLAVE_RARA


def test_admin_con_clave_rara_puede_entrar(cliente, db):
    registrar_admin(db, "Dueño@Zuquis.local", "Dueña", leer_clave(io.StringIO(CLAVE_RARA + "\n")))
    db.commit()
    r = cliente.post(
        f"{API}/auth/login", json={"email": "dueño@zuquis.local", "password": CLAVE_RARA}
    )
    assert r.status_code == 200, r.text


def test_clave_corta_no_se_acepta(db):
    with pytest.raises(SystemExit, match="8 caracteres"):
        registrar_admin(db, "x@zuquis.local", "X", "corta")


def test_conectar_impresora_escribe_el_ini_y_el_token_sirve(cliente, db, tmp_path):
    registrar_admin(db, "admin@zuquis.local", "Admin", "clave-segura-123")
    ruta = tmp_path / "con espacio" / "agente.ini"
    ruta.parent.mkdir()
    ruta.write_text("[agente]\ntoken = VIEJO\n", encoding="utf-8")
    conectar_impresora(
        db, "admin@zuquis.local", "POS-80 USB", "PC del local", ruta, "http://127.0.0.1/api/v1"
    )
    db.commit()
    ini = configparser.ConfigParser(interpolation=None)
    ini.read(ruta, encoding="utf-8")
    a = ini["agente"]
    assert (a["impresora"], a["url_api"], a["modo"]) == (
        "POS-80 USB",
        "http://127.0.0.1/api/v1",
        "windows",
    )
    assert a["carpeta_archivo"] == str(ruta.parent / "tickets")
    assert a["token"] != "VIEJO"
    r = cliente.post(f"{API}/impresion/agente/siguiente", headers={"X-Agente-Token": a["token"]})
    assert r.status_code == 204


def test_conectar_impresora_sin_correo_usa_el_primer_administrador(cliente, db, tmp_path):
    registrar_admin(db, "primero@zuquis.local", "Primero", "clave-segura-123")
    ruta = tmp_path / "agente.ini"
    conectar_impresora(db, None, "POS", "PC del local", ruta, "http://127.0.0.1/api/v1")
    db.commit()
    ini = configparser.ConfigParser(interpolation=None)
    ini.read(ruta, encoding="utf-8")
    r = cliente.post(
        f"{API}/impresion/agente/siguiente", headers={"X-Agente-Token": ini["agente"]["token"]}
    )
    assert r.status_code == 204


def test_conectar_impresora_sin_ese_admin_falla(db, tmp_path):
    with pytest.raises(SystemExit, match="nadie@zuquis.local"):
        conectar_impresora(db, "nadie@zuquis.local", "POS", "PC", tmp_path / "a.ini", "http://x")


def test_cargar_carta_una_sola_vez(db):
    registrar_admin(db, "admin@zuquis.local", "Admin", "clave-segura-123")
    assert "45 productos y 5 adiciones" in cargar_carta(db, "admin@zuquis.local")
    db.commit()
    assert "ya tenía carta" in cargar_carta(db, "Admin@Zuquis.local")


def test_cargar_carta_sin_usuario_falla(db):
    with pytest.raises(SystemExit, match="No existe"):
        cargar_carta(db, "nadie@zuquis.local")

"""Configuración desde C:\\ProgramData\\Zuquis\\zuquis.ini y GTK para los PDF en Windows (#50)."""

import pytest

from app.core.config import Configuracion
from app.shared import pdf

SECRETO = "k" * 40


@pytest.fixture
def ini(tmp_path, monkeypatch):
    """Escribe un zuquis.ini y lo deja apuntado por ZUQUIS_CONFIG, sin variables que lo tapen."""
    for var in ("JWT_SECRET", "COOKIE_SECURE", "TAREAS_HORA", "ARCHIVOS_DIR"):
        monkeypatch.delenv(var, raising=False)

    def escribir(contenido: str):
        ruta = tmp_path / "con espacio" / "zuquis.ini"
        ruta.parent.mkdir(exist_ok=True)
        ruta.write_text(contenido, encoding="utf-8")
        monkeypatch.setenv("ZUQUIS_CONFIG", str(ruta))
        return ruta

    return escribir


def test_lee_el_ini(ini):
    ini(f"[zuquis]\nJWT_SECRET={SECRETO}\nCOOKIE_SECURE=false\nTAREAS_HORA=03:30\n")
    c = Configuracion(_env_file=None)
    assert (c.jwt_secret, c.cookie_secure, c.tareas_hora) == (SECRETO, False, "03:30")


def test_el_entorno_gana_al_ini(ini, monkeypatch):
    ini(f"[zuquis]\nJWT_SECRET={SECRETO}\nTAREAS_HORA=03:30\n")
    monkeypatch.setenv("TAREAS_HORA", "04:00")
    assert Configuracion(_env_file=None).tareas_hora == "04:00"


def test_ini_que_no_existe_falla_con_mensaje_claro(monkeypatch, tmp_path):
    ruta = tmp_path / "no-existe.ini"
    monkeypatch.setenv("ZUQUIS_CONFIG", str(ruta))
    with pytest.raises(ValueError, match="no-existe.ini"):
        Configuracion(_env_file=None, jwt_secret=SECRETO)


def test_ini_con_tildes_en_utf8(ini):
    ini(f"[zuquis]\nJWT_SECRET={SECRETO}\nARCHIVOS_DIR=C:\\ProgramData\\Zuquis\\archivos ñ\n")
    assert Configuracion(_env_file=None).archivos_dir == "C:\\ProgramData\\Zuquis\\archivos ñ"


def test_sin_zuquis_config_no_lee_ningun_ini(monkeypatch):
    monkeypatch.delenv("ZUQUIS_CONFIG", raising=False)
    assert Configuracion(_env_file=None, jwt_secret=SECRETO).web_dir is None


def test_cargar_gtk_agrega_la_carpeta_una_vez(monkeypatch):
    llamadas = []
    monkeypatch.setattr(pdf.sys, "platform", "win32")
    monkeypatch.setattr(pdf.os, "add_dll_directory", llamadas.append, raising=False)
    monkeypatch.setattr(pdf, "_gtk_cargado", set())
    pdf.cargar_gtk("C:\\Zuquis\\gtk")
    pdf.cargar_gtk("C:\\Zuquis\\gtk")
    assert llamadas == ["C:\\Zuquis\\gtk"]


def test_cargar_gtk_sin_carpeta_o_fuera_de_windows_no_hace_nada(monkeypatch):
    llamadas = []
    monkeypatch.setattr(pdf.os, "add_dll_directory", llamadas.append, raising=False)
    monkeypatch.setattr(pdf, "_gtk_cargado", set())
    monkeypatch.setattr(pdf.sys, "platform", "win32")
    pdf.cargar_gtk(None)
    monkeypatch.setattr(pdf.sys, "platform", "linux")
    pdf.cargar_gtk("/opt/gtk")
    assert llamadas == []

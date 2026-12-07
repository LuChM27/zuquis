"""Generador de tickets ESC/POS para la impresora POS (#63)."""

import re

from app.shared.escpos import COLUMNAS, Ticket

SIN_CUCHILLA = b"\x1ba\x01\x1b3\xff.\n\x1b2\x1ba\x00"

COMANDOS = re.compile(r"\x1b@|\x1c\.|\x1b[tEad3].|\x1b2|\x1d!.|\x1dV..", re.DOTALL)


def lineas(t: Ticket) -> list[str]:
    """Texto impreso, sin comandos, separado por líneas."""
    crudo = t.bytes().decode("cp858")
    return COMANDOS.sub("", crudo).split("\n")


def test_columnas_por_papel():
    assert COLUMNAS == {"58mm": 32, "80mm": 48}


def test_inicia_y_selecciona_tabla():
    assert Ticket(32).bytes().startswith(b"\x1b@\x1c.\x1bt\x13")


def test_tabla_configurable():
    assert Ticket(32, tabla_caracteres=2).bytes().startswith(b"\x1b@\x1c.\x1bt\x02")


def test_tildes_en_cp858():
    assert "Piñata café".encode("cp858") in Ticket(32).texto("Piñata café").bytes()


def test_caracter_imposible_se_reemplaza():
    assert b"Torta ?" in Ticket(32).texto("Torta 🎂").bytes()


def test_columnas2_alinea_a_la_derecha():
    t = Ticket(32).columnas2("Total", "$46.500")
    linea = next(x for x in lineas(t) if "Total" in x)
    assert len(linea) == 32
    assert linea.endswith("$46.500")
    assert linea.startswith("Total")


def test_columnas2_parte_textos_largos():
    nombre = "Torta de chocolate con fresas y crema chantilly extra grande"
    t = Ticket(32).columnas2(nombre, "$120.000")
    impresas = [x for x in lineas(t) if x]
    assert all(len(x) <= 32 for x in impresas)
    assert impresas[-1].endswith("$120.000")
    assert sum("$120.000" in x for x in impresas) == 1
    assert " ".join(x.replace("$120.000", "").strip() for x in impresas) == nombre


def test_texto_largo_se_parte():
    t = Ticket(32).texto("palabra " * 10)
    assert all(len(x) <= 32 for x in lineas(t))


def test_negrita_y_doble():
    b = Ticket(32).texto("X", negrita=True, doble=True).bytes()
    i = b.index(b"X")
    assert b"\x1bE\x01" in b[:i] and b"\x1d!\x11" in b[:i]
    assert b"\x1bE\x00" in b[i:] and b"\x1d!\x00" in b[i:]


def test_doble_usa_la_mitad_del_ancho():
    t = Ticket(32).texto("a" * 20, doble=True)
    assert all(len(x) <= 16 for x in lineas(t))


def test_centrado():
    b = Ticket(32).texto("Hola", alinear="centro").bytes()
    assert b"\x1ba\x01" in b and b"\x1ba\x00" in b[b.index(b"Hola") :]


def test_linea_ocupa_el_ancho():
    assert "-" * 48 in lineas(Ticket(48).linea())


def test_cortar():
    assert Ticket(32).cortar().bytes().endswith(b"\x1dV\x42\x00")


def test_sin_cuchilla_avanza_el_papel_en_vez_de_cortar():
    # Una impresora sin cuchilla se queda en error con el corte: la última línea tiene que
    # pasar el borde para arrancarla a mano.
    # Algunas se saltan los avances en blanco: avanza con un punto y el interlineado al máximo.
    datos = Ticket(32, cuchilla=False).texto("Gracias").cortar().bytes()
    assert b"\x1dV" not in datos
    assert datos.endswith(SIN_CUCHILLA)
    assert lineas(Ticket(32, cuchilla=False).cortar())[-2:] == [".", ""]


def test_signos_tipograficos_se_cambian_por_su_equivalente():
    b = Ticket(32).texto("−$3.000 — “hola” ‘x’ …").bytes()
    assert b"-$3.000 - \"hola\" 'x' ..." in b


def test_cancela_el_modo_chino_de_las_impresoras_genericas():
    assert Ticket(32).bytes().startswith(b"\x1b@\x1c.\x1bt\x13")


def test_puntos_suspensivos_no_alargan_la_linea():
    t = Ticket(32).columnas2("Torta… " * 6, "$9.000")
    assert all(len(x) <= 32 for x in lineas(t))
    assert lineas(t)[-2].endswith("$9.000")

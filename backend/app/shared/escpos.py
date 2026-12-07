"""Tickets en ESC/POS para la impresora POS del local (#63).

La API arma los bytes y el programa de impresión los manda tal cual (RAW) a la impresora. El
ancho se cuenta en caracteres de la fuente normal: 32 en papel de 58 mm y 48 en 80 mm. El texto
va en la tabla PC858 (tildes, ñ); lo que no exista en ella sale como "?".
"""

import textwrap
from typing import Literal

COLUMNAS = {"58mm": 32, "80mm": 48}

ESC = b"\x1b"
GS = b"\x1d"
FS = b"\x1c"
ALINEACION = {"izq": 0, "centro": 1, "der": 2}
# Signos que la app usa y que no existen en PC858: se cambian por su equivalente simple.
EQUIVALENTES = str.maketrans(
    {"−": "-", "–": "-", "—": "-", "“": '"', "”": '"', "‘": "'", "’": "'", "…": "..."}
)


class Ticket:
    def __init__(self, columnas: int, tabla_caracteres: int = 19, cuchilla: bool = True) -> None:
        self.columnas = columnas
        self.cuchilla = cuchilla
        # FS . apaga el modo chino con que arrancan muchas impresoras genéricas (si no, las
        # tildes salen como caracteres chinos); las Epson lo ignoran.
        self._datos = bytearray(ESC + b"@" + FS + b"." + ESC + b"t" + bytes([tabla_caracteres]))

    def _escribir(self, texto: str) -> None:
        # El texto ya llega con EQUIVALENTES aplicado: se cambia antes de medir el ancho.
        self._datos += texto.encode("cp858", errors="replace")

    def texto(
        self,
        texto: str,
        negrita: bool = False,
        doble: bool = False,
        alinear: Literal["izq", "centro", "der"] = "izq",
    ) -> "Ticket":
        ancho = self.columnas // 2 if doble else self.columnas
        lineas = textwrap.wrap(texto.translate(EQUIVALENTES), ancho) or [""]
        if alinear != "izq":
            self._datos += ESC + b"a" + bytes([ALINEACION[alinear]])
        if negrita:
            self._datos += ESC + b"E\x01"
        if doble:
            self._datos += GS + b"!\x11"
        self._escribir("\n".join(lineas) + "\n")
        if doble:
            self._datos += GS + b"!\x00"
        if negrita:
            self._datos += ESC + b"E\x00"
        if alinear != "izq":
            self._datos += ESC + b"a\x00"
        return self

    def columnas2(self, izq: str, der: str, negrita: bool = False) -> "Ticket":
        """Texto a la izquierda y valor a la derecha; el valor nunca se parte."""
        izq, der = izq.translate(EQUIVALENTES), der.translate(EQUIVALENTES)
        libre = self.columnas - len(der) - 1
        if libre < 8:
            # El valor no deja espacio útil: el texto va arriba y el valor en su propia línea.
            lineas = textwrap.wrap(izq, self.columnas) + [""]
            libre = self.columnas - len(der)
        else:
            lineas = textwrap.wrap(izq, libre) or [""]
        ultima = lineas.pop().ljust(self.columnas - len(der)) + der
        if negrita:
            self._datos += ESC + b"E\x01"
        self._escribir("\n".join([*lineas, ultima]) + "\n")
        if negrita:
            self._datos += ESC + b"E\x00"
        return self

    def linea(self) -> "Ticket":
        self._escribir("-" * self.columnas + "\n")
        return self

    def saltos(self, n: int = 1) -> "Ticket":
        self._escribir("\n" * n)
        return self

    def cortar(self) -> "Ticket":
        """Avanza el papel hasta la cuchilla y hace corte parcial.

        Sin cuchilla (o con la cuchilla trabada, que deja la impresora en error) el papel tiene
        que avanzar unos 3 cm para que la última línea pase el borde donde se arranca a mano.
        Hay impresoras genéricas que se saltan todo avance en blanco (saltos vacíos, ESC d,
        ESC J, imágenes blancas), así que se imprime un punto con 255 puntos de interlineado
        (3,2 cm a 203 ppp): el punto sale afuera y no queda nada adentro para el ticket
        siguiente."""
        if self.cuchilla:
            self._datos += GS + b"V\x42\x00"
        else:
            self._datos += ESC + b"a\x01" + ESC + b"3\xff" + b".\n" + ESC + b"2" + ESC + b"a\x00"
        return self

    def bytes(self) -> bytes:
        return bytes(self._datos)

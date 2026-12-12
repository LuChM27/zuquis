"""Hojas y columnas de la plantilla de importación (spec 2026-12-12, §4).

El orden de `HOJAS` es el orden en que se aplican: cada cosa existe antes de que otra la use.
"""

from dataclasses import dataclass, field
from typing import Literal

TipoColumna = Literal["texto", "entero", "pesos", "cantidad", "si_no", "lista", "nombres"]

MARCA_EJEMPLO = "EJEMPLO"

TIPOS_PRODUCTO = {"Preparado": "preparado", "Por lote": "lote"}
USOS_COSTO = {"Según la receta": "receta", "Aproximado": "aproximado"}


@dataclass(frozen=True)
class Columna:
    titulo: str
    obligatoria: bool
    tipo: TipoColumna
    # Listas fijas; las que dependen de la base (unidades, categorías) se llenan al descargar.
    opciones: list[str] | None = None
    ayuda: str = ""
    maximo: int | None = None


@dataclass(frozen=True)
class Hoja:
    nombre: str
    columnas: list[Columna]
    ejemplo: list[object] = field(default_factory=list)

    def columna(self, titulo: str) -> Columna:
        return next(c for c in self.columnas if c.titulo == titulo)


SI_NO = ["Sí", "No"]

HOJAS: list[Hoja] = [
    Hoja(
        "Categorías",
        [Columna("Nombre", True, "texto", ayuda="Nombre de la categoría de la carta.", maximo=80)],
        [MARCA_EJEMPLO],
    ),
    Hoja(
        "Insumos",
        [
            Columna("Nombre", True, "texto", ayuda="Nombre del insumo.", maximo=120),
            Columna(
                "Unidad",
                True,
                "lista",
                ayuda="Unidad en que se cuenta: g, ml o und. Las recetas y presentaciones "
                "usan esta unidad.",
            ),
            Columna("Stock mínimo", False, "cantidad", ayuda="En la unidad del insumo."),
            Columna(
                "Días de alerta de vencimiento",
                False,
                "entero",
                ayuda="Días antes de vencer en que avisa. Vacío: el valor general.",
            ),
            Columna("Activo", False, "si_no", SI_NO, ayuda="Sí o No. Vacío: Sí al crearlo."),
        ],
        [MARCA_EJEMPLO, "g", 5000, 7, "Sí"],
    ),
    Hoja(
        "Presentaciones",
        [
            Columna(
                "Insumo",
                True,
                "texto",
                ayuda="Nombre del insumo (de la base o de la hoja Insumos).",
            ),
            Columna(
                "Nombre",
                True,
                "texto",
                ayuda="Cómo se compra, por ejemplo «Bulto 50 kg».",
                maximo=80,
            ),
            Columna(
                "Equivale a",
                True,
                "cantidad",
                ayuda="Cuánto trae, en la unidad del insumo: un bulto de 50 kg en gramos es 50000.",
            ),
        ],
        [MARCA_EJEMPLO, "Bulto 50 kg", 50000],
    ),
    Hoja(
        "Proveedores",
        [
            Columna("Nombre", True, "texto", ayuda="Nombre del proveedor.", maximo=120),
            Columna("NIT o cédula", False, "texto", maximo=30),
            Columna("Teléfono", False, "texto", maximo=40),
            Columna("Email", False, "texto", maximo=200),
            Columna(
                "Insumos que vende",
                False,
                "nombres",
                ayuda="Nombres de insumos separados por coma. Si la escribes, reemplaza la "
                "lista completa.",
            ),
        ],
        [MARCA_EJEMPLO, "900123456", "3001234567", "ventas@proveedor.com", "Harina, Azúcar"],
    ),
    Hoja(
        "Adiciones",
        [
            Columna("Nombre", True, "texto", ayuda="Nombre de la adición.", maximo=80),
            Columna("Precio", True, "pesos", ayuda="En pesos, sin decimales."),
            Columna("Costo aproximado", False, "pesos", ayuda="Cuánto cuesta hacer una unidad."),
            Columna(
                "Costo para las cuentas",
                False,
                "lista",
                list(USOS_COSTO),
                ayuda="Según la receta o Aproximado. Aproximado necesita el costo aproximado.",
            ),
        ],
        [MARCA_EJEMPLO, 2000, 800, "Según la receta"],
    ),
    Hoja(
        "Productos",
        [
            Columna(
                "Categoría",
                True,
                "texto",
                ayuda="Nombre de la categoría (de la base o de la hoja Categorías).",
            ),
            Columna("Nombre", True, "texto", ayuda="Nombre del producto.", maximo=120),
            Columna(
                "Tipo",
                True,
                "lista",
                list(TIPOS_PRODUCTO),
                ayuda="Preparado: se hace al venderlo. Por lote: se produce antes y se guarda.",
            ),
            Columna("Precio", True, "pesos", ayuda="En pesos, sin decimales."),
            Columna("Costo aproximado", False, "pesos", ayuda="Cuánto cuesta hacer una unidad."),
            Columna(
                "Costo para las cuentas",
                False,
                "lista",
                list(USOS_COSTO),
                ayuda="Según la receta o Aproximado. Aproximado necesita el costo aproximado.",
            ),
            Columna("Stock mínimo", False, "cantidad", ayuda="Unidades (productos por lote)."),
            Columna("Días de vida útil", False, "entero", ayuda="De 0 a 365."),
            Columna("Disponible", False, "si_no", SI_NO, ayuda="Sí o No. Vacío: Sí al crearlo."),
            Columna(
                "Adiciones",
                False,
                "nombres",
                ayuda="Nombres de adiciones separados por coma. Si la escribes, reemplaza la "
                "lista completa.",
            ),
        ],
        [
            MARCA_EJEMPLO,
            "Torta de chocolate",
            "Preparado",
            17000,
            6000,
            "Según la receta",
            None,
            None,
            "Sí",
            "Chantilly, Fresas",
        ],
    ),
    Hoja(
        "Recetas",
        [
            Columna(
                "Producto o adición",
                True,
                "texto",
                ayuda="Una fila por insumo. Todas las filas con el mismo nombre forman su receta.",
            ),
            Columna(
                "Rinde (unidades)",
                False,
                "cantidad",
                ayuda="Cuántas unidades salen. Basta en la primera fila; vacío vale 1.",
            ),
            Columna("Insumo", True, "texto", ayuda="Nombre del insumo."),
            Columna("Cantidad", True, "cantidad", ayuda="En la unidad del insumo."),
        ],
        [MARCA_EJEMPLO, 1, "Harina", 250],
    ),
    Hoja(
        "Clientes",
        [
            Columna(
                "Número",
                False,
                "entero",
                ayuda="Número del cliente en Zuqui's. Vacío para uno nuevo.",
            ),
            Columna("Nombre", True, "texto", ayuda="Nombre del cliente.", maximo=120),
            Columna("Teléfono", False, "texto", maximo=30),
            Columna("Dirección", False, "texto", maximo=200),
            Columna("Notas", False, "texto", maximo=500),
            Columna(
                "Autoriza datos",
                False,
                "si_no",
                SI_NO,
                ayuda="Sí si autorizó guardar y usar sus datos (Ley 1581).",
            ),
        ],
        [MARCA_EJEMPLO, "María Pérez", "3001234567", "Calle 10 # 5-20", None, "Sí"],
    ),
]

POR_NOMBRE = {h.nombre: h for h in HOJAS}

REGLAS = [
    "Se importa: categorías, productos, adiciones, insumos con sus presentaciones, recetas, "
    "clientes y proveedores. No se importan ventas, compras, stock ni otros movimientos.",
    "Cada fila se reconoce por el nombre (clientes: por número si lo tiene, si no por teléfono, "
    "si no por nombre). Si ya existe, se actualiza con lo que diga el Excel; si no, se crea.",
    "Lo que no está en el Excel no se toca. Nunca se borra nada.",
    "Una celda vacía en una columna opcional deja el valor que ya tenía. En las columnas de "
    "listas (adiciones de un producto, insumos de un proveedor), una celda escrita reemplaza la "
    "lista completa.",
    "Las hojas se pueden dejar vacías: solo se importa lo que tenga filas.",
    "Se puede usar algo creado en el mismo archivo: una receta puede usar un insumo que se crea "
    "en la hoja Insumos.",
    "Antes de guardar se muestra un resumen; si hay un solo error, no se guarda nada.",
    "Cambiar el precio de un producto queda en su historial de precios, como al editarlo a mano.",
    "Cambiar una receta crea una versión nueva; las ventas anteriores conservan su costo.",
]

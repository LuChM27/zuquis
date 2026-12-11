"""Carta inicial: los productos y adiciones del menú impreso del local (diciembre de 2026).

El instalador la carga una sola vez, al instalar desde cero (`python -m app.cli cargar-carta`).
Actualizar no la vuelve a cargar, y si la sede ya tiene algún producto o adición no se toca nada:
lo que el negocio cambie o borre en la Carta no reaparece. Las categorías ya vienen de la
migración de la fase 1; si alguna falta (la borraron), se crea.

Todos van como «preparado» y sin receta: se venden mientras «Exigir receta para vender» esté
apagado en Configuración. «Torta del día» y «Postre del día» no van: no tienen precio fijo.
"""

from typing import NamedTuple

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.core.deps import Contexto
from app.modules.carta import service
from app.modules.carta.models import Categoria, Modificador, Producto
from app.modules.carta.schemas import CategoriaCrear, ModificadorCrear, ProductoCrear


class ProductoInicial(NamedTuple):
    categoria: str
    nombre: str
    precio: int


class AdicionInicial(NamedTuple):
    nombre: str
    precio: int
    categorias: tuple[str, ...]  # a los productos de estas categorías


PRODUCTOS: tuple[ProductoInicial, ...] = tuple(
    ProductoInicial(categoria, nombre, precio)
    for categoria, productos in {
        "Panadería": [
            ("Palito de queso", 2500),
            ("Pastelito de pollo", 4000),
            ("Pastelito de arequipe", 3700),
            ("Pastelito de bocadillo", 3500),
            ("Croissant de jamón y queso", 5000),
            ("Pan quesito dulce", 2000),
        ],
        "Heladería": [
            ("Brownie con helado", 12000),
            ("Melcochudo de Milo con helado", 15000),
            ("Ensalada de frutas", 18000),
            ("Galleta con helado", 12000),
            ("Torta con helado", 15000),
        ],
        "Dulcería": [
            ("Brownie de chocolate", 5000),
            ("Brownie de Milo", 10000),
            ("Galleta red velvet", 6000),
            ("Galleta Oreo", 6000),
        ],
        "Salado": [
            ("Sándwich de pollo", 17000),
            ("Sándwich de atún", 17000),
            ("Sándwich de jamón y queso", 13000),
        ],
        "Saludable": [
            ("Parfait", 17000),
            ("Ensalada César", 24000),
        ],
        "Bebidas calientes": [
            ("Café espresso", 3500),
            ("Café americano", 5000),
            ("Capuchino", 8500),
            ("Mocachino", 10500),
            ("Milo caliente", 9000),
        ],
        "Bebidas frías y granizados": [
            ("Granizado de frutos rojos en leche", 13000),
            ("Granizado de frutos amarillos en leche", 13000),
            ("Granizado en agua", 11000),
            ("Granizado de café", 14000),
        ],
        "Café frío": [
            ("Mocachino frío", 12000),
            ("Latte", 10000),
            ("Affogato", 15000),
        ],
        "Sodas": [
            ("Soda saborizada de frutos rojos", 12000),
            ("Soda saborizada de frutos amarillos", 12000),
            ("Soda cerezada", 10000),
            ("Soda michelada tradicional", 10000),
        ],
        "Otras bebidas": [
            ("Milo", 10000),
            ("Limonada de coco", 12000),
            ("Limonada cerezada", 10000),
            ("Soda", 3500),
            ("Gaseosa 250 ml", 2500),
            ("Agua Brisa pequeña", 1500),
        ],
        "Malteadas": [
            ("Malteada de brownie", 16000),
            ("Malteada de chocolate", 16000),
            ("Malteada de vainilla", 16000),
        ],
    }.items()
    for nombre, precio in productos
)

_DULCES = ("Heladería", "Malteadas", "Dulcería", "Café frío")
ADICIONES: tuple[AdicionInicial, ...] = (
    AdicionInicial("Bola de helado", 5000, _DULCES),
    AdicionInicial("Brownie", 5000, _DULCES),
    AdicionInicial("Queso mozzarella", 3000, ("Panadería", "Salado")),
    AdicionInicial("Amaretto", 3500, ("Bebidas calientes", "Café frío")),
    AdicionInicial("Vainilla", 3500, ("Bebidas calientes", "Café frío")),
)

_ICONOS = {
    "Panadería": "croissant",
    "Salado": "sandwich",
    "Saludable": "salad",
    "Heladería": "ice-cream-cone",
    "Bebidas calientes": "coffee",
    "Bebidas frías y granizados": "glass-water",
    "Café frío": "cup-soda",
    "Sodas": "cup-soda",
    "Otras bebidas": "glass-water",
    "Malteadas": "milk",
    "Dulcería": "cake-slice",
}


def cargar_carta_inicial(db: Session, ctx: Contexto) -> tuple[int, int] | None:
    """Crea los productos y adiciones del menú en la sede de `ctx`. Devuelve (productos,
    adiciones), o None si la sede ya tenía alguno y no se tocó nada. No hace commit."""
    for modelo in (Producto, Modificador):
        if db.scalar(select(exists().where(modelo.sede_id == ctx.sede_id))):
            return None

    categorias = {
        c.nombre: c.id
        for c in db.scalars(select(Categoria).where(Categoria.sede_id == ctx.sede_id))
    }
    for orden, nombre in enumerate(dict.fromkeys(p.categoria for p in PRODUCTOS), start=1):
        if nombre not in categorias:
            nueva = CategoriaCrear(nombre=nombre, orden=orden, icono=_ICONOS.get(nombre))
            categorias[nombre] = service.crear_categoria(db, ctx, nueva).id

    adiciones = {
        a: service.crear_modificador(db, ctx, ModificadorCrear(nombre=a.nombre, precio=a.precio))
        for a in ADICIONES
    }
    for p in PRODUCTOS:
        mods = [m.id for a, m in adiciones.items() if p.categoria in a.categorias]
        service.crear_producto(
            db,
            ctx,
            ProductoCrear(
                categoria_id=categorias[p.categoria],
                nombre=p.nombre,
                tipo="preparado",
                precio=p.precio,
                modificador_ids=mods,
            ),
        )
    return len(PRODUCTOS), len(ADICIONES)

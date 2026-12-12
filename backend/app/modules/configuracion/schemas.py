"""Esquema de cada clave de configuración (RF-44, RF-46). Agregar una clave nueva aquí la
hace disponible en GET/PATCH /configuracion con su valor por defecto."""

import uuid
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from app.modules.impresion.schemas import Impresora
from app.shared.dinero import Porcentaje
from app.shared.esquemas import EdicionParcial


class DatosNegocio(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(default="Zuqui's Repostería", max_length=120)
    logo_url: str | None = Field(default=None, max_length=300)
    nit: str | None = Field(default=None, max_length=30)
    direccion: str | None = Field(default=None, max_length=200)
    telefono: str | None = Field(default=None, max_length=40)


class Impuestos(BaseModel):
    """Preparado para la facturación electrónica. Desactivado hasta que el contador defina el
    régimen (issue #1)."""

    model_config = ConfigDict(extra="forbid")

    activo: bool = False
    tipo: Literal["iva", "impuesto_consumo"] | None = None
    tarifa: Porcentaje = Decimal(0)
    precios_incluyen_impuesto: bool = True


CLAVES: dict[str, tuple[TypeAdapter, Any]] = {
    "negocio": (TypeAdapter(DatosNegocio), DatosNegocio()),
    # Tope de descuento por rol en porcentaje: {rol_id: "10"} (RN-16).
    "tope_descuento_por_rol": (TypeAdapter(dict[uuid.UUID, Porcentaje]), {}),
    "dias_alerta_vencimiento": (TypeAdapter(int), 3),
    "permitir_venta_sin_stock": (TypeAdapter(bool), False),
    # Apagado: un producto preparado sin receta se vende sin descontar inventario y con costo
    # $0. Prendido: no se vende hasta registrar su receta (RN-06).
    "exigir_receta": (TypeAdapter(bool), False),
    # Apagado: una compra o un ajuste se guarda sin costo, al último costo del insumo o $0.
    # Prendido: el costo es obligatorio (spec 2026-12-12, §3).
    "exigir_costo": (TypeAdapter(bool), False),
    "impuestos": (TypeAdapter(Impuestos), Impuestos()),
    # Margen sobre el precio por debajo del cual el costeo de recetas avisa (RF-07), en %.
    "margen_minimo": (TypeAdapter(Porcentaje), Decimal(30)),
    # Papel del comprobante: carta, media carta o rollo térmico de 80/58 mm (#33).
    "formato_comprobante": (
        TypeAdapter(Literal["carta", "media_carta", "80mm", "58mm"]),
        "media_carta",
    ),
    # Impresora POS del local: papel, copias y tabla de caracteres (#63).
    "impresora": (TypeAdapter(Impresora), Impresora()),
    # La sede tiene datos de demostración (semilla de la fase 4): el dashboard lo avisa.
    "datos_ejemplo": (TypeAdapter(bool), False),
}


class MetodoPagoSalida(BaseModel):
    id: uuid.UUID
    nombre: str
    es_efectivo: bool
    titular: str
    cuenta_puc: str | None
    activo: bool
    orden: int


Titular = Literal["negocio", "dueno"]


class MetodoPagoCrear(BaseModel):
    nombre: str = Field(min_length=2, max_length=60)
    es_efectivo: bool = False
    titular: Titular = "negocio"
    cuenta_puc: str | None = Field(default=None, max_length=10, pattern=r"^\d{1,10}$")
    orden: int = 0


class MetodoPagoEditar(EdicionParcial):
    NO_NULOS = ("nombre", "titular", "activo", "orden")

    nombre: str | None = Field(default=None, min_length=2, max_length=60)
    titular: Titular | None = None
    cuenta_puc: str | None = Field(default=None, max_length=10, pattern=r"^\d{1,10}$")
    activo: bool | None = None
    orden: int | None = None


class SedeSalida(BaseModel):
    id: uuid.UUID
    nombre: str
    direccion: str | None
    telefono: str | None
    activa: bool


class SedeCrear(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    direccion: str | None = Field(default=None, max_length=200)
    telefono: str | None = Field(default=None, max_length=40)


class SedeEditar(EdicionParcial):
    NO_NULOS = ("nombre", "activa")

    nombre: str | None = Field(default=None, min_length=2, max_length=120)
    direccion: str | None = Field(default=None, max_length=200)
    telefono: str | None = Field(default=None, max_length=40)
    activa: bool | None = None


class UnidadSalida(BaseModel):
    codigo: str
    nombre: str

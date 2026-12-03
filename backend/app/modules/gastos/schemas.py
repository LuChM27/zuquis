import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.shared.dinero import Pesos
from app.shared.esquemas import EdicionParcial
from app.shared.fechas import hoy

Fuente = Literal["caja", "banco", "duenos"]


class CategoriaCrear(BaseModel):
    nombre: str = Field(min_length=2, max_length=80)
    cuenta_puc: str | None = Field(default=None, max_length=10, pattern=r"^\d{1,10}$")


class CategoriaEditar(EdicionParcial):
    NO_NULOS = ("nombre", "activa")

    nombre: str | None = Field(default=None, min_length=2, max_length=80)
    cuenta_puc: str | None = Field(default=None, max_length=10, pattern=r"^\d{1,10}$")
    activa: bool | None = None


class CategoriaSalida(BaseModel):
    id: uuid.UUID
    nombre: str
    cuenta_puc: str | None
    activa: bool
    sistema: bool = Field(
        default=False, description="La usa el sistema: no se renombra ni se desactiva"
    )


class GastoCrear(BaseModel):
    fecha: date | None = Field(default=None, description="Por defecto, hoy")
    categoria_id: uuid.UUID
    descripcion: str = Field(min_length=3, max_length=200)
    monto: Pesos = Field(gt=0)
    metodo_pago_id: uuid.UUID
    fuente: Fuente = Field(description="caja: sale del arqueo; banco o dueños: no")
    proveedor_id: uuid.UUID | None = None
    soporte_url: str | None = Field(default=None, max_length=300)


class AnulacionEntrada(BaseModel):
    motivo: str = Field(min_length=3, max_length=200)


class GastoSalida(BaseModel):
    id: uuid.UUID
    fecha: date
    categoria_id: uuid.UUID
    categoria: str | None = None
    cuenta_puc: str | None = None
    descripcion: str
    monto: int
    metodo_pago_id: uuid.UUID
    metodo: str | None = None
    fuente: str
    caja_sesion_id: uuid.UUID | None
    proveedor_id: uuid.UUID | None
    encargo_id: uuid.UUID | None
    encargo_numero: int | None = None
    compuesto_id: uuid.UUID | None = None
    cuota_id: uuid.UUID | None = None
    soporte_url: str | None
    estado: str
    usuario: str | None = None
    motivo_anulacion: str | None
    creado_en: datetime


# --- Gastos compuestos (#66) ------------------------------------------------------------------

Frecuencia = Literal["diaria", "semanal", "quincenal", "mensual", "cada_n_dias"]
Reparto = Literal["dias", "cuotas"]


def problema_periodo(desde: date, hasta: date, repetir: bool) -> str | None:
    """Límites del periodo contra errores de digitación (2126 en vez de 2026, o 2016 con
    «repetir»); los usan crear y editar."""
    if hasta < desde:
        return "El periodo termina antes de empezar."
    if (hasta - desde).days >= 366:
        return "El periodo puede durar máximo un año."
    if repetir and (hoy() - desde).days > 366:
        return "Para repetirlo, el periodo debe empezar en el último año: revisa la fecha."
    return None


class CompuestoCrear(BaseModel):
    categoria_id: uuid.UUID
    descripcion: str = Field(min_length=3, max_length=200)
    proveedor_id: uuid.UUID | None = None
    total: Pesos = Field(gt=0)
    desde: date
    hasta: date
    reparto: Reparto = Field(
        default="dias",
        description="dias: proporcional a los días del rango; cuotas: las cuotas del rango",
    )
    frecuencia: Frecuencia
    cada_n: int | None = Field(default=None, ge=1, le=365)
    repetir: bool = False

    @model_validator(mode="after")
    def _validar(self) -> "CompuestoCrear":
        if (self.frecuencia == "cada_n_dias") != (self.cada_n is not None):
            raise ValueError("cada_n va solo con la frecuencia cada_n_dias.")
        if problema := problema_periodo(self.desde, self.hasta, self.repetir):
            raise ValueError(problema)
        return self


class CompuestoEditar(EdicionParcial):
    NO_NULOS = ("descripcion", "desde", "hasta", "reparto", "repetir")

    descripcion: str | None = Field(default=None, min_length=3, max_length=200)
    desde: date | None = None
    hasta: date | None = None
    reparto: Reparto | None = None
    repetir: bool | None = None


class CuotaEntrada(BaseModel):
    id: uuid.UUID | None = None
    fecha: date
    monto: Pesos = Field(gt=0)


class CuotasEditar(BaseModel):
    cuotas: list[CuotaEntrada] = Field(min_length=1, max_length=400)

    @model_validator(mode="after")
    def _sin_repetidas(self) -> "CuotasEditar":
        ids = [c.id for c in self.cuotas if c.id]
        if len(ids) != len(set(ids)):
            raise ValueError("Una cuota aparece dos veces.")
        return self


class PagoCuota(BaseModel):
    monto: Pesos = Field(gt=0)
    fecha: date | None = Field(default=None, description="Por defecto, hoy")
    metodo_pago_id: uuid.UUID
    fuente: Fuente
    soporte_url: str | None = Field(default=None, max_length=300)


class CuotaSalida(BaseModel):
    id: uuid.UUID
    numero: int
    fecha: date
    monto: int
    pagado: int
    pendiente: int
    tiene_pagos: bool
    se_puede_quitar: bool = Field(description="Ningún pago la nombra, ni siquiera uno anulado")


class CompuestoSalida(BaseModel):
    id: uuid.UUID
    categoria_id: uuid.UUID
    categoria: str
    descripcion: str
    proveedor_id: uuid.UUID | None
    total: int
    desde: date
    hasta: date
    reparto: str
    frecuencia: str
    cada_n: int | None
    repetir: bool
    estado: str
    pagado: int
    pendiente: int
    devengado_hoy: int = Field(description="Lo que corresponde desde el inicio hasta hoy")
    cuotas: list[CuotaSalida]
    pagos: list[GastoSalida] = Field(default_factory=list)


class CuotaPorPagar(BaseModel):
    cuota_id: uuid.UUID
    compuesto_id: uuid.UUID
    descripcion: str
    numero: int
    de: int
    fecha: date
    pendiente: int
    vencida: bool


class LigarGasto(BaseModel):
    gasto_id: uuid.UUID

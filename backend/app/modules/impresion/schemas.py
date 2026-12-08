import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

TipoTrabajo = Literal["comprobante", "cierre", "prueba", "comanda", "orden_encargo"]


class Impresora(BaseModel):
    """Configuración de la impresora POS de la sede (clave ``impresora``)."""

    papel: Literal["58mm", "80mm"] = "80mm"
    copias: int = Field(1, ge=1, le=3)
    imprimir_al_cobrar: bool = False
    # Tabla de caracteres ESC/POS para PC858 (tildes y ñ); 19 en la mayoría de modelos Epson.
    tabla_caracteres: int = Field(19, ge=0, le=255)
    # Apagado para impresoras sin cuchilla: en vez de cortar, avanza el papel para arrancarlo.
    cortar_papel: bool = True


class TrabajoCrear(BaseModel):
    tipo: TipoTrabajo
    referencia_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _referencia(self) -> "TrabajoCrear":
        if self.tipo != "prueba" and self.referencia_id is None:
            raise ValueError("Falta qué imprimir (referencia_id).")
        return self


class TrabajoSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tipo: str
    referencia_id: uuid.UUID | None
    estado: str
    intentos: int
    ultimo_error: str | None
    creado_en: datetime
    impreso_en: datetime | None


class AgenteCrear(BaseModel):
    nombre: str = Field(min_length=2, max_length=60)


class AgenteCreado(BaseModel):
    """El token se muestra una sola vez: después solo se guarda su hash."""

    id: uuid.UUID
    nombre: str
    token: str


class AgenteSalida(BaseModel):
    id: uuid.UUID
    nombre: str
    ultimo_contacto: datetime | None
    conectado: bool
    revocado: bool


class TrabajoParaImprimir(BaseModel):
    id: uuid.UUID
    contenido_b64: str


class Resultado(BaseModel):
    ok: bool
    error: str | None = Field(None, max_length=2000)

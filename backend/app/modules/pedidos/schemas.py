import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.modules.inventario.schemas import MermaEntrada
from app.modules.ventas.schemas import (
    AutorizacionEntrada,
    DescuentoEntrada,
    ItemEntrada,
    PagoEntrada,
)
from app.shared.dinero import Cantidad, Pesos

Identificacion = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]
Destino = Literal["inventario", "merma"]


class PedidoCrear(BaseModel):
    identificacion: Identificacion = Field(description="Mesa o nombre de quien pide")
    tipo_servicio: Literal["local", "llevar"] = "local"
    items: list[ItemEntrada] = Field(min_length=1, max_length=100)


class ItemsAgregar(BaseModel):
    items: list[ItemEntrada] = Field(min_length=1, max_length=100)


class Quitar(BaseModel):
    motivo: str = Field(min_length=3, max_length=200)
    destino: Destino | None = Field(
        default=None, description="Atajo: todo vuelve al inventario o todo se perdió (merma)"
    )
    merma: list[MermaEntrada] | None = Field(
        default=None,
        description="Cuánto de cada insumo se perdió; el resto vuelve. Manda sobre `destino`",
    )

    @model_validator(mode="after")
    def _uno_de_los_dos(self):
        if self.destino is None and self.merma is None:
            raise ValueError("Indica qué pasa con lo que ya salió del inventario.")
        return self

    @property
    def destino_final(self) -> str:
        """Lo que queda en el ítem: «merma» si algo se perdió, si no «inventario»."""
        if self.merma is None:
            return self.destino
        return "merma" if any(f.cantidad > 0 for f in self.merma) else "inventario"


class PedidoCobro(BaseModel):
    cliente_id: uuid.UUID | None = None
    descuento: DescuentoEntrada | None = Field(default=None, description="Sobre toda la cuenta")
    propina: Pesos = Field(default=0, ge=0)
    pagos: list[PagoEntrada] = Field(min_length=1, max_length=10)
    autorizacion: AutorizacionEntrada | None = None


class ModificadorPedido(BaseModel):
    modificador_id: uuid.UUID
    nombre: str
    precio: int


class PedidoItemSalida(BaseModel):
    id: uuid.UUID
    comanda_numero: int
    producto_id: uuid.UUID
    producto: str
    cantidad: Cantidad
    precio_unitario: int
    modificadores: list[ModificadorPedido]
    bruto: int
    descuento: int
    subtotal: int
    nota: str | None
    estado: str
    quitado_motivo: str | None
    quitado_destino: str | None


class ComandaSalida(BaseModel):
    id: uuid.UUID
    numero: int
    estado: str
    creada_en: datetime
    trabajo_impresion_id: uuid.UUID | None = None


class AvanzarComanda(BaseModel):
    desde: Literal["pendiente", "preparando", "listo"] = Field(
        description="El estado que se veía al tocar: si ya cambió, no se avanza otra vez"
    )


class ItemCocina(BaseModel):
    id: uuid.UUID
    cantidad: Cantidad
    producto: str
    modificadores: list[str]
    nota: str | None


class ComandaCocina(BaseModel):
    """Una tarjeta del tablero de cocina."""

    id: uuid.UUID
    numero: int
    estado: str
    creada_en: datetime
    pedido_id: uuid.UUID
    pedido_numero: int
    identificacion: str
    mesero: str
    items: list[ItemCocina]


class PedidoSalida(BaseModel):
    id: uuid.UUID
    numero: int
    identificacion: str
    tipo_servicio: str
    estado: str
    usuario_id: uuid.UUID
    usuario: str
    fecha: datetime
    venta_id: uuid.UUID | None
    total: int
    items: list[PedidoItemSalida]
    comandas: list[ComandaSalida]

"""Pedidos abiertos y comandas (#64).

Un pedido es la cuenta de una mesa (o de un nombre) antes de cobrarse: no es una venta y no
cuenta en ventas, utilidad ni caja. El inventario sale al enviar cada comanda, ítem por ítem
(referencia ``pedido_item``); al cobrar, el pedido se vuelve una venta que no vuelve a consumir.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.modelo import Base, Operativo
from app.shared.dinero import MontoPesos, NumericCantidad

ESTADOS_PEDIDO = ("abierto", "cobrado", "cancelado")
ESTADOS_COMANDA = ("pendiente", "preparando", "listo", "entregado")
ESTADOS_ITEM = ("activo", "quitado")
DESTINOS = ("inventario", "merma")
SERVICIOS = ("local", "llevar")


class Pedido(Base, Operativo):
    __tablename__ = "pedidos"
    __table_args__ = (
        UniqueConstraint("sede_id", "numero"),
        CheckConstraint(f"estado IN {ESTADOS_PEDIDO}", name="estado"),
        CheckConstraint(f"tipo_servicio IN {SERVICIOS}", name="tipo_servicio"),
    )

    numero: Mapped[int]
    identificacion: Mapped[str] = mapped_column(String(60))
    tipo_servicio: Mapped[str] = mapped_column(String(10), default="local")
    estado: Mapped[str] = mapped_column(String(10), default="abierto")
    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuarios.id"))
    fecha: Mapped[datetime] = mapped_column(server_default=func.now())
    venta_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ventas.id"), index=True)
    cancelado_por: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    cancelado_en: Mapped[datetime | None]
    motivo_cancelacion: Mapped[str | None] = mapped_column(String(200))

    items: Mapped[list["PedidoItem"]] = relationship(
        back_populates="pedido", order_by="PedidoItem.orden", cascade="all, delete-orphan"
    )
    comandas: Mapped[list["Comanda"]] = relationship(
        back_populates="pedido", order_by="Comanda.numero", cascade="all, delete-orphan"
    )


class Comanda(Base, Operativo):
    """Lo que se envió a preparar de una vez: la primera comanda y cada adición."""

    __tablename__ = "comandas"
    __table_args__ = (
        UniqueConstraint("pedido_id", "numero"),
        CheckConstraint(f"estado IN {ESTADOS_COMANDA}", name="estado"),
    )

    pedido_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pedidos.id"), index=True)
    numero: Mapped[int]
    estado: Mapped[str] = mapped_column(String(12), default="pendiente")
    creada_en: Mapped[datetime] = mapped_column(server_default=func.now())
    preparando_en: Mapped[datetime | None]
    listo_en: Mapped[datetime | None]
    entregado_en: Mapped[datetime | None]

    pedido: Mapped[Pedido] = relationship(back_populates="comandas")


class PedidoItem(Base, Operativo):
    """Copia el precio y guarda el costo de lo que salió del inventario al pedir. Quitarlo no
    lo borra: queda con su motivo y si volvió al inventario o fue merma."""

    __tablename__ = "pedido_items"
    __table_args__ = (
        CheckConstraint("cantidad > 0", name="cantidad_positiva"),
        CheckConstraint("descuento >= 0 AND descuento <= bruto", name="descuento"),
        CheckConstraint(f"estado IN {ESTADOS_ITEM}", name="estado"),
        CheckConstraint(
            f"quitado_destino IS NULL OR quitado_destino IN {DESTINOS}", name="destino"
        ),
    )

    pedido_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pedidos.id"), index=True)
    comanda_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("comandas.id"), index=True)
    producto_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("productos.id"), index=True)
    cantidad: Mapped[Decimal] = mapped_column(NumericCantidad())
    precio_unitario: Mapped[int] = mapped_column(MontoPesos())
    bruto: Mapped[int] = mapped_column(MontoPesos())
    descuento: Mapped[int] = mapped_column(MontoPesos(), default=0)
    costo_total: Mapped[int] = mapped_column(MontoPesos(), default=0)
    nota: Mapped[str | None] = mapped_column(String(200))
    descuento_motivo: Mapped[str | None] = mapped_column(String(200))
    orden: Mapped[int] = mapped_column(default=0)
    estado: Mapped[str] = mapped_column(String(10), default="activo")
    quitado_motivo: Mapped[str | None] = mapped_column(String(200))
    quitado_destino: Mapped[str | None] = mapped_column(String(10))
    quitado_por: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    quitado_en: Mapped[datetime | None]

    pedido: Mapped[Pedido] = relationship(back_populates="items")
    modificadores: Mapped[list["PedidoItemModificador"]] = relationship(
        back_populates="item",
        order_by="PedidoItemModificador.orden",
        cascade="all, delete-orphan",
    )


class PedidoItemModificador(Base, Operativo):
    """Adición por unidad del ítem: precio y costo son por el total de unidades del ítem."""

    __tablename__ = "pedido_item_modificadores"

    pedido_item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pedido_items.id"), index=True)
    modificador_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("modificadores.id"))
    precio: Mapped[int] = mapped_column(MontoPesos())
    costo_total: Mapped[int] = mapped_column(MontoPesos(), default=0)
    orden: Mapped[int] = mapped_column(default=0)

    item: Mapped[PedidoItem] = relationship(back_populates="modificadores")

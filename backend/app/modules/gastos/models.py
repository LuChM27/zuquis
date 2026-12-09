"""Gastos y categorías de gasto con cuenta PUC (§7.4, RF-21 a RF-23)."""

import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.modelo import Base, ConBorrado, Operativo
from app.shared.dinero import MontoPesos

if TYPE_CHECKING:
    from app.modules.encargos.models import Encargo

# Categorías iniciales (docs/puc-propuesta.md). Cortesías y mermas no van: el sistema las
# calcula por su costo.
CATEGORIAS_INICIALES = (
    ("Arriendo del local", "5120"),
    ("Servicios públicos (agua, energía, gas)", "5135"),
    ("Internet y teléfono", "5135"),
    ("Transporte y fletes", "5135"),
    ("Honorarios (contador, asesorías)", "5110"),
    ("Pagos a personal", "5105"),
    ("Impuestos, licencias y permisos", "5115"),
    ("Mantenimiento y reparaciones", "5145"),
    ("Aseo y cafetería", "5195"),
    ("Papelería", "5195"),
    ("Publicidad", "5235"),
    ("Comisiones y gastos bancarios", "5305"),
    ("Otros gastos", "5195"),
)
# Materiales comprados para decorar un encargo; sus gastos van ligados al encargo. Va aparte de
# CATEGORIAS_INICIALES porque la migración 0006 siembra esas y esta llegó en la 0008.
CATEGORIA_DECORACION = ("Materiales de decoración", "5195")


class CategoriaGasto(Base, Operativo, ConBorrado):
    __tablename__ = "categorias_gasto"
    __table_args__ = (UniqueConstraint("sede_id", "nombre"),)

    nombre: Mapped[str] = mapped_column(String(80))
    cuenta_puc: Mapped[str | None] = mapped_column(String(10))
    activa: Mapped[bool] = mapped_column(default=True)

    @property
    def sistema(self) -> bool:
        """La usan los gastos de decoración de encargos: se busca por su nombre."""
        return self.nombre == CATEGORIA_DECORACION[0]


class Gasto(Base, Operativo):
    __tablename__ = "gastos"
    __table_args__ = (
        CheckConstraint("monto > 0", name="monto_positivo"),
        CheckConstraint("fuente IN ('caja', 'banco', 'duenos')", name="fuente"),
        CheckConstraint("estado IN ('registrado', 'anulado')", name="estado"),
        CheckConstraint(
            "(fuente = 'caja') = (caja_sesion_id IS NOT NULL)", name="caja_si_fuente_caja"
        ),
    )

    fecha: Mapped[date]
    categoria_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("categorias_gasto.id"), index=True)
    descripcion: Mapped[str] = mapped_column(String(200))
    monto: Mapped[int] = mapped_column(MontoPesos())
    metodo_pago_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("metodos_pago.id"))
    fuente: Mapped[str] = mapped_column(String(10))
    caja_sesion_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("caja_sesiones.id"))
    proveedor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("proveedores.id"))
    encargo_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("encargos.id"), index=True)
    # Pago de una cuota de un gasto compuesto (#66): en utilidad cuenta el devengado, no el pago.
    compuesto_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("gastos_compuestos.id"), index=True
    )
    cuota_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cuotas_gasto.id"), index=True)
    # Solo para leer el número del encargo sin una consulta por gasto.
    encargo: Mapped["Encargo | None"] = relationship(lazy="selectin", viewonly=True)
    soporte_url: Mapped[str | None] = mapped_column(String(300))
    estado: Mapped[str] = mapped_column(String(10), default="registrado")
    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuarios.id"))
    motivo_anulacion: Mapped[str | None] = mapped_column(String(200))
    anulado_por: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    anulado_en: Mapped[datetime | None]


# Reportes por sede y fecha (fase 4, migración 0010).
Index("ix_gastos_sede_fecha", Gasto.sede_id, Gasto.fecha)


FRECUENCIAS = ("diaria", "semanal", "quincenal", "mensual", "cada_n_dias")
REPARTOS = ("dias", "cuotas")


class GastoCompuesto(Base, Operativo):
    """Un gasto que se paga por partes (#66): el arriendo del mes pagado por semanas. Los pagos
    son gastos normales ligados; los reportes de utilidad cuentan lo que corresponde al rango."""

    __tablename__ = "gastos_compuestos"
    __table_args__ = (
        CheckConstraint("total > 0", name="total_positivo"),
        CheckConstraint("hasta >= desde", name="periodo"),
        CheckConstraint(f"reparto IN {REPARTOS}", name="reparto"),
        CheckConstraint(f"frecuencia IN {FRECUENCIAS}", name="frecuencia"),
        CheckConstraint(
            "(frecuencia = 'cada_n_dias') = (cada_n IS NOT NULL) "
            "AND (cada_n IS NULL OR cada_n BETWEEN 1 AND 365)",
            name="cada_n",
        ),
        CheckConstraint("estado IN ('vigente', 'anulado')", name="estado"),
    )

    categoria_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("categorias_gasto.id"), index=True)
    descripcion: Mapped[str] = mapped_column(String(200))
    proveedor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("proveedores.id"))
    total: Mapped[int] = mapped_column(MontoPesos())
    desde: Mapped[date]
    hasta: Mapped[date]
    reparto: Mapped[str] = mapped_column(String(10), default="dias")
    frecuencia: Mapped[str] = mapped_column(String(12))
    cada_n: Mapped[int | None]
    repetir: Mapped[bool] = mapped_column(default=False)
    anterior_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("gastos_compuestos.id"), unique=True
    )
    estado: Mapped[str] = mapped_column(String(10), default="vigente")
    usuario_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("usuarios.id"))
    motivo_anulacion: Mapped[str | None] = mapped_column(String(200))
    anulado_por: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("usuarios.id"))
    anulado_en: Mapped[datetime | None]

    cuotas: Mapped[list["CuotaGasto"]] = relationship(
        back_populates="compuesto", order_by="CuotaGasto.numero", cascade="all, delete-orphan"
    )


class CuotaGasto(Base, Operativo):
    __tablename__ = "cuotas_gasto"
    __table_args__ = (
        CheckConstraint("monto > 0", name="monto_positivo"),
        UniqueConstraint("compuesto_id", "numero"),
    )

    compuesto_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("gastos_compuestos.id"), index=True)
    numero: Mapped[int]
    fecha: Mapped[date]
    monto: Mapped[int] = mapped_column(MontoPesos())

    compuesto: Mapped[GastoCompuesto] = relationship(back_populates="cuotas")

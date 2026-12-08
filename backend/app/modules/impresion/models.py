"""Cola de impresión y programas de impresión registrados (#63)."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.modelo import Base, Operativo
from app.shared.fechas import ahora

ESTADOS = ("pendiente", "imprimiendo", "impreso", "fallido")
TIPOS = ("comprobante", "cierre", "prueba", "comanda", "orden_encargo")


class AgenteImpresion(Base, Operativo):
    """Un PC con el programa de impresión. Entra con un token de equipo, no con usuario."""

    __tablename__ = "agentes_impresion"

    nombre: Mapped[str] = mapped_column(String(60))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    ultimo_contacto: Mapped[datetime | None]
    revocado_en: Mapped[datetime | None]


class TrabajoImpresion(Base, Operativo):
    """Un ticket por imprimir. El contenido es la foto en ESC/POS del momento en que se pidió."""

    __tablename__ = "trabajos_impresion"
    __table_args__ = (
        CheckConstraint(f"estado IN {ESTADOS}", name="estado"),
        CheckConstraint(f"tipo IN {TIPOS}", name="tipo"),
        Index("ix_trabajos_impresion_cola", "sede_id", "estado", "disponible_desde"),
    )

    # La cola sale en orden de creado_en. now() de Postgres es la hora de inicio de la
    # transacción: dos trabajos de la misma transacción empatarían y saldrían en cualquier
    # orden. La hora se toma al insertar cada uno.
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), default=ahora)
    tipo: Mapped[str] = mapped_column(String(20))
    referencia_id: Mapped[uuid.UUID | None]
    contenido: Mapped[bytes] = mapped_column(LargeBinary)
    estado: Mapped[str] = mapped_column(String(12), default="pendiente")
    intentos: Mapped[int] = mapped_column(default=0)
    ultimo_error: Mapped[str | None] = mapped_column(String(200))
    disponible_desde: Mapped[datetime] = mapped_column(server_default=func.now())
    tomado_en: Mapped[datetime | None]
    impreso_en: Mapped[datetime | None]
    agente_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agentes_impresion.id"))

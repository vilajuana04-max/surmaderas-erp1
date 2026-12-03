"""Préstamo de atriles para instituciones — modelo de datos.

Flujo: SOLICITUD WEB → REVISIÓN → APROBACIÓN → RESERVA → ENTREGA → DEVOLUCIÓN.
El préstamo es una acción institucional de Sur Maderas y SIEMPRE queda sujeto a
aprobación manual. Cada atril es una unidad individual e identificable.
"""
from sqlalchemy import Column, Integer, String, Text, Boolean, Date, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


# ── Unidad de atril (inventario individual) ───────────────────────
class AtrilUnidad(Base):
    __tablename__ = "atril_unidades"

    id            = Column(Integer, primary_key=True, index=True)
    codigo        = Column(String(40), unique=True, nullable=False, index=True)  # ATRIL-001
    # disponible | reservado | prestado | mantenimiento | fuera_servicio
    estado        = Column(String(20), default="disponible", index=True)
    observaciones = Column(String(300), default="")
    activo        = Column(Boolean, default=True)
    orden         = Column(Integer, default=0)
    created_at    = Column(DateTime(timezone=True), server_default=func.now())


# ── Solicitud de préstamo ─────────────────────────────────────────
class AtrilSolicitud(Base):
    __tablename__ = "atril_solicitudes"

    id        = Column(Integer, primary_key=True, index=True)
    numero    = Column(String(20), unique=True, nullable=False, index=True)   # ATR-2026-0001
    # pendiente | en_revision | aprobada | rechazada | cancelada |
    # lista_espera | reservada | entregada | devuelta | vencida
    estado    = Column(String(20), default="pendiente", index=True)

    # Solicitante
    first_name = Column(String(120), default="")
    last_name  = Column(String(120), default="")
    phone      = Column(String(40), default="", index=True)
    email      = Column(String(160), default="", index=True)

    # Institución
    institution_name = Column(String(200), default="", index=True)
    institution_role = Column(String(160), default="")

    # Actividad
    activity_type     = Column(String(120), default="")
    event_location    = Column(String(240), default="")
    event_description = Column(Text, default="")

    # Préstamo solicitado
    event_date   = Column(Date, nullable=True)
    pickup_date  = Column(Date, nullable=True, index=True)
    return_date  = Column(Date, nullable=True, index=True)
    quantity     = Column(Integer, default=1)
    observaciones = Column(Text, default="")

    # Interés adicional (posible consulta comercial, NO forma parte del préstamo)
    additional_interest = Column(String(300), default="")
    source   = Column(String(40), default="web_atriles")

    # Gestión
    reject_reason = Column(String(120), default="")
    reject_note   = Column(String(400), default="")
    override_buffer = Column(Boolean, default=False)
    override_note   = Column(String(400), default="")

    approved_by = Column(String(120), default="")
    approved_at = Column(DateTime(timezone=True), nullable=True)
    delivered_by = Column(String(120), default="")
    delivered_at = Column(DateTime(timezone=True), nullable=True)
    returned_by = Column(String(120), default="")
    returned_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    asignaciones = relationship("AtrilAsignacion", back_populates="solicitud", cascade="all, delete-orphan")


# ── Asignación de unidades a una solicitud/préstamo ───────────────
class AtrilAsignacion(Base):
    __tablename__ = "atril_asignaciones"

    id           = Column(Integer, primary_key=True, index=True)
    solicitud_id = Column(Integer, ForeignKey("atril_solicitudes.id", ondelete="CASCADE"), nullable=False, index=True)
    unidad_id    = Column(Integer, ForeignKey("atril_unidades.id", ondelete="CASCADE"), nullable=False, index=True)
    # estado de la unidad al devolverse: buen_estado | limpieza | reparacion | fuera_servicio
    estado_devolucion = Column(String(20), default="")
    devuelto     = Column(Boolean, default=False)
    created_at   = Column(DateTime(timezone=True), server_default=func.now())

    solicitud = relationship("AtrilSolicitud", back_populates="asignaciones")
    unidad    = relationship("AtrilUnidad")


# ── Bloqueo manual de una unidad (mantenimiento, reparación…) ─────
class AtrilBloqueo(Base):
    __tablename__ = "atril_bloqueos"

    id         = Column(Integer, primary_key=True, index=True)
    unidad_id  = Column(Integer, ForeignKey("atril_unidades.id", ondelete="CASCADE"), nullable=False, index=True)
    motivo     = Column(String(40), default="mantenimiento")  # mantenimiento|reparacion|limpieza|uso_interno|fuera_servicio
    desde      = Column(Date, nullable=False, index=True)
    hasta      = Column(Date, nullable=False, index=True)
    nota       = Column(String(300), default="")
    created_by = Column(String(120), default="")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    unidad = relationship("AtrilUnidad")


# ── Config (singleton id=1, JSON en columna de texto) ─────────────
class AtrilConfig(Base):
    __tablename__ = "atril_config"

    id   = Column(Integer, primary_key=True)
    data = Column(Text, default="{}")


# ── Auditoría / historial de movimientos ──────────────────────────
class AtrilAudit(Base):
    __tablename__ = "atril_audit"

    id           = Column(Integer, primary_key=True, index=True)
    solicitud_id = Column(Integer, index=True, nullable=True)
    unidad_id    = Column(Integer, index=True, nullable=True)
    accion       = Column(String(60), default="")
    detalle      = Column(String(400), default="")
    usuario      = Column(String(120), default="")
    created_at   = Column(DateTime(timezone=True), server_default=func.now())

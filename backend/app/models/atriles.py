"""Préstamo de atriles para instituciones — Fase 1 (modo CANTIDADES).

SOLICITUD WEB → REVISIÓN → APROBACIÓN → RESERVA → ENTREGA → DEVOLUCIÓN.

El inventario se maneja por CANTIDAD total (no por unidades numeradas).
La disponibilidad = stock total − uso concurrente (reservas/entregas + buffer) − bloqueos,
calculada día por día sobre el período pedido.
"""
from sqlalchemy import Column, Integer, String, Text, Boolean, Date, DateTime
from sqlalchemy.sql import func

from app.database import Base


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
    pickup_time  = Column(String(5), default="")      # hora aprox. de retiro "HH:MM"
    return_date  = Column(Date, nullable=True, index=True)
    return_time  = Column(String(5), default="")      # hora aprox. de devolución
    quantity     = Column(Integer, default=1)
    observaciones = Column(Text, default="")

    # Aceptación de condiciones
    terms_accepted = Column(Boolean, default=False)
    terms_version  = Column(String(40), default="")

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


# ── Bloqueo de stock (mantenimiento, reparación, uso interno…) ────
class AtrilBloqueo(Base):
    __tablename__ = "atril_bloqueos"

    id         = Column(Integer, primary_key=True, index=True)
    cantidad   = Column(Integer, default=1)                   # cuántos atriles quedan fuera
    motivo     = Column(String(40), default="mantenimiento")  # mantenimiento|reparacion|limpieza|uso_interno|fuera_servicio
    desde      = Column(Date, nullable=False, index=True)
    hasta      = Column(Date, nullable=False, index=True)
    nota       = Column(String(300), default="")
    created_by = Column(String(120), default="")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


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
    accion       = Column(String(60), default="")
    detalle      = Column(String(400), default="")
    usuario      = Column(String(120), default="")
    created_at   = Column(DateTime(timezone=True), server_default=func.now())

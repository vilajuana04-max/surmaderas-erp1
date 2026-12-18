from sqlalchemy import Column, Integer, String, Date, Numeric, Boolean, Text, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.database import Base


class Provider(Base):
    __tablename__ = "providers"

    id      = Column(Integer, primary_key=True)
    name    = Column(String(150), unique=True, nullable=False)
    cuit    = Column(String(13), index=True)   # CUIT del emisor (sin guiones)

    purchases = relationship("Purchase", back_populates="provider")


class Purchase(Base):
    __tablename__ = "purchases"

    id              = Column(Integer, primary_key=True)
    purchase_date   = Column(Date)
    invoice_number  = Column(String(50))          # número de comprobante (desde)
    provider_id     = Column(Integer, ForeignKey("providers.id"))
    total_amount    = Column(Numeric(15, 2), nullable=False)
    flag            = Column(String(20))          # NC | ND | SIN_FECHA | None
    month_label     = Column(String(20))
    year            = Column(Integer)
    branch          = Column(String(20), default="luro", index=True)  # 'luro' | 'independencia'
    closed          = Column(Boolean, default=False)

    # ── Datos del comprobante (ARCA / carga manual) ──────────────────
    cuit            = Column(String(13), index=True)   # CUIT emisor (denormalizado, para dedup/filtro)
    comprobante_tipo = Column(String(80))              # "Factura A", "Nota de Crédito B", etc.
    tipo_codigo     = Column(String(10))               # código numérico ARCA (1, 6, 11, 3, 8, 13…)
    punto_venta     = Column(String(10))

    # ── Desglose de IVA (valores REALES del archivo, nunca inventados) ─
    neto_gravado    = Column(Numeric(15, 2))
    neto_no_gravado = Column(Numeric(15, 2))
    exento          = Column(Numeric(15, 2))
    iva             = Column(Numeric(15, 2))           # IVA total del comprobante
    otros_tributos  = Column(Numeric(15, 2))
    alicuota        = Column(String(20))               # si el archivo la informa
    iva_computable  = Column(Boolean, default=True)    # crédito fiscal computable
    iva_condicion   = Column(String(20), default="validada")  # 'pendiente' | 'validada'

    # ── Control documental y origen ──────────────────────────────────
    origen          = Column(String(10), default="manual")  # 'arca' | 'manual'
    arca_matched    = Column(Boolean, default=False)   # manual que luego apareció en ARCA
    recibido        = Column(Boolean, default=False)   # comprobante físico/digital en mano
    recibido_at     = Column(DateTime(timezone=True), nullable=True)
    adjunto         = Column(Text)                     # data URL base64 (PDF/imagen)
    adjunto_nombre  = Column(String(200))

    # ── Deduplicación ────────────────────────────────────────────────
    dedup_key       = Column(String(140), index=True)  # cuit|tipo_codigo|punto_venta|numero (por sucursal)

    created_at      = Column(DateTime(timezone=True), server_default=func.now())

    provider = relationship("Provider", back_populates="purchases")


class IvaSummary(Base):
    """
    Resumen mensual de IVA — ESTIMACIÓN INTERNA, no es DDJJ.
    Guarda el débito estimado (ventas), ajustes y el resultado final que
    informa el estudio contable, sin tocar el historial de facturas.
    """
    __tablename__ = "iva_summaries"
    __table_args__ = (UniqueConstraint("year", "month_label", "branch", name="uq_iva_summary"),)

    id                  = Column(Integer, primary_key=True)
    year                = Column(Integer, nullable=False)
    month_label         = Column(String(20), nullable=False)
    branch              = Column(String(20), default="luro", index=True)

    debito_estimado     = Column(Numeric(15, 2), default=0)   # IVA ventas (editable)
    ajuste_debito       = Column(Numeric(15, 2), default=0)
    ajuste_credito      = Column(Numeric(15, 2), default=0)
    resultado_estudio   = Column(Numeric(15, 2))              # resultado final informado por el estudio
    notas               = Column(Text, default="")

    updated_at          = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

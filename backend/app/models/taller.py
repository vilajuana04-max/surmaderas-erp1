"""Módulo Taller — Fase 1: pedidos con fotos de referencia y calendario de entregas.

- Cada pedido tiene fecha de entrega comprometida.
- Alerta ROJA automática a 3 días hábiles o menos de la entrega (feriados AR configurables).
- Imágenes guardadas como base64 en la base (persistente, igual que los recibos).
"""
from sqlalchemy import Column, Integer, String, Text, Boolean, Date, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class TallerPedido(Base):
    __tablename__ = "taller_pedidos"

    id          = Column(Integer, primary_key=True, index=True)
    numero      = Column(String(20), unique=True, nullable=False, index=True)   # PED-000125
    branch      = Column(String(20), default="luro", index=True)                # sucursal que solicita
    producto_id = Column(Integer, nullable=True, index=True)                    # producto del catálogo (opcional)
    producto    = Column(String(200), default="")
    es_personalizado = Column(Boolean, default=True)
    cantidad    = Column(Integer, default=1)
    cantidad_entregada = Column(Integer, default=0)
    descripcion = Column(Text, default="")
    aclaraciones = Column(Text, default="")
    fecha_entrega = Column(Date, nullable=True, index=True)
    # pendiente | en_produccion | entregado | entregado_parcial | cancelado
    estado      = Column(String(20), default="pendiente", index=True)
    created_at  = Column(DateTime(timezone=True), server_default=func.now())

    imagenes = relationship("TallerImagen", back_populates="pedido", cascade="all, delete-orphan")
    items = relationship("TallerPedidoItem", back_populates="pedido",
                         cascade="all, delete-orphan", order_by="TallerPedidoItem.orden")


class TallerPedidoItem(Base):
    """Un producto dentro de un pedido. Un pedido puede tener muchos productos,
    cada uno con su cantidad y su cantidad entregada (entrega parcial por producto)."""
    __tablename__ = "taller_pedido_items"

    id                 = Column(Integer, primary_key=True, index=True)
    pedido_id          = Column(Integer, ForeignKey("taller_pedidos.id", ondelete="CASCADE"), nullable=False, index=True)
    producto_id        = Column(Integer, nullable=True, index=True)   # producto del catálogo (opcional)
    producto           = Column(String(240), default="")
    es_personalizado   = Column(Boolean, default=False)
    descripcion        = Column(Text, default="")
    cantidad           = Column(Integer, default=1)
    cantidad_entregada = Column(Integer, default=0)
    orden              = Column(Integer, default=0)

    pedido = relationship("TallerPedido", back_populates="items")


class TallerImagen(Base):
    __tablename__ = "taller_imagenes"

    id           = Column(Integer, primary_key=True, index=True)
    pedido_id    = Column(Integer, ForeignKey("taller_pedidos.id", ondelete="CASCADE"), nullable=False, index=True)
    filename     = Column(String(200), default="")
    content_type = Column(String(80), default="image/jpeg")
    file_data    = Column(Text, nullable=False)        # base64
    created_at   = Column(DateTime(timezone=True), server_default=func.now())

    pedido = relationship("TallerPedido", back_populates="imagenes")


class TallerConfig(Base):
    __tablename__ = "taller_config"

    id   = Column(Integer, primary_key=True)
    data = Column(Text, default="{}")   # { dias_alerta, dias_laborales, feriados: [...] }

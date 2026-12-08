"""Taller — Fase 2: costos y precios (materiales, herrajes, productos con receta).

Réplica del Excel "Costos taller":
- Costo m² del material = costo de la placa entera / m² de la placa.
- Costo material del producto = Σ (m² usados × costo m²) × (1 + desperdicio).
- Costo mano de obra = horas × valor hora.
- Costo total = material + herrajes + mano de obra + otros costos.
- Precio sugerido = costo total × (1 + margen)   (margen propio o el de Parámetros).
"""
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime
from sqlalchemy.sql import func

from app.database import Base


class TallerMaterial(Base):
    __tablename__ = "taller_materiales"

    id             = Column(Integer, primary_key=True, index=True)
    nombre         = Column(String(120), unique=True, nullable=False)
    codigo_sistema = Column(String(40), default="")
    ancho_cm       = Column(Float, nullable=True)
    alto_cm        = Column(Float, nullable=True)
    costo_placa    = Column(Float, nullable=True)   # costo de la placa entera
    m2_placa       = Column(Float, nullable=True)   # m² de la placa
    actualizado    = Column(String(20), default="")
    activo         = Column(Boolean, default=True)
    created_at     = Column(DateTime(timezone=True), server_default=func.now())

    @property
    def costo_m2(self):
        if self.costo_placa and self.m2_placa:
            return round(float(self.costo_placa) / float(self.m2_placa), 4)
        return None


class TallerHerraje(Base):
    __tablename__ = "taller_herrajes"

    id             = Column(Integer, primary_key=True, index=True)
    nombre         = Column(String(160), unique=True, nullable=False)
    unidad         = Column(String(40), default="Unidad")
    costo_unitario = Column(Float, nullable=True)
    actualizado    = Column(String(20), default="")
    activo         = Column(Boolean, default=True)
    created_at     = Column(DateTime(timezone=True), server_default=func.now())


class TallerProducto(Base):
    __tablename__ = "taller_productos"

    id       = Column(Integer, primary_key=True, index=True)
    codigo   = Column(String(40), default="", index=True)
    nombre   = Column(String(240), nullable=False)
    rubro    = Column(String(80), default="")
    subrubro = Column(String(120), default="")
    medidas  = Column(String(120), default="")

    # Receta (slots fijos, igual que el Excel)
    material1_id = Column(Integer, nullable=True)
    m2_material1 = Column(Float, nullable=True)
    material2_id = Column(Integer, nullable=True)
    m2_material2 = Column(Float, nullable=True)
    herraje1_id  = Column(Integer, nullable=True)
    cant1        = Column(Float, nullable=True)
    herraje2_id  = Column(Integer, nullable=True)
    cant2        = Column(Float, nullable=True)
    herraje3_id  = Column(Integer, nullable=True)
    cant3        = Column(Float, nullable=True)

    horas_mo      = Column(Float, nullable=True)
    otros_costos  = Column(Float, nullable=True)      # pintura, embalaje…
    margen_propio = Column(Float, nullable=True)      # pisa el margen por defecto
    precio_lista1 = Column(Float, nullable=True)      # precio actual (referencia)
    activo        = Column(Boolean, default=True)
    created_at    = Column(DateTime(timezone=True), server_default=func.now())

"""Taller — Fase 2: costos y precios (materiales, herrajes, productos con receta).

Réplica del Excel "Costos taller":
- Costo m² del material = costo de la placa entera / m² de la placa.
- Costo material del producto = Σ (m² usados × costo m²) × (1 + desperdicio).
- Costo herraje/insumo = Σ (cantidad × costo unitario).
- Costo mano de obra = horas × valor hora.
- Costo total = material + herrajes + mano de obra + otros costos.
- Precio sugerido = costo total × (1 + recargo)   (recargo propio o el de Parámetros).

La receta de cada producto es RELACIONAL (taller_receta_items): cantidad ILIMITADA
de componentes, cada uno material o herraje/insumo, con su cantidad y unidad.
Las columnas antiguas material1/2 y herraje1/2/3 quedan sólo para migración.
"""
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship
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
    unidad         = Column(String(40), default="Unidad")   # Unidad, m, ml, litro, paquete…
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

    # ── Receta LEGACY (slots fijos del Excel) — sólo para migración ──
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

    horas_mo        = Column(Float, nullable=True)
    otros_costos    = Column(Float, nullable=True)      # pintura, embalaje…
    margen_propio   = Column(Float, nullable=True)      # pisa el recargo por defecto
    precio_lista1   = Column(Float, nullable=True)      # precio actual (referencia)
    descripcion     = Column(String(400), default="")
    costeo_aprobado = Column(Boolean, default=False)    # aprobado como costeo correcto
    es_personalizado = Column(Boolean, default=False)   # duplicado de uno estándar
    origen_id       = Column(Integer, nullable=True)    # producto estándar del que se duplicó
    activo          = Column(Boolean, default=True)
    created_at      = Column(DateTime(timezone=True), server_default=func.now())

    receta = relationship(
        "TallerRecetaItem",
        back_populates="producto",
        cascade="all, delete-orphan",
        order_by="TallerRecetaItem.orden",
    )


class TallerRecetaItem(Base):
    """Un componente de la receta de un producto (material o herraje/insumo).

    Cantidad ilimitada por producto. `cantidad` está expresada en la unidad del
    componente: m² para materiales, y la unidad del herraje (Unidad, m, ml…) para
    herrajes e insumos.
    """
    __tablename__ = "taller_receta_items"

    id          = Column(Integer, primary_key=True, index=True)
    producto_id = Column(Integer, ForeignKey("taller_productos.id", ondelete="CASCADE"), index=True, nullable=False)
    tipo        = Column(String(12), default="material")   # 'material' | 'herraje'
    material_id = Column(Integer, nullable=True)
    herraje_id  = Column(Integer, nullable=True)
    cantidad    = Column(Float, nullable=True)
    orden       = Column(Integer, default=0)

    producto = relationship("TallerProducto", back_populates="receta")

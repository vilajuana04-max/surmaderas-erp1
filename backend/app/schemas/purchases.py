from pydantic import BaseModel
from datetime import date
from typing import Optional, List
from decimal import Decimal


class PurchaseCreate(BaseModel):
    """Carga manual de comprobante (o alta simple legacy)."""
    purchase_date:  Optional[date] = None
    invoice_number: Optional[str] = None
    provider_name:  str
    cuit:           Optional[str] = None
    comprobante_tipo: Optional[str] = None
    punto_venta:    Optional[str] = None
    total_amount:   Decimal
    neto_gravado:   Optional[Decimal] = None
    neto_no_gravado: Optional[Decimal] = None
    exento:         Optional[Decimal] = None
    iva:            Optional[Decimal] = None
    otros_tributos: Optional[Decimal] = None
    iva_computable: bool = True
    iva_condicion:  str = "pendiente"      # manual: 'pendiente' | 'validada'
    recibido:       bool = False
    adjunto:        Optional[str] = None   # data URL base64
    adjunto_nombre: Optional[str] = None
    month_label:    Optional[str] = None
    year:           Optional[int] = None
    branch:         str = "luro"


class PurchaseUpdate(BaseModel):
    """Edición parcial (recibido, adjunto, IVA, condición…)."""
    recibido:       Optional[bool] = None
    iva_computable: Optional[bool] = None
    iva_condicion:  Optional[str] = None
    adjunto:        Optional[str] = None
    adjunto_nombre: Optional[str] = None
    neto_gravado:   Optional[Decimal] = None
    iva:            Optional[Decimal] = None
    total_amount:   Optional[Decimal] = None
    comprobante_tipo: Optional[str] = None
    invoice_number: Optional[str] = None
    purchase_date:  Optional[date] = None


class PurchaseOut(BaseModel):
    id:             int
    purchase_date:  Optional[date]
    invoice_number: Optional[str]
    provider_id:    Optional[int]
    provider_name:  Optional[str] = None
    cuit:           Optional[str] = None
    comprobante_tipo: Optional[str] = None
    tipo_codigo:    Optional[str] = None
    punto_venta:    Optional[str] = None
    total_amount:   Decimal
    neto_gravado:   Optional[Decimal] = None
    neto_no_gravado: Optional[Decimal] = None
    exento:         Optional[Decimal] = None
    iva:            Optional[Decimal] = None
    otros_tributos: Optional[Decimal] = None
    alicuota:       Optional[str] = None
    iva_computable: Optional[bool] = True
    iva_condicion:  Optional[str] = None
    origen:         Optional[str] = "manual"
    arca_matched:   Optional[bool] = False
    recibido:       Optional[bool] = False
    adjunto_nombre: Optional[str] = None
    has_adjunto:    bool = False
    flag:           Optional[str]
    month_label:    Optional[str]
    year:           Optional[int]
    branch:         Optional[str] = "luro"
    closed:         bool = False

    model_config = {"from_attributes": True}


class ProviderOut(BaseModel):
    id:     int
    name:   str
    cuit:   Optional[str] = None
    total:  Optional[float] = None
    count:  Optional[int] = None

    model_config = {"from_attributes": True}


class PurchaseSummary(BaseModel):
    provider_name:  str
    total:          float
    percentage:     float
    count:          int


class ProviderGroup(BaseModel):
    provider_id:    Optional[int]
    provider_name:  str
    cuit:           Optional[str] = None
    count:          int
    total:          float
    iva:            float
    pendientes:     int           # comprobantes del mes sin recibir


class ImportResult(BaseModel):
    importados:     int
    duplicados:     int
    errores:        int
    vinculados:     int           # manuales que coincidieron con ARCA
    total_filas:    int
    detalle_errores: List[str] = []
    proveedores:    int


class IvaSummaryOut(BaseModel):
    year:               int
    month_label:        str
    branch:             str
    # Compras (crédito)
    credito_estimado:   float     # IVA computable (facturas + ND − NC)
    credito_no_computable: float
    compras_neto:       float
    compras_total:      float
    comprobantes:       int
    pendientes_verificacion: int
    pendientes_recibir: int
    # Débito (ventas) y resultado
    debito_estimado:    float
    ajuste_debito:      float
    ajuste_credito:     float
    diferencia_preliminar: float  # débito+ajustes − crédito+ajustes (estimación)
    resultado_estudio:  Optional[float] = None
    notas:              str = ""


class IvaSummaryIn(BaseModel):
    debito_estimado:    Optional[Decimal] = None
    ajuste_debito:      Optional[Decimal] = None
    ajuste_credito:     Optional[Decimal] = None
    resultado_estudio:  Optional[Decimal] = None
    notas:              Optional[str] = None

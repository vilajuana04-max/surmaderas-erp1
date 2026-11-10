"""Config editable de precios de los cotizadores.

GET es accesible para cualquier usuario autenticado (los precios no son secretos).
PUT requiere permiso de edición en Presupuestos o Venta Online, o ser admin.
"""
import io
import json

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models.users import User
from app.models.cotizadores import CotizadorConfig
from app.permissions import effective_permissions, LEVEL_RANK

router = APIRouter(prefix="/cotizadores", tags=["cotizadores"])

# Precios de armado de marcos por superficie (defaults = valores actuales del cotizador)
DEFAULTS = {
    "armado_marcos": [
        {"hasta_m2": 0.03, "label": "Hasta 0,03 m²", "precio": 4900},
        {"hasta_m2": 0.12, "label": "Hasta 0,12 m²", "precio": 5600},
        {"hasta_m2": 0.35, "label": "Hasta 0,35 m²", "precio": 6950},
        {"hasta_m2": None, "label": "Más de 0,35 m²", "precio": 8400},
    ],
    # Overrides de precio por código de varilla ({codigo: precio_por_metro}).
    # Vacío = el cotizador usa sus precios por defecto.
    "varillas_precios": {},
}


def _parse_price_excel(content: bytes, filename: str = "") -> dict:
    """Lee un Excel (.xls o .xlsx) con columnas código / nombre / precio y
    devuelve {codigo: precio}. Detecta la columna de precio por encabezado."""
    name = (filename or "").lower()
    rows = []
    if content[:2] == b"PK" or name.endswith(".xlsx"):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        for row in ws.iter_rows(values_only=True):
            rows.append(list(row))
    else:
        import xlrd
        wb = xlrd.open_workbook(file_contents=content)
        sh = wb.sheet_by_index(0)
        for r in range(sh.nrows):
            rows.append([sh.cell_value(r, c) for c in range(sh.ncols)])

    if not rows:
        return {}

    header = [str(x).strip().lower() for x in rows[0]]
    code_col, price_col = 0, len(header) - 1
    for i, h in enumerate(header):
        if h in ("barras", "codigo", "código", "cod", "art", "articulo", "artículo"):
            code_col = i
        if "precio" in h or "price" in h:
            price_col = i
    has_header = any(("precio" in h) or (h in ("barras", "codigo", "código", "cod")) for h in header)
    start = 1 if has_header else 0

    out = {}
    for row in rows[start:]:
        if not row or len(row) <= max(code_col, price_col):
            continue
        raw_cod, raw_pr = row[code_col], row[price_col]
        if raw_cod is None:
            continue
        if isinstance(raw_cod, float) and raw_cod.is_integer():
            cod = str(int(raw_cod))
        else:
            cod = str(raw_cod).strip()
        if not cod:
            continue
        try:
            price = float(raw_pr)
        except (TypeError, ValueError):
            continue
        if price <= 0:
            continue
        out[cod] = round(price, 2)
    return out


class ConfigIn(BaseModel):
    data: dict


def _get_row(db: Session) -> CotizadorConfig:
    row = db.query(CotizadorConfig).filter(CotizadorConfig.id == 1).first()
    if not row:
        row = CotizadorConfig(id=1, data=json.dumps(DEFAULTS))
        db.add(row); db.commit(); db.refresh(row)
    return row


def _merged(db: Session) -> dict:
    row = _get_row(db)
    try:
        stored = json.loads(row.data or "{}")
    except Exception:
        stored = {}
    out = dict(DEFAULTS)
    out.update(stored or {})
    return out


def _can_edit(user: User, db: Session) -> bool:
    if user.is_primary_admin:
        return True
    perms = effective_permissions(user, db)
    for m in ("cotizadores", "presupuestos", "venta_online"):
        if LEVEL_RANK.get(perms.get(m, "none"), 0) >= LEVEL_RANK["edit"]:
            return True
    return False


@router.get("/config")
def get_config(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"data": _merged(db), "can_edit": _can_edit(user, db)}


@router.put("/config")
def set_config(body: ConfigIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not _can_edit(user, db):
        raise HTTPException(403, "No tenés permiso para editar precios de cotizadores.")
    row = _get_row(db)
    current = _merged(db)
    current.update(body.data or {})
    row.data = json.dumps(current)
    db.commit()
    return {"data": current, "can_edit": True}


@router.post("/varillas/import")
async def import_varillas(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Recibe un Excel (.xls/.xlsx) y devuelve {codigo: precio} detectado.
    No guarda nada: el front filtra por los códigos del catálogo y confirma."""
    if not _can_edit(user, db):
        raise HTTPException(403, "No tenés permiso para editar precios de cotizadores.")
    content = await file.read()
    if not content:
        raise HTTPException(400, "El archivo está vacío.")
    try:
        precios = _parse_price_excel(content, file.filename or "")
    except Exception as e:
        raise HTTPException(400, f"No se pudo leer el Excel: {e}")
    if not precios:
        raise HTTPException(400, "No se encontraron códigos con precio en el archivo.")
    return {"precios": precios, "total": len(precios)}

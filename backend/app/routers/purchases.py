import io
import re
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, File, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel

from app.database import get_db
from app.models import Provider, Purchase, AppConfig, IvaSummary
from app.schemas import (
    PurchaseCreate, PurchaseOut, ProviderOut, PurchaseSummary,
    PurchaseUpdate, ProviderGroup, ImportResult, IvaSummaryOut, IvaSummaryIn,
)
from app.services.pdf_generator import generate_purchases_pdf, generate_iva_summary_pdf
from app.services.arca_parser import parse_arca, month_label_from_date, MONTHS

router = APIRouter(prefix="/purchases", tags=["Compras"])


class ArcaIn(BaseModel):
    amount: float


# ─────────────────────────── Helpers ────────────────────────────
def _canon(s: str) -> str:
    """Normaliza punto de venta / número: solo dígitos, sin ceros a la izquierda."""
    d = re.sub(r"\D", "", str(s or ""))
    return str(int(d)) if d else (str(s or "").strip())


def _dedup_key(cuit: str, grupo: str, pv: str, numero: str) -> str:
    """grupo: 'F' (factura/otros) | 'NC' | 'ND'. Consistente entre ARCA y carga manual."""
    c = re.sub(r"\D", "", str(cuit or ""))
    return f"{c}|{grupo}|{_canon(pv)}|{_canon(numero)}"


def _branch_ok(b: str) -> str:
    return "independencia" if (b or "").lower() == "independencia" else "luro"


def _provider_for(db: Session, cuit: str, name: str) -> Provider:
    cuit = re.sub(r"\D", "", cuit or "")
    prov = None
    if cuit:
        prov = db.query(Provider).filter(Provider.cuit == cuit).first()
    if not prov and name:
        prov = db.query(Provider).filter(Provider.name == name.strip().upper()).first()
    if not prov:
        pname = (name or "").strip().upper() or (f"CUIT {cuit}" if cuit else "SIN NOMBRE")
        prov = db.query(Provider).filter(Provider.name == pname).first()
        if not prov:
            prov = Provider(name=pname, cuit=cuit or None)
            db.add(prov)
            db.flush()
    if cuit and not prov.cuit:
        prov.cuit = cuit
    return prov


def _enrich(p: Purchase) -> dict:
    def f(v):
        return float(v) if v is not None else None
    return {
        "id": p.id,
        "purchase_date": p.purchase_date,
        "invoice_number": p.invoice_number,
        "provider_id": p.provider_id,
        "provider_name": p.provider.name if p.provider else None,
        "cuit": p.cuit,
        "comprobante_tipo": p.comprobante_tipo,
        "tipo_codigo": p.tipo_codigo,
        "punto_venta": p.punto_venta,
        "total_amount": p.total_amount,
        "neto_gravado": p.neto_gravado,
        "neto_no_gravado": p.neto_no_gravado,
        "exento": p.exento,
        "iva": p.iva,
        "otros_tributos": p.otros_tributos,
        "alicuota": p.alicuota,
        "iva_computable": bool(p.iva_computable) if p.iva_computable is not None else True,
        "iva_condicion": p.iva_condicion or "validada",
        "origen": p.origen or "manual",
        "arca_matched": bool(p.arca_matched),
        "recibido": bool(p.recibido),
        "adjunto_nombre": p.adjunto_nombre,
        "has_adjunto": bool(p.adjunto),
        "flag": p.flag,
        "month_label": p.month_label,
        "year": p.year,
        "branch": p.branch or "luro",
        "closed": bool(p.closed),
    }


# ─────────────────────────── Listado ────────────────────────────
@router.get("/", response_model=list[PurchaseOut])
def list_purchases(
    month:    Optional[str] = None,
    year:     Optional[int] = None,
    provider: Optional[str] = None,
    branch:   str = "luro",
    estado:   Optional[str] = None,   # 'recibido' | 'pendiente'
    origen:   Optional[str] = None,   # 'arca' | 'manual'
    q:        Optional[str] = None,   # búsqueda: nombre / cuit / número
    db: Session = Depends(get_db),
):
    query = db.query(Purchase).filter(Purchase.branch == _branch_ok(branch))
    if month:
        query = query.filter(Purchase.month_label == month.upper())
    if year:
        query = query.filter(Purchase.year == year)
    if provider:
        query = query.join(Provider).filter(Provider.name.ilike(f"%{provider}%"))
    if estado == "recibido":
        query = query.filter(Purchase.recibido == True)
    elif estado == "pendiente":
        query = query.filter((Purchase.recibido == False) | (Purchase.recibido.is_(None)))
    if origen in ("arca", "manual"):
        query = query.filter(Purchase.origen == origen)
    if q:
        like = f"%{q.strip()}%"
        query = query.outerjoin(Provider).filter(
            Provider.name.ilike(like) | Purchase.cuit.ilike(like) | Purchase.invoice_number.ilike(like)
        )
    rows = query.order_by(Purchase.purchase_date.desc().nullslast(), Purchase.id.desc()).all()
    return [_enrich(p) for p in rows]


# ─────────────────────── Carga manual / alta ─────────────────────
@router.post("/", response_model=PurchaseOut, status_code=201)
def create_purchase(data: PurchaseCreate, db: Session = Depends(get_db)):
    branch = _branch_ok(data.branch)
    prov = _provider_for(db, data.cuit or "", data.provider_name)

    month_label = (data.month_label or "").upper() or None
    year = data.year
    if data.purchase_date and not month_label:
        month_label = MONTHS[data.purchase_date.month - 1]
        year = data.purchase_date.year

    total = float(data.total_amount or 0)
    flag = None
    if total < 0:
        flag = "NC"
    elif not data.purchase_date:
        flag = "SIN_FECHA"

    grupo = "NC" if total < 0 else "F"
    dkey = _dedup_key(data.cuit or "", grupo, data.punto_venta or "", data.invoice_number or "")

    # ¿ya existe este comprobante (manual duplicado)?
    if data.cuit and (data.punto_venta or data.invoice_number):
        existing = db.query(Purchase).filter(
            Purchase.branch == branch, Purchase.dedup_key == dkey
        ).first()
        if existing:
            raise HTTPException(409, "Ese comprobante ya está cargado para esta sucursal.")

    p = Purchase(
        purchase_date=data.purchase_date,
        invoice_number=data.invoice_number,
        provider_id=prov.id,
        cuit=re.sub(r"\D", "", data.cuit or "") or None,
        comprobante_tipo=data.comprobante_tipo,
        punto_venta=data.punto_venta,
        total_amount=total,
        neto_gravado=data.neto_gravado,
        neto_no_gravado=data.neto_no_gravado,
        exento=data.exento,
        iva=data.iva,
        otros_tributos=data.otros_tributos,
        iva_computable=bool(data.iva_computable),
        iva_condicion=(data.iva_condicion or "pendiente"),
        origen="manual",
        recibido=bool(data.recibido),
        recibido_at=datetime.utcnow() if data.recibido else None,
        adjunto=data.adjunto,
        adjunto_nombre=data.adjunto_nombre,
        dedup_key=dkey,
        flag=flag,
        month_label=month_label,
        year=year,
        branch=branch,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return _enrich(p)


@router.patch("/{purchase_id}", response_model=PurchaseOut)
def update_purchase(purchase_id: int, data: PurchaseUpdate, db: Session = Depends(get_db)):
    p = db.query(Purchase).filter(Purchase.id == purchase_id).first()
    if not p:
        raise HTTPException(404, "Factura no encontrada")
    if data.recibido is not None:
        p.recibido = bool(data.recibido)
        p.recibido_at = datetime.utcnow() if data.recibido else None
    if data.iva_computable is not None:
        p.iva_computable = bool(data.iva_computable)
    if data.iva_condicion is not None:
        p.iva_condicion = data.iva_condicion
    if data.adjunto is not None:
        p.adjunto = data.adjunto or None
        p.adjunto_nombre = data.adjunto_nombre
    if data.neto_gravado is not None:
        p.neto_gravado = data.neto_gravado
    if data.iva is not None:
        p.iva = data.iva
    if data.total_amount is not None:
        p.total_amount = data.total_amount
    if data.comprobante_tipo is not None:
        p.comprobante_tipo = data.comprobante_tipo
    if data.invoice_number is not None:
        p.invoice_number = data.invoice_number
    if data.purchase_date is not None:
        p.purchase_date = data.purchase_date
    db.commit()
    db.refresh(p)
    return _enrich(p)


@router.get("/{purchase_id}/adjunto")
def get_adjunto(purchase_id: int, db: Session = Depends(get_db)):
    p = db.query(Purchase).filter(Purchase.id == purchase_id).first()
    if not p or not p.adjunto:
        raise HTTPException(404, "Sin adjunto")
    return {"nombre": p.adjunto_nombre, "data": p.adjunto}


@router.delete("/{purchase_id}", status_code=204)
def delete_purchase(purchase_id: int, db: Session = Depends(get_db)):
    p = db.query(Purchase).filter(Purchase.id == purchase_id).first()
    if not p:
        raise HTTPException(404, "Factura no encontrada")
    db.delete(p)
    db.commit()


# ─────────────────────── Importación ARCA ────────────────────────
@router.post("/import-arca", response_model=ImportResult)
async def import_arca(
    branch: str = Query("luro"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    branch = _branch_ok(branch)
    content = await file.read()
    if not content:
        raise HTTPException(400, "El archivo está vacío.")

    parsed = parse_arca(content, file.filename or "")
    if not parsed["ok"]:
        raise HTTPException(400, parsed["error"] or "No se pudo leer el archivo de ARCA.")

    importados = duplicados = errores = vinculados = 0
    detalle_errores: list[str] = []
    provs_tocados: set[int] = set()

    for i, r in enumerate(parsed["rows"], start=1):
        if r["errores"]:
            errores += 1
            if len(detalle_errores) < 20:
                detalle_errores.append(f"Fila {i}: {', '.join(r['errores'])}")
            continue

        sign = -1 if r["is_nc"] else 1
        flag = "NC" if r["is_nc"] else ("ND" if r["is_nd"] else None)
        grupo = "NC" if r["is_nc"] else ("ND" if r["is_nd"] else "F")
        dkey = _dedup_key(r["cuit"], grupo, r["punto_venta"], r["numero"])

        existing = db.query(Purchase).filter(
            Purchase.branch == branch, Purchase.dedup_key == dkey
        ).first()

        prov = _provider_for(db, r["cuit"], r["denominacion"])
        provs_tocados.add(prov.id)

        fecha = r["fecha"]
        mlabel = month_label_from_date(fecha)

        if existing:
            # Manual cargado antes que ahora aparece en ARCA → vincular (no duplicar)
            if (existing.origen == "manual") and not existing.arca_matched:
                existing.arca_matched = True
                existing.origen = "arca"
                existing.provider_id = prov.id
                existing.cuit = r["cuit"]
                existing.comprobante_tipo = r["comprobante_tipo"]
                existing.tipo_codigo = r["tipo_codigo"]
                existing.punto_venta = r["punto_venta"]
                existing.invoice_number = r["numero"]
                existing.purchase_date = fecha
                existing.month_label = mlabel
                existing.year = fecha.year
                existing.neto_gravado = sign * r["neto_gravado"]
                existing.neto_no_gravado = sign * r["neto_no_gravado"]
                existing.exento = sign * r["exento"]
                existing.iva = sign * r["iva"]
                existing.otros_tributos = sign * r["otros_tributos"]
                existing.total_amount = sign * r["total"]
                existing.flag = flag
                existing.iva_condicion = "validada"
                # recibido y adjunto se conservan tal cual
                vinculados += 1
            else:
                # Ya existía (ARCA): refresca importes/datos del comprobante
                # (ARCA es la fuente de verdad), conservando recibido, adjunto
                # y condición/compute de IVA. Reimportar no duplica.
                existing.provider_id = prov.id
                existing.cuit = r["cuit"]
                existing.comprobante_tipo = r["comprobante_tipo"]
                existing.tipo_codigo = r["tipo_codigo"]
                existing.punto_venta = r["punto_venta"]
                existing.invoice_number = r["numero"]
                existing.purchase_date = fecha
                existing.month_label = mlabel
                existing.year = fecha.year
                existing.neto_gravado = sign * r["neto_gravado"]
                existing.neto_no_gravado = sign * r["neto_no_gravado"]
                existing.exento = sign * r["exento"]
                existing.iva = sign * r["iva"]
                existing.otros_tributos = sign * r["otros_tributos"]
                existing.total_amount = sign * r["total"]
                existing.flag = flag
                duplicados += 1
            continue

        p = Purchase(
            purchase_date=fecha,
            invoice_number=r["numero"],
            provider_id=prov.id,
            cuit=r["cuit"],
            comprobante_tipo=r["comprobante_tipo"],
            tipo_codigo=r["tipo_codigo"],
            punto_venta=r["punto_venta"],
            total_amount=sign * r["total"],
            neto_gravado=sign * r["neto_gravado"],
            neto_no_gravado=sign * r["neto_no_gravado"],
            exento=sign * r["exento"],
            iva=sign * r["iva"],
            otros_tributos=sign * r["otros_tributos"],
            iva_computable=True,
            iva_condicion="validada",
            origen="arca",
            recibido=False,
            flag=flag,
            month_label=mlabel,
            year=fecha.year,
            branch=branch,
            dedup_key=dkey,
        )
        db.add(p)
        importados += 1

    db.commit()
    return ImportResult(
        importados=importados, duplicados=duplicados, errores=errores,
        vinculados=vinculados, total_filas=len(parsed["rows"]),
        detalle_errores=detalle_errores, proveedores=len(provs_tocados),
    )


# ─────────────────── Agrupación por proveedor ────────────────────
@router.get("/grouped/{year}/{month}", response_model=list[ProviderGroup])
def providers_grouped(year: int, month: str, branch: str = "luro", db: Session = Depends(get_db)):
    branch = _branch_ok(branch)
    rows = db.query(Purchase).filter(
        Purchase.year == year, Purchase.month_label == month.upper(), Purchase.branch == branch
    ).all()
    groups: dict = {}
    for p in rows:
        key = p.provider_id or 0
        g = groups.setdefault(key, {
            "provider_id": p.provider_id,
            "provider_name": p.provider.name if p.provider else "—",
            "cuit": p.cuit or (p.provider.cuit if p.provider else None),
            "count": 0, "total": 0.0, "iva": 0.0, "pendientes": 0,
        })
        g["count"] += 1
        g["total"] += float(p.total_amount or 0)
        g["iva"] += float(p.iva or 0)
        if not p.recibido:
            g["pendientes"] += 1
    out = list(groups.values())
    out.sort(key=lambda x: x["total"], reverse=True)
    return out


# ───────────────────────── Resumen IVA ───────────────────────────
def _iva_summary(db: Session, year: int, month: str, branch: str) -> dict:
    branch = _branch_ok(branch)
    month = month.upper()
    rows = db.query(Purchase).filter(
        Purchase.year == year, Purchase.month_label == month, Purchase.branch == branch
    ).all()
    credito_estimado = sum(float(p.iva or 0) for p in rows if (p.iva_computable is None or p.iva_computable))
    credito_no_comp  = sum(float(p.iva or 0) for p in rows if (p.iva_computable is not None and not p.iva_computable))
    compras_neto = sum(float(p.neto_gravado or 0) for p in rows)
    compras_total = sum(float(p.total_amount or 0) for p in rows)
    pend_verif = sum(1 for p in rows if (p.iva_condicion or "validada") == "pendiente")
    pend_recib = sum(1 for p in rows if not p.recibido)

    s = db.query(IvaSummary).filter(
        IvaSummary.year == year, IvaSummary.month_label == month, IvaSummary.branch == branch
    ).first()
    debito = float(s.debito_estimado or 0) if s else 0.0
    aj_deb = float(s.ajuste_debito or 0) if s else 0.0
    aj_cre = float(s.ajuste_credito or 0) if s else 0.0
    resultado = float(s.resultado_estudio) if (s and s.resultado_estudio is not None) else None
    notas = (s.notas or "") if s else ""

    diferencia = (debito + aj_deb) - (credito_estimado + aj_cre)
    return {
        "year": year, "month_label": month, "branch": branch,
        "credito_estimado": round(credito_estimado, 2),
        "credito_no_computable": round(credito_no_comp, 2),
        "compras_neto": round(compras_neto, 2),
        "compras_total": round(compras_total, 2),
        "comprobantes": len(rows),
        "pendientes_verificacion": pend_verif,
        "pendientes_recibir": pend_recib,
        "debito_estimado": round(debito, 2),
        "ajuste_debito": round(aj_deb, 2),
        "ajuste_credito": round(aj_cre, 2),
        "diferencia_preliminar": round(diferencia, 2),
        "resultado_estudio": resultado,
        "notas": notas,
    }


@router.get("/iva/{year}/{month}", response_model=IvaSummaryOut)
def get_iva_summary(year: int, month: str, branch: str = "luro", db: Session = Depends(get_db)):
    return _iva_summary(db, year, month, branch)


@router.put("/iva/{year}/{month}", response_model=IvaSummaryOut)
def set_iva_summary(year: int, month: str, data: IvaSummaryIn, branch: str = "luro", db: Session = Depends(get_db)):
    branch = _branch_ok(branch)
    month = month.upper()
    s = db.query(IvaSummary).filter(
        IvaSummary.year == year, IvaSummary.month_label == month, IvaSummary.branch == branch
    ).first()
    if not s:
        s = IvaSummary(year=year, month_label=month, branch=branch)
        db.add(s)
    if data.debito_estimado is not None:
        s.debito_estimado = data.debito_estimado
    if data.ajuste_debito is not None:
        s.ajuste_debito = data.ajuste_debito
    if data.ajuste_credito is not None:
        s.ajuste_credito = data.ajuste_credito
    if data.resultado_estudio is not None:
        s.resultado_estudio = data.resultado_estudio
    if data.notas is not None:
        s.notas = data.notas
    db.commit()
    return _iva_summary(db, year, month, branch)


# ─────────────────────── Resúmenes legacy ────────────────────────
@router.get("/summary/{year}/{month}", response_model=list[PurchaseSummary])
def provider_summary(year: int, month: str, branch: str = "luro", db: Session = Depends(get_db)):
    branch = _branch_ok(branch)
    rows = (
        db.query(Provider.name, func.sum(Purchase.total_amount), func.count(Purchase.id))
        .join(Purchase)
        .filter(Purchase.year == year, Purchase.month_label == month.upper(), Purchase.branch == branch)
        .group_by(Provider.name)
        .order_by(func.sum(Purchase.total_amount).desc())
        .all()
    )
    grand_total = sum(float(r[1]) for r in rows if float(r[1]) > 0)
    return [
        PurchaseSummary(
            provider_name=r[0], total=float(r[1]),
            percentage=round(float(r[1]) / grand_total * 100, 1) if grand_total else 0,
            count=r[2],
        )
        for r in rows
    ]


@router.get("/providers", response_model=list[ProviderOut])
def list_providers(db: Session = Depends(get_db)):
    return db.query(Provider).order_by(Provider.name).all()


@router.get("/history/{year}")
def purchases_history(year: int, branch: str = "luro", db: Session = Depends(get_db)):
    branch = _branch_ok(branch)
    rows = (
        db.query(Purchase.month_label, func.sum(Purchase.total_amount), func.count(Purchase.id))
        .filter(Purchase.year == year, Purchase.branch == branch)
        .group_by(Purchase.month_label)
        .all()
    )
    buckets = {r[0]: {"total": float(r[1]), "count": r[2]} for r in rows}
    return [
        {"month": m, "total": buckets[m]["total"], "count": buckets[m]["count"]}
        for m in MONTHS if m in buckets
    ]


@router.post("/close-month/{year}/{month}")
def close_month(year: int, month: str, branch: str = "luro", db: Session = Depends(get_db)):
    branch = _branch_ok(branch)
    updated = db.query(Purchase).filter(
        Purchase.year == year, Purchase.month_label == month.upper(),
        Purchase.branch == branch, Purchase.closed == False
    ).update({"closed": True})
    db.commit()
    return {"closed_records": updated}


# ───────────────────── ARCA total (legacy) ───────────────────────
@router.get("/arca/{year}/{month}")
def get_arca(year: int, month: str, branch: str = "luro", db: Session = Depends(get_db)):
    key = f"arca_{year}_{month.upper()}_{_branch_ok(branch)}"
    config = db.query(AppConfig).filter(AppConfig.key == key).first()
    return {"amount": float(config.value) if config else 0.0}


@router.post("/arca/{year}/{month}")
def set_arca(year: int, month: str, data: ArcaIn, branch: str = "luro", db: Session = Depends(get_db)):
    key = f"arca_{year}_{month.upper()}_{_branch_ok(branch)}"
    config = db.query(AppConfig).filter(AppConfig.key == key).first()
    if config:
        config.value = str(data.amount)
    else:
        db.add(AppConfig(key=key, value=str(data.amount)))
    db.commit()
    return {"amount": data.amount}


# ─────────────────────── Exportaciones ───────────────────────────
def _filtered_purchases(db, year, month, branch, view, provider_id=None):
    branch = _branch_ok(branch)
    q = db.query(Purchase).filter(
        Purchase.year == year, Purchase.month_label == month.upper(), Purchase.branch == branch
    )
    if view == "pendientes":
        q = q.filter((Purchase.recibido == False) | (Purchase.recibido.is_(None)))
    elif view == "manuales":
        q = q.filter(Purchase.origen == "manual")
    elif view == "proveedor" and provider_id:
        q = q.filter(Purchase.provider_id == provider_id)
    return q.order_by(Purchase.purchase_date.asc().nullsfirst(), Purchase.id.asc()).all()


_VIEW_TITLES = {
    "mensual": "Compras del mes",
    "pendientes": "Comprobantes pendientes de recibir",
    "manuales": "Facturas cargadas manualmente",
    "proveedor": "Compras por proveedor",
}


@router.get("/pdf/{year}/{month}")
def export_pdf(year: int, month: str, branch: str = "luro",
               view: str = "mensual", provider_id: Optional[int] = None,
               db: Session = Depends(get_db)):
    if view == "iva":
        d = _iva_summary(db, year, month, branch)
        bn = "Independencia 4490" if _branch_ok(branch) == "independencia" else "Luro 5020"
        pdf_bytes = generate_iva_summary_pdf(d, month.upper(), year, bn)
        fname = f"iva_{month}_{year}.pdf"
    else:
        rows = _filtered_purchases(db, year, month, branch, view, provider_id)
        title = _VIEW_TITLES.get(view, "Compras y Gastos")
        sub = None
        if view == "proveedor" and rows:
            pname = rows[0].provider.name if rows[0].provider else ""
            sub = f"{pname} · {month} {year} · {len(rows)} comprobantes"
            title = f"Compras — {pname}"
        pdf_bytes = generate_purchases_pdf(rows, month.upper(), year, title=title, subtitle=sub)
        fname = f"compras_{view}_{month}_{year}.pdf"
    return Response(content=pdf_bytes, media_type="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename={fname}"})


@router.get("/xlsx/{year}/{month}")
def export_xlsx(year: int, month: str, branch: str = "luro",
                view: str = "mensual", provider_id: Optional[int] = None,
                db: Session = Depends(get_db)):
    import openpyxl
    from openpyxl.styles import Font, PatternFill

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = (view or "compras")[:28]

    if view == "iva":
        d = _iva_summary(db, year, month, branch)
        ws.append(["Resumen de IVA — ESTIMACIÓN INTERNA (no es DDJJ)"])
        ws.append([f"{month.upper()} {year} · {_branch_ok(branch)}"])
        ws.append([])
        filas = [
            ("Débito fiscal estimado (ventas)", d["debito_estimado"]),
            ("Ajuste débito", d["ajuste_debito"]),
            ("Crédito fiscal estimado (compras)", d["credito_estimado"]),
            ("Ajuste crédito", d["ajuste_credito"]),
            ("Crédito NO computable", d["credito_no_computable"]),
            ("Diferencia preliminar", d["diferencia_preliminar"]),
            ("Resultado final (estudio)", d["resultado_estudio"]),
            ("Comprobantes", d["comprobantes"]),
            ("Pendientes de verificación", d["pendientes_verificacion"]),
            ("Pendientes de recibir", d["pendientes_recibir"]),
        ]
        for k, v in filas:
            ws.append([k, v])
        ws["A1"].font = Font(bold=True, size=13)
    else:
        rows = _filtered_purchases(db, year, month, branch, view, provider_id)
        headers = ["Fecha", "Tipo", "Pto Vta", "Número", "Proveedor", "CUIT",
                   "Neto gravado", "IVA", "Otros", "Total", "Origen", "Recibido", "IVA cond."]
        ws.append(headers)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="C8603A")
        for p in rows:
            ws.append([
                p.purchase_date.strftime("%d/%m/%Y") if p.purchase_date else "",
                p.comprobante_tipo or p.flag or "",
                p.punto_venta or "", p.invoice_number or "",
                p.provider.name if p.provider else "", p.cuit or "",
                float(p.neto_gravado or 0), float(p.iva or 0), float(p.otros_tributos or 0),
                float(p.total_amount or 0), p.origen or "", "SÍ" if p.recibido else "NO",
                p.iva_condicion or "",
            ])
        # Totales
        ws.append([])
        ws.append(["", "", "", "", "", "TOTALES",
                   sum(float(p.neto_gravado or 0) for p in rows),
                   sum(float(p.iva or 0) for p in rows), "",
                   sum(float(p.total_amount or 0) for p in rows), "", "", ""])
        for col in ("G", "H", "I", "J"):
            ws.column_dimensions[col].width = 14
        ws.column_dimensions["E"].width = 26
        ws.column_dimensions["F"].width = 14

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"compras_{view}_{month}_{year}.xlsx"
    return Response(
        content=buf.read(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )

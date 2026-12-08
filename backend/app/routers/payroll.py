from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db
from app.models import PayrollPeriod, PayrollItem, Employee, Branch
from app.schemas import PayrollItemCreate, PayrollItemOut, PayrollPeriodOut
# Los imports de PDF son lazy (dentro de cada función) para que un fallo
# de WeasyPrint no rompa todo el router de sueldos.

router = APIRouter(prefix="/payroll", tags=["Sueldos"])


@router.get("/version")
def payroll_version():
    return {"version": "v10-debug", "ok": True}


# ── Períodos ─────────────────────────────────────────────────────────────────

@router.get("/periods")
def list_periods(
    year:      Optional[int] = None,
    branch_id: Optional[int] = None,
    month:     Optional[str] = None,
    db: Session = Depends(get_db)
):
    import traceback
    try:
        if month and year:
            for bid in [1, 2]:
                try:
                    _get_or_create_period(month, year, bid, db)
                except Exception as e:
                    try: db.rollback()
                    except: pass

        q = db.query(PayrollPeriod)
        if year:
            q = q.filter(PayrollPeriod.year == year)
        if branch_id:
            q = q.filter(PayrollPeriod.branch_id == branch_id)
        periods = q.order_by(PayrollPeriod.year, PayrollPeriod.month).all()

        # Colapsar períodos DUPLICADOS (mismo mes/año/sucursal) en la respuesta:
        # mostrar solo uno, prefiriendo el que tiene datos cargados. No borra nada.
        def _tiene_datos(p):
            return any(
                float(i.deposito_banco or 0) != 0 or float(i.bruto_manual or 0) != 0
                or float(i.horas or 0) != 0 or float(i.comision or 0) != 0
                or float(i.adelanto or 0) != 0
                for i in p.items
            )
        elegidos = {}
        for p in periods:
            key = (p.month, p.year, p.branch_id)
            actual = elegidos.get(key)
            if actual is None:
                elegidos[key] = p
            elif (not _tiene_datos(actual)) and _tiene_datos(p):
                elegidos[key] = p   # reemplazar el vacío por el que tiene datos
        return [_enrich_period(p) for p in elegidos.values()]
    except Exception as e:
        raise HTTPException(status_code=500,
            detail=f"{type(e).__name__}: {e}\n{traceback.format_exc()[-600:]}")


@router.get("/periods/ensure")
def ensure_period(month: str, year: int, branch_id: int, db: Session = Depends(get_db)):
    """GET que crea el período si no existe (evita preflight CORS de POST)."""
    return _get_or_create_period(month, year, branch_id, db)


def _sync_period_items(period, branch_id: int, db) -> bool:
    """Backfill de empleados nuevos + sincronización de la config fija por empleado
    (payroll_type, es_base, sin_dep). Devuelve True si hubo cambios."""
    if (period.status or "OPEN") == "CLOSED":
        return False
    changed = False
    ya_tienen = {it.employee_id for it in period.items}
    faltan = db.query(Employee).filter(
        Employee.branch_id == branch_id,
        Employee.is_active  == True,
        ~Employee.id.in_(ya_tienen) if ya_tienen else True,
    ).all()
    if faltan:
        for emp in faltan:
            db.add(PayrollItem(period_id=period.id, employee_id=emp.id,
                               es_base=bool(emp.es_base), sin_dep=bool(emp.sin_dep),
                               payroll_type=emp.payroll_type or 'standard'))
        changed = True
    for it in period.items:
        emp = it.employee
        if emp and (bool(it.es_base) != bool(emp.es_base)
                    or bool(it.sin_dep) != bool(emp.sin_dep)
                    or (it.payroll_type or 'standard') != (emp.payroll_type or 'standard')):
            it.es_base      = bool(emp.es_base)
            it.sin_dep      = bool(emp.sin_dep)
            it.payroll_type = emp.payroll_type or 'standard'
            changed = True
    return changed


def _get_or_create_period(month: str, year: int, branch_id: int, db):
    # Puede haber períodos DUPLICADOS (creados por reintentos en cold-start):
    # traer TODOS y sincronizar cada uno, no solo el primero.
    existentes = db.query(PayrollPeriod).filter(
        PayrollPeriod.month     == month.upper(),
        PayrollPeriod.year      == year,
        PayrollPeriod.branch_id == branch_id
    ).order_by(PayrollPeriod.id).all()
    if existentes:
        changed = False
        for p in existentes:
            if _sync_period_items(p, branch_id, db):
                changed = True
        if changed:
            db.commit()
        # Preferir el período que tenga datos cargados (para que la planilla
        # muestre el correcto aunque exista un duplicado vacío).
        def _tiene_datos(p):
            return any(
                float(i.deposito_banco or 0) != 0 or float(i.bruto_manual or 0) != 0
                or float(i.horas or 0) != 0 or float(i.comision or 0) != 0
                or float(i.adelanto or 0) != 0
                for i in p.items
            )
        elegido = next((p for p in existentes if _tiene_datos(p)), existentes[0])
        db.refresh(elegido)
        return _enrich_period(elegido)

    period = PayrollPeriod(month=month.upper(), year=year, branch_id=branch_id)
    db.add(period)
    db.flush()

    employees = db.query(Employee).filter(
        Employee.branch_id == branch_id,
        Employee.is_active  == True
    ).all()
    for emp in employees:
        item = PayrollItem(period_id=period.id, employee_id=emp.id,
                           es_base=bool(emp.es_base), sin_dep=bool(emp.sin_dep),
                           payroll_type=emp.payroll_type or 'standard')
        db.add(item)

    db.commit()
    db.refresh(period)
    return _enrich_period(period)


@router.post("/periods", status_code=201)
def create_period(month: str, year: int, branch_id: int, db: Session = Depends(get_db)):
    return _get_or_create_period(month, year, branch_id, db)


@router.post("/periods/{period_id}/close")
def close_period(period_id: int, db: Session = Depends(get_db)):
    period = db.query(PayrollPeriod).filter(PayrollPeriod.id == period_id).first()
    if not period:
        raise HTTPException(404, "Periodo no encontrado")
    period.status = "CLOSED"
    db.commit()
    return {"status": "CLOSED", "period_id": period_id}


# ── Items (filas de empleado) ─────────────────────────────────────────────────

@router.put("/items/{item_id}", response_model=PayrollItemOut)
def update_payroll_item(item_id: int, data: PayrollItemCreate, db: Session = Depends(get_db)):
    item = db.query(PayrollItem).filter(PayrollItem.id == item_id).first()
    if not item:
        raise HTTPException(404, "Registro de sueldo no encontrado")

    item.inasistencias_desc = data.inasistencias_desc
    item.adelanto           = data.adelanto
    item.deposito_banco     = data.deposito_banco
    item.horas              = data.horas
    item.precio_hora        = data.precio_hora
    item.plus_factor        = data.plus_factor
    item.bruto_manual       = data.bruto_manual
    item.comision           = data.comision
    item.comision_desc      = data.comision_desc
    # es_base / sin_dep ya NO se editan por período: son fijos por empleado
    # (se setean en la ficha del empleado y se sincronizan al abrir el período).

    db.commit()
    db.refresh(item)
    return _enrich_item(item)


# ── PDFs ──────────────────────────────────────────────────────────────────────

@router.get("/items/{item_id}/payslip")
def export_single_payslip(item_id: int, db: Session = Depends(get_db)):
    """Exporta el recibo individual de un empleado."""
    item = db.query(PayrollItem).filter(PayrollItem.id == item_id).first()
    if not item:
        raise HTTPException(404, "Item no encontrado")
    period = item.period
    if not period:
        raise HTTPException(404, "Periodo no encontrado")
    from app.services.pdf_generator import generate_single_payslip_pdf
    pdf_bytes = generate_single_payslip_pdf(item, period)
    safe_name = (item.employee.name or "empleado").replace(", ", "_").replace(" ", "_")
    return Response(
        content    = pdf_bytes,
        media_type = "application/pdf",
        headers    = {"Content-Disposition": f"attachment; filename=recibo_{safe_name}_{period.month}_{period.year}.pdf"}
    )


@router.get("/periods/{period_id}/pdf")
def export_payroll_pdf(period_id: int, db: Session = Depends(get_db)):
    period = db.query(PayrollPeriod).filter(PayrollPeriod.id == period_id).first()
    if not period:
        raise HTTPException(404, "Periodo no encontrado")
    from app.services.pdf_generator import generate_payroll_pdf
    pdf_bytes = generate_payroll_pdf(period)
    return Response(
        content    = pdf_bytes,
        media_type = "application/pdf",
        headers    = {"Content-Disposition": f"attachment; filename=sueldos_{period.month}_{period.year}.pdf"}
    )


@router.get("/periods/{period_id}/payslips")
def export_payslips(period_id: int, db: Session = Depends(get_db)):
    period = db.query(PayrollPeriod).filter(PayrollPeriod.id == period_id).first()
    if not period:
        raise HTTPException(404, "Periodo no encontrado")
    from app.services.pdf_generator import generate_payslips_pdf
    pdf_bytes = generate_payslips_pdf(period)
    return Response(
        content    = pdf_bytes,
        media_type = "application/pdf",
        headers    = {"Content-Disposition": f"attachment; filename=recibos_{period.month}_{period.year}.pdf"}
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _enrich_period(p: PayrollPeriod) -> dict:
    return {
        "id":          p.id,
        "month":       p.month,
        "year":        p.year,
        "branch_id":   p.branch_id,
        "branch_name": p.branch.name if p.branch else None,
        "status":      p.status,
        "items":       [_enrich_item(i) for i in p.items],
    }


def _enrich_item(i: PayrollItem) -> dict:
    return {
        "id":                 i.id,
        "employee_id":        i.employee_id,
        "employee_name":      i.employee.name if i.employee else None,
        "inasistencias_desc": i.inasistencias_desc,
        "adelanto":           i.adelanto,
        "deposito_banco":     i.deposito_banco,
        "horas":              i.horas,
        "precio_hora":        i.precio_hora,
        "plus_factor":        i.plus_factor,
        "bruto_manual":       i.bruto_manual,
        "comision":           i.comision,
        "comision_desc":      i.comision_desc,
        "es_base":            bool(i.es_base),
        "sin_dep":            bool(i.sin_dep),
        "payroll_type":       i.payroll_type or 'standard',
        # Calculados
        "total_bruto":       i.total_bruto,
        "plus_pesos":        i.plus_pesos,
        "total_percibido":   i.total_percibido,
    }

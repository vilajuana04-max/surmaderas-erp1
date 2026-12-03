"""Préstamo de atriles para instituciones — Fase 1 (modo CANTIDADES).

SOLICITUD WEB → REVISIÓN → APROBACIÓN → RESERVA → ENTREGA → DEVOLUCIÓN.

- La creación pública (desde surmaderas.com.ar/atriles/) no requiere token.
- La gestión requiere permiso del módulo 'prestamos_atriles' (edit para acciones).
- Inventario por cantidad total. Disponibilidad = stock − uso concurrente
  (reservas/entregas + buffer de días hábiles) − bloqueos, día por día.
"""
import json
from datetime import datetime, timezone, timedelta, date
from typing import Optional, List, Union

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models.users import User
from app.models.atriles import AtrilSolicitud, AtrilBloqueo, AtrilConfig, AtrilAudit
from app.permissions import effective_permissions, LEVEL_RANK

router = APIRouter(prefix="/atriles", tags=["atriles"])

AR = timezone(timedelta(hours=-3))
OCCUPYING = ("aprobada", "reservada", "entregada", "vencida")
ESTADOS = ["pendiente", "en_revision", "aprobada", "rechazada", "cancelada",
           "lista_espera", "reservada", "entregada", "devuelta", "vencida"]

DEFAULT_CONFIG = {
    "stock_total": 10,                      # cantidad total de atriles
    "buffer_dias": 2,                       # días hábiles entre préstamos
    "dias_laborales": [0, 1, 2, 3, 4],      # 0=Lun ... 6=Dom
    "feriados": [],                         # ["YYYY-MM-DD", ...]
    "max_por_solicitud": 10,
    "sucursal_retiro": "Luro 5020",
    "horario_retiro": "09:00 a 13:00 / 15:00 a 19:00",
    "horario_devolucion": "09:00 a 13:00 / 15:00 a 19:00",
    "texto_condiciones": ("El préstamo contempla únicamente los atriles y está sujeto a "
                          "disponibilidad y aprobación previa de Sur Maderas."),
}


# ── Auth ──────────────────────────────────────────────────────────
def _can(user: User, db: Session, level: str = "view") -> bool:
    if user.is_primary_admin:
        return True
    perms = effective_permissions(user, db)
    return LEVEL_RANK.get(perms.get("prestamos_atriles", "none"), 0) >= LEVEL_RANK[level]


def _admin(user: User, db: Session, level: str = "edit") -> User:
    if _can(user, db, level):
        return user
    raise HTTPException(403, "Necesitás permiso de Préstamos de Atriles.")


# ── Helpers ───────────────────────────────────────────────────────
def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _today_ar() -> date:
    return _utcnow().astimezone(AR).date()


def _d(s) -> Optional[date]:
    if not s:
        return None
    if isinstance(s, date) and not isinstance(s, datetime):
        return s
    try:
        return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def _get_config(db: Session) -> dict:
    row = db.query(AtrilConfig).filter(AtrilConfig.id == 1).first()
    cfg = dict(DEFAULT_CONFIG)
    if row:
        try:
            cfg.update(json.loads(row.data or "{}") or {})
        except Exception:
            pass
    if not cfg.get("dias_laborales"):
        cfg["dias_laborales"] = [0, 1, 2, 3, 4]
    return cfg


def _add_business_days(d: date, n: int, laborales: set, feriados: set) -> date:
    if n <= 0:
        return d
    cur, added, guard = d, 0, 0
    while added < n and guard < 400:
        cur += timedelta(days=1); guard += 1
        if cur.weekday() in laborales and cur.isoformat() not in feriados:
            added += 1
    return cur


def _occupied_until(ret: date, cfg: dict) -> date:
    laborales = set(cfg.get("dias_laborales", [0, 1, 2, 3, 4]))
    feriados = set(cfg.get("feriados", []))
    return _add_business_days(ret, int(cfg.get("buffer_dias", 2) or 0), laborales, feriados)


# ── Disponibilidad (por cantidad) ─────────────────────────────────
def _available_qty(db: Session, pickup: date, ret: date, cfg: dict,
                   exclude_id: Optional[int] = None) -> int:
    """Atriles libres para [pickup, ret] = stock − pico de uso concurrente − bloqueos."""
    stock = int(cfg.get("stock_total", 0) or 0)
    if not pickup or not ret:
        return stock
    loans = db.query(AtrilSolicitud).filter(AtrilSolicitud.estado.in_(OCCUPYING)).all()
    blocks = db.query(AtrilBloqueo).all()
    # pre-cálculo de fin ocupado (con buffer) por préstamo
    spans = []
    for s in loans:
        if exclude_id and s.id == exclude_id:
            continue
        if not s.pickup_date or not s.return_date:
            continue
        spans.append((s.pickup_date, _occupied_until(s.return_date, cfg), s.quantity or 0))

    peak, d, guard = 0, pickup, 0
    while d <= ret and guard < 400:
        used = sum(q for (p, e, q) in spans if p <= d <= e)
        used += sum(b.cantidad or 0 for b in blocks if b.desde <= d <= b.hasta)
        peak = max(peak, used)
        d += timedelta(days=1); guard += 1
    return max(0, stock - peak)


def _disponibilidad_info(db: Session, s: AtrilSolicitud, cfg: dict) -> dict:
    n = _available_qty(db, s.pickup_date, s.return_date, cfg, exclude_id=s.id)
    q = s.quantity or 0
    estado = "ok" if (q <= 0 or n >= q) else ("parcial" if n > 0 else "sin")
    return {"estado": estado, "disponibles": n, "solicitados": q}


# ── Numeración / auditoría ────────────────────────────────────────
def _next_numero(db: Session) -> str:
    year = _today_ar().year
    prefix = f"ATR-{year}-"
    last = db.query(AtrilSolicitud).filter(AtrilSolicitud.numero.like(prefix + "%")) \
        .order_by(AtrilSolicitud.numero.desc()).first()
    n = 1
    if last and last.numero:
        try:
            n = int(last.numero.split("-")[-1]) + 1
        except Exception:
            n = db.query(AtrilSolicitud).count() + 1
    numero = f"{prefix}{n:04d}"
    while db.query(AtrilSolicitud).filter(AtrilSolicitud.numero == numero).first():
        n += 1; numero = f"{prefix}{n:04d}"
    return numero


def _audit(db: Session, accion: str, detalle: str = "", usuario: str = "", solicitud_id: Optional[int] = None):
    db.add(AtrilAudit(accion=accion, detalle=detalle, usuario=usuario, solicitud_id=solicitud_id))


# ── Serializadores ────────────────────────────────────────────────
def _iso(dt) -> str:
    if not dt:
        return ""
    if isinstance(dt, date) and not isinstance(dt, datetime):
        return dt.isoformat()
    try:
        return dt.astimezone(AR).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(dt)


def _sol_dict(s: AtrilSolicitud, full: bool = False) -> dict:
    d = {
        "id": s.id, "numero": s.numero, "estado": s.estado,
        "first_name": s.first_name, "last_name": s.last_name,
        "nombre": f"{s.first_name} {s.last_name}".strip(),
        "phone": s.phone, "email": s.email,
        "institution_name": s.institution_name, "institution_role": s.institution_role,
        "activity_type": s.activity_type, "event_location": s.event_location,
        "event_description": s.event_description,
        "event_date": _iso(s.event_date),
        "pickup_date": _iso(s.pickup_date), "pickup_time": s.pickup_time or "",
        "return_date": _iso(s.return_date), "return_time": s.return_time or "",
        "quantity": s.quantity,
        "observaciones": s.observaciones or "", "additional_interest": s.additional_interest or "",
        "source": s.source or "", "created_at": _iso(s.created_at),
    }
    if full:
        d.update({
            "terms_accepted": bool(s.terms_accepted), "terms_version": s.terms_version or "",
            "reject_reason": s.reject_reason or "", "reject_note": s.reject_note or "",
            "override_buffer": bool(s.override_buffer), "override_note": s.override_note or "",
            "approved_by": s.approved_by or "", "approved_at": _iso(s.approved_at),
            "delivered_by": s.delivered_by or "", "delivered_at": _iso(s.delivered_at),
            "returned_by": s.returned_by or "", "returned_at": _iso(s.returned_at),
        })
    return d


# ═══════════════════════════════════════════════════════════════════
#  PÚBLICO — crear solicitud desde la landing (sin token)
# ═══════════════════════════════════════════════════════════════════
class SolicitudIn(BaseModel):
    first_name: str = ""
    last_name: str = ""
    phone: str = ""
    email: str = ""
    institution_name: str = ""
    institution_role: str = ""
    activity_type: str = ""
    event_location: str = ""
    event_description: str = ""
    event_date: Optional[str] = ""
    pickup_date: Optional[str] = ""
    pickup_time: Optional[str] = ""
    return_date: Optional[str] = ""
    return_time: Optional[str] = ""
    quantity: int = 1
    observaciones: str = ""
    additional_interest: Union[str, List[str]] = ""
    terms_accepted: bool = False
    terms_version: Optional[str] = ""
    source: str = "web_atriles"


@router.post("/solicitudes", status_code=201)
def crear_solicitud(body: SolicitudIn, db: Session = Depends(get_db)):
    """Endpoint público usado por la landing. Crea la solicitud en estado PENDIENTE."""
    if not (body.first_name.strip() or body.last_name.strip()):
        raise HTTPException(400, "Falta el nombre del solicitante.")
    if not body.institution_name.strip():
        raise HTTPException(400, "Falta la institución u organización.")
    # additional_interest puede venir como lista o string
    if isinstance(body.additional_interest, list):
        interes = ", ".join(str(x).strip() for x in body.additional_interest if str(x).strip())
    else:
        interes = (body.additional_interest or "").strip()
    s = AtrilSolicitud(
        numero=_next_numero(db), estado="pendiente",
        first_name=body.first_name.strip(), last_name=body.last_name.strip(),
        phone=body.phone.strip(), email=body.email.strip().lower(),
        institution_name=body.institution_name.strip(), institution_role=body.institution_role.strip(),
        activity_type=body.activity_type.strip(), event_location=body.event_location.strip(),
        event_description=(body.event_description or "").strip(),
        event_date=_d(body.event_date),
        pickup_date=_d(body.pickup_date), pickup_time=(body.pickup_time or "").strip()[:5],
        return_date=_d(body.return_date), return_time=(body.return_time or "").strip()[:5],
        quantity=max(1, int(body.quantity or 1)), observaciones=(body.observaciones or "").strip(),
        additional_interest=interes[:300],
        terms_accepted=bool(body.terms_accepted), terms_version=(body.terms_version or "").strip()[:40],
        source=(body.source or "web_atriles").strip(),
    )
    db.add(s); db.flush()
    _audit(db, "solicitud_recibida", f"Solicitud {s.numero} recibida desde {s.source}", solicitud_id=s.id)
    db.commit(); db.refresh(s)
    return {"success": True, "request_id": s.numero, "status": "pending"}


# ═══════════════════════════════════════════════════════════════════
#  GESTIÓN
# ═══════════════════════════════════════════════════════════════════
@router.get("/solicitudes")
def listar_solicitudes(estado: str = "", q: str = "", institucion: str = "",
                       desde: str = "", hasta: str = "",
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    _refresh_vencidas(db)
    query = db.query(AtrilSolicitud)
    if estado and estado != "todas":
        query = query.filter(AtrilSolicitud.estado == estado)
    if institucion:
        query = query.filter(AtrilSolicitud.institution_name.ilike(f"%{institucion}%"))
    dd, hh = _d(desde), _d(hasta)
    if dd:
        query = query.filter(AtrilSolicitud.event_date >= dd)
    if hh:
        query = query.filter(AtrilSolicitud.event_date <= hh)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            (AtrilSolicitud.first_name.ilike(like)) | (AtrilSolicitud.last_name.ilike(like)) |
            (AtrilSolicitud.institution_name.ilike(like)) | (AtrilSolicitud.phone.ilike(like)) |
            (AtrilSolicitud.numero.ilike(like)) | (AtrilSolicitud.email.ilike(like)))
    return [_sol_dict(s) for s in query.order_by(AtrilSolicitud.id.desc()).all()]


@router.get("/solicitudes/{sid}")
def detalle_solicitud(sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    s = db.query(AtrilSolicitud).filter(AtrilSolicitud.id == sid).first()
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    cfg = _get_config(db)
    d = _sol_dict(s, full=True)
    d["disponibilidad"] = _disponibilidad_info(db, s, cfg)
    hist = db.query(AtrilSolicitud).filter(
        AtrilSolicitud.id != s.id,
        ((AtrilSolicitud.phone == s.phone) & (s.phone != "")) |
        ((AtrilSolicitud.email == s.email) & (s.email != "")),
    ).order_by(AtrilSolicitud.id.desc()).all()
    d["historial_solicitante"] = [
        {"numero": h.numero, "institution_name": h.institution_name, "quantity": h.quantity,
         "estado": h.estado, "event_date": _iso(h.event_date)} for h in hist]
    logs = db.query(AtrilAudit).filter(AtrilAudit.solicitud_id == s.id).order_by(AtrilAudit.id).all()
    d["auditoria"] = [{"accion": l.accion, "detalle": l.detalle, "usuario": l.usuario, "fecha": _iso(l.created_at)} for l in logs]
    return d


@router.get("/solicitudes/{sid}/disponibilidad")
def disponibilidad_solicitud(sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    s = db.query(AtrilSolicitud).filter(AtrilSolicitud.id == sid).first()
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    return _disponibilidad_info(db, s, _get_config(db))


class EstadoIn(BaseModel):
    estado: str


@router.put("/solicitudes/{sid}/estado")
def cambiar_estado(sid: int, body: EstadoIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    s = db.query(AtrilSolicitud).filter(AtrilSolicitud.id == sid).first()
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    if body.estado not in ESTADOS:
        raise HTTPException(400, "Estado inválido")
    prev = s.estado; s.estado = body.estado
    _audit(db, "cambio_estado", f"{prev} → {body.estado}", usuario=user.username, solicitud_id=s.id)
    db.commit()
    return _sol_dict(s, full=True)


class AprobarIn(BaseModel):
    override: bool = False
    override_note: Optional[str] = ""


@router.post("/solicitudes/{sid}/aprobar")
def aprobar(sid: int, body: AprobarIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    s = db.query(AtrilSolicitud).filter(AtrilSolicitud.id == sid).first()
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    if s.estado in ("entregada", "devuelta"):
        raise HTTPException(400, "La solicitud ya fue entregada/devuelta.")
    cfg = _get_config(db)
    disp = _available_qty(db, s.pickup_date, s.return_date, cfg, exclude_id=s.id)
    if (s.quantity or 0) > disp and not body.override:
        raise HTTPException(409, f"Solo hay {disp} atriles disponibles de {s.quantity} solicitados. Confirmá el override.")
    s.estado = "reservada"
    s.approved_by = user.username
    s.approved_at = _utcnow()
    if body.override and (s.quantity or 0) > disp:
        s.override_buffer = True
        s.override_note = (body.override_note or "").strip()
        _audit(db, "override", f"Aprobada con override ({disp} libres / {s.quantity} pedidos). {s.override_note}",
               usuario=user.username, solicitud_id=s.id)
    _audit(db, "aprobada", f"Reservada: {s.quantity} atril(es).", usuario=user.username, solicitud_id=s.id)
    db.commit(); db.refresh(s)
    return _sol_dict(s, full=True)


class RechazarIn(BaseModel):
    motivo: str = "Otro"
    nota: Optional[str] = ""


@router.post("/solicitudes/{sid}/rechazar")
def rechazar(sid: int, body: RechazarIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    s = db.query(AtrilSolicitud).filter(AtrilSolicitud.id == sid).first()
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    s.estado = "rechazada"
    s.reject_reason = body.motivo or "Otro"
    s.reject_note = (body.nota or "").strip()
    _audit(db, "rechazada", f"{s.reject_reason}. {s.reject_note}", usuario=user.username, solicitud_id=s.id)
    db.commit(); db.refresh(s)
    return _sol_dict(s, full=True)


@router.post("/solicitudes/{sid}/cancelar")
def cancelar(sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    s = db.query(AtrilSolicitud).filter(AtrilSolicitud.id == sid).first()
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    s.estado = "cancelada"
    _audit(db, "cancelada", "Solicitud cancelada", usuario=user.username, solicitud_id=s.id)
    cfg = _get_config(db)
    alerta = None
    for e in db.query(AtrilSolicitud).filter(AtrilSolicitud.estado == "lista_espera").all():
        if _disponibilidad_info(db, e, cfg)["estado"] in ("ok", "parcial"):
            alerta = e.numero; break
    db.commit(); db.refresh(s)
    out = _sol_dict(s, full=True); out["waitlist_alert"] = alerta
    return out


@router.post("/solicitudes/{sid}/lista-espera")
def a_lista_espera(sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    s = db.query(AtrilSolicitud).filter(AtrilSolicitud.id == sid).first()
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    s.estado = "lista_espera"
    _audit(db, "lista_espera", "Movida a lista de espera", usuario=user.username, solicitud_id=s.id)
    db.commit(); db.refresh(s)
    return _sol_dict(s, full=True)


class EntregarIn(BaseModel):
    nota: Optional[str] = ""


@router.post("/solicitudes/{sid}/entregar")
def entregar(sid: int, body: EntregarIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    s = db.query(AtrilSolicitud).filter(AtrilSolicitud.id == sid).first()
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    if s.estado not in ("aprobada", "reservada"):
        raise HTTPException(400, "Solo se pueden entregar solicitudes reservadas/aprobadas.")
    s.estado = "entregada"
    s.delivered_by = user.username
    s.delivered_at = _utcnow()
    _audit(db, "entregada", f"Entregados {s.quantity} atril(es). {body.nota or ''}", usuario=user.username, solicitud_id=s.id)
    db.commit(); db.refresh(s)
    return _sol_dict(s, full=True)


class DevolverIn(BaseModel):
    nota: Optional[str] = ""
    reparacion_cantidad: int = 0     # cuántos volvieron para reparación
    reparacion_dias: int = 7         # días que quedan fuera de servicio


@router.post("/solicitudes/{sid}/devolver")
def devolver(sid: int, body: DevolverIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    s = db.query(AtrilSolicitud).filter(AtrilSolicitud.id == sid).first()
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    if s.estado not in ("entregada", "vencida"):
        raise HTTPException(400, "Solo se pueden devolver préstamos entregados.")
    s.estado = "devuelta"
    s.returned_by = user.username
    s.returned_at = _utcnow()
    _audit(db, "devuelta", f"Devolución registrada. {body.nota or ''}", usuario=user.username, solicitud_id=s.id)
    # Si algunos volvieron para reparación → bloqueo de stock (no vuelven automáticamente)
    rc = max(0, int(body.reparacion_cantidad or 0))
    if rc > 0:
        hoy = _today_ar()
        db.add(AtrilBloqueo(cantidad=rc, motivo="reparacion", desde=hoy,
                            hasta=hoy + timedelta(days=max(1, int(body.reparacion_dias or 7))),
                            nota=f"Devolución {s.numero}", created_by=user.username))
        _audit(db, "reparacion", f"{rc} atril(es) a reparación tras {s.numero}.", usuario=user.username, solicitud_id=s.id)
    db.commit(); db.refresh(s)
    return _sol_dict(s, full=True)


def _refresh_vencidas(db: Session):
    hoy = _today_ar()
    rows = db.query(AtrilSolicitud).filter(
        AtrilSolicitud.estado == "entregada",
        AtrilSolicitud.return_date != None, AtrilSolicitud.return_date < hoy).all()
    if rows:
        for s in rows:
            s.estado = "vencida"
        db.commit()


# ═══════════════════════════════════════════════════════════════════
#  BLOQUEOS (por cantidad)
# ═══════════════════════════════════════════════════════════════════
@router.get("/bloqueos")
def listar_bloqueos(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    rows = db.query(AtrilBloqueo).order_by(AtrilBloqueo.desde.desc()).all()
    return [{"id": b.id, "cantidad": b.cantidad, "motivo": b.motivo,
             "desde": _iso(b.desde), "hasta": _iso(b.hasta), "nota": b.nota or ""} for b in rows]


class BloqueoIn(BaseModel):
    cantidad: int = 1
    motivo: str = "mantenimiento"
    desde: str
    hasta: str
    nota: Optional[str] = ""


@router.post("/bloqueos", status_code=201)
def crear_bloqueo(body: BloqueoIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    desde, hasta = _d(body.desde), _d(body.hasta)
    if not desde or not hasta or hasta < desde:
        raise HTTPException(400, "Rango de fechas inválido.")
    if (body.cantidad or 0) < 1:
        raise HTTPException(400, "La cantidad debe ser al menos 1.")
    b = AtrilBloqueo(cantidad=int(body.cantidad), motivo=body.motivo or "mantenimiento",
                     desde=desde, hasta=hasta, nota=(body.nota or "").strip(), created_by=user.username)
    db.add(b)
    _audit(db, "bloqueo", f"{body.cantidad} atril(es): {body.motivo} {body.desde}→{body.hasta}", usuario=user.username)
    db.commit(); db.refresh(b)
    return {"id": b.id}


@router.delete("/bloqueos/{bid}", status_code=204)
def borrar_bloqueo(bid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    b = db.query(AtrilBloqueo).filter(AtrilBloqueo.id == bid).first()
    if b:
        db.delete(b); db.commit()


# ═══════════════════════════════════════════════════════════════════
#  CALENDARIO
# ═══════════════════════════════════════════════════════════════════
@router.get("/calendario")
def calendario(desde: str = "", hasta: str = "",
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    _refresh_vencidas(db)
    cfg = _get_config(db)
    dd = _d(desde) or _today_ar().replace(day=1)
    hh = _d(hasta) or (dd + timedelta(days=62))
    eventos = []
    rows = db.query(AtrilSolicitud).filter(
        AtrilSolicitud.estado.in_(OCCUPYING + ("devuelta",)),
        AtrilSolicitud.pickup_date != None, AtrilSolicitud.return_date != None).all()
    for s in rows:
        if s.return_date < dd or s.pickup_date > hh:
            continue
        eventos.append({
            "id": s.id, "numero": s.numero, "estado": s.estado,
            "institution_name": s.institution_name, "nombre": f"{s.first_name} {s.last_name}".strip(),
            "quantity": s.quantity, "pickup_date": _iso(s.pickup_date), "return_date": _iso(s.return_date),
            "buffer_hasta": _iso(_occupied_until(s.return_date, cfg)),
        })
    for b in db.query(AtrilBloqueo).all():
        if b.hasta < dd or b.desde > hh:
            continue
        eventos.append({
            "id": f"b{b.id}", "numero": "Bloqueo", "estado": "bloqueo",
            "institution_name": b.motivo, "nombre": f"{b.cantidad} atril(es)", "quantity": b.cantidad,
            "pickup_date": _iso(b.desde), "return_date": _iso(b.hasta), "buffer_hasta": "",
        })
    return {"desde": _iso(dd), "hasta": _iso(hh), "eventos": eventos}


# ═══════════════════════════════════════════════════════════════════
#  DASHBOARD / ESTADÍSTICAS
# ═══════════════════════════════════════════════════════════════════
@router.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    _refresh_vencidas(db)
    hoy = _today_ar()
    cfg = _get_config(db)
    stock = int(cfg.get("stock_total", 0) or 0)
    pendientes = db.query(AtrilSolicitud).filter(AtrilSolicitud.estado.in_(["pendiente", "en_revision"])).count()
    activos = db.query(AtrilSolicitud).filter(AtrilSolicitud.estado.in_(["reservada", "entregada"])).count()
    prestados = sum(s.quantity or 0 for s in db.query(AtrilSolicitud).filter(AtrilSolicitud.estado == "entregada").all())
    disponibles_hoy = _available_qty(db, hoy, hoy, cfg)
    prox7 = db.query(AtrilSolicitud).filter(
        AtrilSolicitud.estado == "reservada",
        AtrilSolicitud.pickup_date >= hoy, AtrilSolicitud.pickup_date <= hoy + timedelta(days=7)).count()
    dev_hoy = db.query(AtrilSolicitud).filter(
        AtrilSolicitud.estado == "entregada", AtrilSolicitud.return_date == hoy).count()
    dev_venc = db.query(AtrilSolicitud).filter(AtrilSolicitud.estado == "vencida").count()
    alertas = []
    if pendientes:
        alertas.append(f"Hay {pendientes} solicitud(es) pendiente(s) de revisión.")
    dev_manana = db.query(AtrilSolicitud).filter(
        AtrilSolicitud.estado == "entregada", AtrilSolicitud.return_date == hoy + timedelta(days=1)).count()
    if dev_manana:
        alertas.append(f"Mañana deben devolverse {dev_manana} préstamo(s).")
    if dev_venc:
        alertas.append(f"Hay {dev_venc} préstamo(s) con devolución VENCIDA.")
    for e in db.query(AtrilSolicitud).filter(AtrilSolicitud.estado == "lista_espera").all():
        if _disponibilidad_info(db, e, cfg)["estado"] in ("ok", "parcial"):
            alertas.append(f"La solicitud {e.numero} (lista de espera) ahora tiene disponibilidad.")
    return {
        "pendientes": pendientes, "activos": activos, "disponibles_hoy": disponibles_hoy,
        "prestados": prestados, "total_unidades": stock,
        "reservas_prox7": prox7, "devoluciones_hoy": dev_hoy, "devoluciones_vencidas": dev_venc,
        "alertas": alertas,
    }


@router.get("/estadisticas")
def estadisticas(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    rows = db.query(AtrilSolicitud).all()
    por_mes, por_tipo, interes = {}, {}, {}
    instituciones, recur = set(), {}
    atriles_prestados = aprob = recha = 0
    for s in rows:
        if s.event_date:
            k = s.event_date.strftime("%Y-%m"); por_mes[k] = por_mes.get(k, 0) + 1
        if s.activity_type:
            por_tipo[s.activity_type] = por_tipo.get(s.activity_type, 0) + 1
        if s.institution_name:
            instituciones.add(s.institution_name.lower())
        if s.estado in ("entregada", "devuelta"):
            atriles_prestados += s.quantity or 0
        if s.estado in ("aprobada", "reservada", "entregada", "devuelta"):
            aprob += 1
        if s.estado == "rechazada":
            recha += 1
        if s.additional_interest:
            for it in s.additional_interest.split(","):
                it = it.strip()
                if it:
                    interes[it] = interes.get(it, 0) + 1
        key = (s.phone or s.email or "").strip().lower()
        if key:
            recur[key] = recur.get(key, 0) + 1
    recurrentes = sum(1 for v in recur.values() if v > 1)
    total = len(rows)
    return {"total": total, "por_mes": por_mes, "por_tipo": por_tipo,
            "instituciones": len(instituciones), "atriles_prestados": atriles_prestados,
            "aprobadas": aprob, "rechazadas": recha,
            "pct_aprobadas": round(100 * aprob / total, 1) if total else 0,
            "recurrentes": recurrentes, "intereses": interes}


# ═══════════════════════════════════════════════════════════════════
#  CONFIGURACIÓN
# ═══════════════════════════════════════════════════════════════════
@router.get("/config")
def get_config(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    return {"data": _get_config(db), "can_edit": _can(user, db, "edit")}


class ConfigIn(BaseModel):
    data: dict


@router.put("/config")
def set_config(body: ConfigIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    row = db.query(AtrilConfig).filter(AtrilConfig.id == 1).first()
    cur = _get_config(db); cur.update(body.data or {})
    if not row:
        row = AtrilConfig(id=1, data=json.dumps(cur)); db.add(row)
    else:
        row.data = json.dumps(cur)
    _audit(db, "config", "Configuración actualizada", usuario=user.username)
    db.commit()
    return {"data": cur}


@router.get("/solicitudes/{sid}/mensaje")
def mensaje_aprobacion(sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    s = db.query(AtrilSolicitud).filter(AtrilSolicitud.id == sid).first()
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    cfg = _get_config(db)
    texto = (
        f"Hola {s.first_name}. Tu solicitud de préstamo de atriles de Sur Maderas "
        f"({s.numero}) fue aprobada.\n"
        f"Cantidad: {s.quantity} atril(es).\n"
        f"Retiro: {_iso(s.pickup_date)}{(' ' + s.pickup_time) if s.pickup_time else ''} — {cfg.get('sucursal_retiro','')}.\n"
        f"Devolución: {_iso(s.return_date)}{(' ' + s.return_time) if s.return_time else ''}.\n"
        f"{cfg.get('texto_condiciones','')}"
    )
    wa = "".join(ch for ch in (s.phone or "") if ch.isdigit())
    return {"texto": texto, "whatsapp": wa}

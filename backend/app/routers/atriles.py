"""Préstamo de atriles para instituciones — Fase 1.

SOLICITUD WEB → REVISIÓN → APROBACIÓN → RESERVA → ENTREGA → DEVOLUCIÓN.

- La creación pública (desde surmaderas.com.ar/atriles/) no requiere token.
- La gestión requiere permiso del módulo 'prestamos_atriles' (edit para acciones).
- Cada atril es una unidad individual. La disponibilidad respeta un buffer de
  días hábiles entre la devolución de un préstamo y la siguiente entrega.
"""
import json
from datetime import datetime, timezone, timedelta, date
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models.users import User
from app.models.atriles import (
    AtrilUnidad, AtrilSolicitud, AtrilAsignacion, AtrilBloqueo, AtrilConfig, AtrilAudit,
)
from app.permissions import effective_permissions, LEVEL_RANK

router = APIRouter(prefix="/atriles", tags=["atriles"])

AR = timezone(timedelta(hours=-3))

# Estados que ocupan la unidad (bloquean disponibilidad)
OCCUPYING = ("aprobada", "reservada", "entregada", "vencida")
# Estados de solicitud válidos
ESTADOS = ["pendiente", "en_revision", "aprobada", "rechazada", "cancelada",
           "lista_espera", "reservada", "entregada", "devuelta", "vencida"]

DEFAULT_CONFIG = {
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


# ── Helpers de tiempo / config ────────────────────────────────────
def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _today_ar() -> date:
    return _utcnow().astimezone(AR).date()


def _d(s) -> Optional[date]:
    if not s:
        return None
    if isinstance(s, date):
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
    # saneo
    if not cfg.get("dias_laborales"):
        cfg["dias_laborales"] = [0, 1, 2, 3, 4]
    return cfg


def _add_business_days(d: date, n: int, laborales: set, feriados: set) -> date:
    """Devuelve la fecha resultante de sumar n días hábiles a d (sin contar d)."""
    if n <= 0:
        return d
    cur = d
    added = 0
    guard = 0
    while added < n and guard < 400:
        cur = cur + timedelta(days=1)
        guard += 1
        if cur.weekday() in laborales and cur.isoformat() not in feriados:
            added += 1
    return cur


def _occupied_until(ret: date, cfg: dict) -> date:
    laborales = set(cfg.get("dias_laborales", [0, 1, 2, 3, 4]))
    feriados = set(cfg.get("feriados", []))
    return _add_business_days(ret, int(cfg.get("buffer_dias", 2) or 0), laborales, feriados)


def _ranges_overlap(a1: date, a2: date, b1: date, b2: date) -> bool:
    return a1 <= b2 and b1 <= a2


# ── Disponibilidad ────────────────────────────────────────────────
def _available_units(db: Session, pickup: date, ret: date, cfg: dict,
                     exclude_solicitud_id: Optional[int] = None) -> List[AtrilUnidad]:
    """Unidades libres para el período [pickup, ret] respetando buffer y bloqueos."""
    if not pickup or not ret:
        return []
    end_r = _occupied_until(ret, cfg)
    units = db.query(AtrilUnidad).filter(
        AtrilUnidad.activo == True,
        AtrilUnidad.estado.notin_(["fuera_servicio", "mantenimiento"]),
    ).order_by(AtrilUnidad.orden, AtrilUnidad.codigo).all()

    # Bloqueos manuales que se solapan
    bloqueos = db.query(AtrilBloqueo).all()
    bloq_by_unit: dict = {}
    for b in bloqueos:
        if _ranges_overlap(pickup, end_r, b.desde, b.hasta):
            bloq_by_unit.setdefault(b.unidad_id, True)

    # Asignaciones activas que se solapan (con buffer)
    asigs = db.query(AtrilAsignacion).join(AtrilSolicitud).filter(
        AtrilSolicitud.estado.in_(OCCUPYING),
        AtrilAsignacion.devuelto == False,
    ).all()
    busy: dict = {}
    for a in asigs:
        s = a.solicitud
        if exclude_solicitud_id and s.id == exclude_solicitud_id:
            continue
        if not s.pickup_date or not s.return_date:
            continue
        end_i = _occupied_until(s.return_date, cfg)
        if _ranges_overlap(pickup, end_r, s.pickup_date, end_i):
            busy.setdefault(a.unidad_id, True)

    free = [u for u in units if u.id not in bloq_by_unit and u.id not in busy]
    return free


def _disponibilidad_info(db: Session, s: AtrilSolicitud, cfg: dict) -> dict:
    free = _available_units(db, s.pickup_date, s.return_date, cfg, exclude_solicitud_id=s.id)
    n = len(free)
    q = s.quantity or 0
    if q <= 0:
        estado = "ok"
    elif n >= q:
        estado = "ok"
    elif n > 0:
        estado = "parcial"
    else:
        estado = "sin"
    return {
        "estado": estado, "disponibles": n, "solicitados": q,
        "unidades_libres": [{"id": u.id, "codigo": u.codigo} for u in free],
    }


# ── Numeración ────────────────────────────────────────────────────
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
        n += 1
        numero = f"{prefix}{n:04d}"
    return numero


def _audit(db: Session, accion: str, detalle: str = "", usuario: str = "",
           solicitud_id: Optional[int] = None, unidad_id: Optional[int] = None):
    db.add(AtrilAudit(accion=accion, detalle=detalle, usuario=usuario,
                      solicitud_id=solicitud_id, unidad_id=unidad_id))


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


def _sol_dict(s: AtrilSolicitud, db: Session, full: bool = False) -> dict:
    asigs = [{"id": a.id, "unidad_id": a.unidad_id,
              "codigo": a.unidad.codigo if a.unidad else "",
              "devuelto": bool(a.devuelto), "estado_devolucion": a.estado_devolucion or ""}
             for a in s.asignaciones]
    d = {
        "id": s.id, "numero": s.numero, "estado": s.estado,
        "first_name": s.first_name, "last_name": s.last_name,
        "nombre": f"{s.first_name} {s.last_name}".strip(),
        "phone": s.phone, "email": s.email,
        "institution_name": s.institution_name, "institution_role": s.institution_role,
        "activity_type": s.activity_type, "event_location": s.event_location,
        "event_description": s.event_description,
        "event_date": _iso(s.event_date), "pickup_date": _iso(s.pickup_date),
        "return_date": _iso(s.return_date), "quantity": s.quantity,
        "observaciones": s.observaciones or "",
        "additional_interest": s.additional_interest or "",
        "source": s.source or "", "created_at": _iso(s.created_at),
        "asignaciones": asigs, "atriles": [a["codigo"] for a in asigs],
    }
    if full:
        d.update({
            "reject_reason": s.reject_reason or "", "reject_note": s.reject_note or "",
            "override_buffer": bool(s.override_buffer), "override_note": s.override_note or "",
            "approved_by": s.approved_by or "", "approved_at": _iso(s.approved_at),
            "delivered_by": s.delivered_by or "", "delivered_at": _iso(s.delivered_at),
            "returned_by": s.returned_by or "", "returned_at": _iso(s.returned_at),
        })
    return d


def _unidad_dict(u: AtrilUnidad) -> dict:
    return {"id": u.id, "codigo": u.codigo, "estado": u.estado,
            "observaciones": u.observaciones or "", "activo": bool(u.activo), "orden": u.orden}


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
    return_date: Optional[str] = ""
    quantity: int = 1
    observaciones: str = ""
    additional_interest: str = ""
    source: str = "web_atriles"


@router.post("/solicitudes", status_code=201)
def crear_solicitud(body: SolicitudIn, db: Session = Depends(get_db)):
    """Endpoint público usado por la landing. Crea la solicitud en estado PENDIENTE."""
    if not (body.first_name.strip() or body.last_name.strip()):
        raise HTTPException(400, "Falta el nombre del solicitante.")
    if not body.institution_name.strip():
        raise HTTPException(400, "Falta la institución u organización.")
    s = AtrilSolicitud(
        numero=_next_numero(db), estado="pendiente",
        first_name=body.first_name.strip(), last_name=body.last_name.strip(),
        phone=body.phone.strip(), email=body.email.strip().lower(),
        institution_name=body.institution_name.strip(), institution_role=body.institution_role.strip(),
        activity_type=body.activity_type.strip(), event_location=body.event_location.strip(),
        event_description=(body.event_description or "").strip(),
        event_date=_d(body.event_date), pickup_date=_d(body.pickup_date), return_date=_d(body.return_date),
        quantity=max(1, int(body.quantity or 1)), observaciones=(body.observaciones or "").strip(),
        additional_interest=(body.additional_interest or "").strip(),
        source=(body.source or "web_atriles").strip(),
    )
    db.add(s); db.flush()
    _audit(db, "solicitud_recibida", f"Solicitud {s.numero} recibida desde {s.source}", solicitud_id=s.id)
    db.commit(); db.refresh(s)
    return {"success": True, "request_id": s.numero, "status": "pending"}


# ═══════════════════════════════════════════════════════════════════
#  GESTIÓN (requiere permiso)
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
            (AtrilSolicitud.numero.ilike(like)) | (AtrilSolicitud.email.ilike(like))
        )
    rows = query.order_by(AtrilSolicitud.id.desc()).all()
    return [_sol_dict(s, db) for s in rows]


@router.get("/solicitudes/{sid}")
def detalle_solicitud(sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    s = db.query(AtrilSolicitud).filter(AtrilSolicitud.id == sid).first()
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    cfg = _get_config(db)
    d = _sol_dict(s, db, full=True)
    d["disponibilidad"] = _disponibilidad_info(db, s, cfg)
    # Historial del solicitante (por teléfono o email)
    hist = db.query(AtrilSolicitud).filter(
        AtrilSolicitud.id != s.id,
        ((AtrilSolicitud.phone == s.phone) & (s.phone != "")) |
        ((AtrilSolicitud.email == s.email) & (s.email != "")),
    ).order_by(AtrilSolicitud.id.desc()).all()
    d["historial_solicitante"] = [
        {"numero": h.numero, "institution_name": h.institution_name, "quantity": h.quantity,
         "estado": h.estado, "event_date": _iso(h.event_date)} for h in hist]
    # Auditoría
    logs = db.query(AtrilAudit).filter(AtrilAudit.solicitud_id == s.id).order_by(AtrilAudit.id).all()
    d["auditoria"] = [{"accion": l.accion, "detalle": l.detalle, "usuario": l.usuario,
                       "fecha": _iso(l.created_at)} for l in logs]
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
    prev = s.estado
    s.estado = body.estado
    _audit(db, "cambio_estado", f"{prev} → {body.estado}", usuario=user.username, solicitud_id=s.id)
    db.commit()
    return _sol_dict(s, db, full=True)


class AprobarIn(BaseModel):
    unidad_ids: List[int] = []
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
    info = _disponibilidad_info(db, s, cfg)
    libres_ids = [u["id"] for u in info["unidades_libres"]]

    # Selección de unidades: manual o automática
    if body.unidad_ids:
        chosen = body.unidad_ids[: (s.quantity or len(body.unidad_ids))]
    else:
        chosen = libres_ids[: (s.quantity or 0)]

    # Validaciones de override
    conflict = [uid for uid in chosen if uid not in libres_ids]
    if conflict and not body.override:
        raise HTTPException(409, "Algunas unidades no están libres para estas fechas. Confirmá el override.")
    if (s.quantity or 0) > len(libres_ids) and not body.override:
        raise HTTPException(409, f"Solo hay {len(libres_ids)} atriles libres de {s.quantity} solicitados. Confirmá el override.")
    if not chosen:
        raise HTTPException(400, "No hay unidades para asignar.")

    # Validar que no sean fuera de servicio
    for uid in chosen:
        u = db.query(AtrilUnidad).filter(AtrilUnidad.id == uid).first()
        if not u or not u.activo or u.estado in ("fuera_servicio",):
            raise HTTPException(400, f"La unidad #{uid} no puede asignarse (fuera de servicio).")

    # Limpiar asignaciones previas no devueltas
    for a in list(s.asignaciones):
        if not a.devuelto:
            db.delete(a)
    db.flush()

    for uid in chosen:
        db.add(AtrilAsignacion(solicitud_id=s.id, unidad_id=uid))
        u = db.query(AtrilUnidad).filter(AtrilUnidad.id == uid).first()
        if u and u.estado == "disponible":
            u.estado = "reservado"

    s.estado = "reservada"
    s.approved_by = user.username
    s.approved_at = _utcnow()
    if body.override:
        s.override_buffer = True
        s.override_note = (body.override_note or "").strip()
        _audit(db, "override", f"Aprobada con override: {s.override_note}", usuario=user.username, solicitud_id=s.id)
    codes = ", ".join(sorted(u.codigo for u in db.query(AtrilUnidad).filter(AtrilUnidad.id.in_(chosen)).all()))
    _audit(db, "aprobada", f"Reservada. Atriles: {codes}", usuario=user.username, solicitud_id=s.id)
    db.commit(); db.refresh(s)
    return _sol_dict(s, db, full=True)


class RechazarIn(BaseModel):
    motivo: str = "Otro"
    nota: Optional[str] = ""


@router.post("/solicitudes/{sid}/rechazar")
def rechazar(sid: int, body: RechazarIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    s = db.query(AtrilSolicitud).filter(AtrilSolicitud.id == sid).first()
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    for a in list(s.asignaciones):
        if not a.devuelto and a.unidad and a.unidad.estado == "reservado":
            a.unidad.estado = "disponible"
        db.delete(a)
    s.estado = "rechazada"
    s.reject_reason = body.motivo or "Otro"
    s.reject_note = (body.nota or "").strip()
    _audit(db, "rechazada", f"{s.reject_reason}. {s.reject_note}", usuario=user.username, solicitud_id=s.id)
    db.commit(); db.refresh(s)
    return _sol_dict(s, db, full=True)


@router.post("/solicitudes/{sid}/cancelar")
def cancelar(sid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    s = db.query(AtrilSolicitud).filter(AtrilSolicitud.id == sid).first()
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    for a in list(s.asignaciones):
        if not a.devuelto and a.unidad and a.unidad.estado == "reservado":
            a.unidad.estado = "disponible"
        db.delete(a)
    s.estado = "cancelada"
    _audit(db, "cancelada", "Solicitud cancelada", usuario=user.username, solicitud_id=s.id)
    # ¿Liberó disponibilidad para alguien en lista de espera?
    espera = db.query(AtrilSolicitud).filter(AtrilSolicitud.estado == "lista_espera").all()
    alerta = None
    cfg = _get_config(db)
    for e in espera:
        info = _disponibilidad_info(db, e, cfg)
        if info["estado"] in ("ok", "parcial"):
            alerta = e.numero
            break
    db.commit(); db.refresh(s)
    out = _sol_dict(s, db, full=True)
    out["waitlist_alert"] = alerta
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
    return _sol_dict(s, db, full=True)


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
    if not s.asignaciones:
        raise HTTPException(400, "No hay atriles asignados.")
    for a in s.asignaciones:
        if a.unidad:
            a.unidad.estado = "prestado"
    s.estado = "entregada"
    s.delivered_by = user.username
    s.delivered_at = _utcnow()
    codes = ", ".join(sorted([a.unidad.codigo for a in s.asignaciones if a.unidad]))
    _audit(db, "entregada", f"Entregados: {codes}. {body.nota or ''}", usuario=user.username, solicitud_id=s.id)
    db.commit(); db.refresh(s)
    return _sol_dict(s, db, full=True)


class DevItem(BaseModel):
    asignacion_id: int
    estado: str = "buen_estado"   # buen_estado | limpieza | reparacion | fuera_servicio


class DevolverIn(BaseModel):
    items: List[DevItem] = []
    nota: Optional[str] = ""


@router.post("/solicitudes/{sid}/devolver")
def devolver(sid: int, body: DevolverIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    s = db.query(AtrilSolicitud).filter(AtrilSolicitud.id == sid).first()
    if not s:
        raise HTTPException(404, "Solicitud no encontrada")
    if s.estado not in ("entregada", "vencida"):
        raise HTTPException(400, "Solo se pueden devolver préstamos entregados.")
    by_id = {it.asignacion_id: it.estado for it in body.items}
    for a in s.asignaciones:
        est = by_id.get(a.id, "buen_estado")
        a.devuelto = True
        a.estado_devolucion = est
        if a.unidad:
            if est in ("reparacion", "fuera_servicio"):
                a.unidad.estado = "fuera_servicio" if est == "fuera_servicio" else "mantenimiento"
            else:
                # Buen estado / limpieza → vuelve a disponible (el buffer lo controla la disponibilidad)
                a.unidad.estado = "disponible"
            if est != "buen_estado":
                a.unidad.observaciones = f"Devolución {s.numero}: {est}"
    s.estado = "devuelta"
    s.returned_by = user.username
    s.returned_at = _utcnow()
    _audit(db, "devuelta", f"Devolución registrada. {body.nota or ''}", usuario=user.username, solicitud_id=s.id)
    db.commit(); db.refresh(s)
    return _sol_dict(s, db, full=True)


# ── Vencidas (recalcular) ─────────────────────────────────────────
def _refresh_vencidas(db: Session):
    hoy = _today_ar()
    rows = db.query(AtrilSolicitud).filter(
        AtrilSolicitud.estado == "entregada",
        AtrilSolicitud.return_date != None,
        AtrilSolicitud.return_date < hoy,
    ).all()
    changed = False
    for s in rows:
        s.estado = "vencida"
        changed = True
    if changed:
        db.commit()


# ═══════════════════════════════════════════════════════════════════
#  INVENTARIO
# ═══════════════════════════════════════════════════════════════════
@router.get("/inventario")
def inventario(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    rows = db.query(AtrilUnidad).order_by(AtrilUnidad.orden, AtrilUnidad.codigo).all()
    return [_unidad_dict(u) for u in rows]


class UnidadIn(BaseModel):
    codigo: Optional[str] = ""
    estado: Optional[str] = "disponible"
    observaciones: Optional[str] = ""
    activo: Optional[bool] = True


@router.post("/inventario", status_code=201)
def crear_unidad(body: UnidadIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    codigo = (body.codigo or "").strip().upper()
    if not codigo:
        n = db.query(AtrilUnidad).count() + 1
        codigo = f"ATRIL-{n:03d}"
        while db.query(AtrilUnidad).filter(AtrilUnidad.codigo == codigo).first():
            n += 1; codigo = f"ATRIL-{n:03d}"
    if db.query(AtrilUnidad).filter(AtrilUnidad.codigo == codigo).first():
        raise HTTPException(409, "Ya existe un atril con ese código.")
    u = AtrilUnidad(codigo=codigo, estado=body.estado or "disponible",
                    observaciones=(body.observaciones or "").strip(),
                    activo=bool(body.activo), orden=db.query(AtrilUnidad).count())
    db.add(u); db.flush()
    _audit(db, "unidad_alta", f"Alta {codigo}", usuario=user.username, unidad_id=u.id)
    db.commit(); db.refresh(u)
    return _unidad_dict(u)


@router.put("/inventario/{uid}")
def editar_unidad(uid: int, body: UnidadIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    u = db.query(AtrilUnidad).filter(AtrilUnidad.id == uid).first()
    if not u:
        raise HTTPException(404, "Atril no encontrado")
    if body.codigo:
        nc = body.codigo.strip().upper()
        if nc != u.codigo and db.query(AtrilUnidad).filter(AtrilUnidad.codigo == nc).first():
            raise HTTPException(409, "Ya existe un atril con ese código.")
        u.codigo = nc
    if body.estado is not None:
        u.estado = body.estado
    if body.observaciones is not None:
        u.observaciones = body.observaciones.strip()
    if body.activo is not None:
        u.activo = bool(body.activo)
    _audit(db, "unidad_edit", f"Editado {u.codigo}", usuario=user.username, unidad_id=u.id)
    db.commit(); db.refresh(u)
    return _unidad_dict(u)


@router.delete("/inventario/{uid}", status_code=204)
def borrar_unidad(uid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    u = db.query(AtrilUnidad).filter(AtrilUnidad.id == uid).first()
    if not u:
        return
    if db.query(AtrilAsignacion).filter(AtrilAsignacion.unidad_id == uid, AtrilAsignacion.devuelto == False).first():
        raise HTTPException(409, "No se puede borrar: el atril está asignado a un préstamo activo.")
    db.delete(u); db.commit()


# ═══════════════════════════════════════════════════════════════════
#  BLOQUEOS
# ═══════════════════════════════════════════════════════════════════
@router.get("/bloqueos")
def listar_bloqueos(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    rows = db.query(AtrilBloqueo).order_by(AtrilBloqueo.desde.desc()).all()
    return [{"id": b.id, "unidad_id": b.unidad_id,
             "codigo": b.unidad.codigo if b.unidad else "", "motivo": b.motivo,
             "desde": _iso(b.desde), "hasta": _iso(b.hasta), "nota": b.nota or ""} for b in rows]


class BloqueoIn(BaseModel):
    unidad_id: int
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
    u = db.query(AtrilUnidad).filter(AtrilUnidad.id == body.unidad_id).first()
    if not u:
        raise HTTPException(404, "Atril no encontrado")
    b = AtrilBloqueo(unidad_id=u.id, motivo=body.motivo or "mantenimiento",
                     desde=desde, hasta=hasta, nota=(body.nota or "").strip(), created_by=user.username)
    db.add(b)
    if body.motivo in ("mantenimiento", "reparacion", "fuera_servicio"):
        u.estado = "fuera_servicio" if body.motivo == "fuera_servicio" else "mantenimiento"
    _audit(db, "bloqueo", f"{u.codigo}: {body.motivo} {body.desde}→{body.hasta}", usuario=user.username, unidad_id=u.id)
    db.commit(); db.refresh(b)
    return {"id": b.id}


@router.delete("/bloqueos/{bid}", status_code=204)
def borrar_bloqueo(bid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    b = db.query(AtrilBloqueo).filter(AtrilBloqueo.id == bid).first()
    if b:
        u = b.unidad
        db.delete(b)
        # Si no quedan bloqueos activos y la unidad estaba fuera de servicio por mantenimiento, liberar
        if u and u.estado in ("mantenimiento",):
            otros = db.query(AtrilBloqueo).filter(AtrilBloqueo.unidad_id == u.id, AtrilBloqueo.id != bid).count()
            if otros == 0:
                u.estado = "disponible"
        db.commit()


# ═══════════════════════════════════════════════════════════════════
#  CALENDARIO
# ═══════════════════════════════════════════════════════════════════
@router.get("/calendario")
def calendario(desde: str = "", hasta: str = "", unidad_id: int = 0,
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    _refresh_vencidas(db)
    cfg = _get_config(db)
    dd = _d(desde) or _today_ar().replace(day=1)
    hh = _d(hasta) or (dd + timedelta(days=62))
    eventos = []
    rows = db.query(AtrilSolicitud).filter(
        AtrilSolicitud.estado.in_(OCCUPYING + ("devuelta",)),
        AtrilSolicitud.pickup_date != None, AtrilSolicitud.return_date != None,
    ).all()
    for s in rows:
        codes = [a.unidad.codigo for a in s.asignaciones if a.unidad]
        if unidad_id and not any(a.unidad_id == unidad_id for a in s.asignaciones):
            continue
        if s.return_date < dd or s.pickup_date > hh:
            continue
        buffer_end = _occupied_until(s.return_date, cfg)
        eventos.append({
            "id": s.id, "numero": s.numero, "estado": s.estado,
            "institution_name": s.institution_name, "nombre": f"{s.first_name} {s.last_name}".strip(),
            "quantity": s.quantity, "atriles": codes,
            "pickup_date": _iso(s.pickup_date), "return_date": _iso(s.return_date),
            "buffer_hasta": _iso(buffer_end),
        })
    # Bloqueos manuales como eventos
    bloqs = db.query(AtrilBloqueo).all()
    for b in bloqs:
        if unidad_id and b.unidad_id != unidad_id:
            continue
        if b.hasta < dd or b.desde > hh:
            continue
        eventos.append({
            "id": f"b{b.id}", "numero": "Bloqueo", "estado": "bloqueo",
            "institution_name": b.motivo, "nombre": (b.unidad.codigo if b.unidad else ""),
            "quantity": 1, "atriles": [b.unidad.codigo] if b.unidad else [],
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
    pendientes = db.query(AtrilSolicitud).filter(AtrilSolicitud.estado.in_(["pendiente", "en_revision"])).count()
    activos = db.query(AtrilSolicitud).filter(AtrilSolicitud.estado.in_(["reservada", "entregada"])).count()
    total_unidades = db.query(AtrilUnidad).filter(AtrilUnidad.activo == True).count()
    prestados = db.query(AtrilUnidad).filter(AtrilUnidad.estado == "prestado").count()
    # disponibles hoy = activos - prestado/reservado/mantenimiento/fuera_servicio - bloqueados hoy
    no_disp = db.query(AtrilUnidad).filter(
        AtrilUnidad.activo == True,
        AtrilUnidad.estado.in_(["prestado", "reservado", "mantenimiento", "fuera_servicio"]),
    ).count()
    bloq_hoy = db.query(AtrilBloqueo).filter(AtrilBloqueo.desde <= hoy, AtrilBloqueo.hasta >= hoy).count()
    disponibles_hoy = max(0, total_unidades - no_disp)
    prox7 = db.query(AtrilSolicitud).filter(
        AtrilSolicitud.estado == "reservada",
        AtrilSolicitud.pickup_date >= hoy, AtrilSolicitud.pickup_date <= hoy + timedelta(days=7)).count()
    dev_hoy = db.query(AtrilSolicitud).filter(
        AtrilSolicitud.estado == "entregada", AtrilSolicitud.return_date == hoy).count()
    dev_venc = db.query(AtrilSolicitud).filter(AtrilSolicitud.estado == "vencida").count()
    # alertas / notificaciones internas
    alertas = []
    if pendientes:
        alertas.append(f"Hay {pendientes} solicitud(es) pendiente(s) de revisión.")
    manana = hoy + timedelta(days=1)
    dev_manana = db.query(AtrilSolicitud).filter(
        AtrilSolicitud.estado == "entregada", AtrilSolicitud.return_date == manana).count()
    if dev_manana:
        alertas.append(f"Mañana deben devolverse {dev_manana} préstamo(s).")
    if dev_venc:
        alertas.append(f"Hay {dev_venc} préstamo(s) con devolución VENCIDA.")
    # lista de espera con disponibilidad
    for e in db.query(AtrilSolicitud).filter(AtrilSolicitud.estado == "lista_espera").all():
        if _disponibilidad_info(db, e, cfg)["estado"] in ("ok", "parcial"):
            alertas.append(f"La solicitud {e.numero} (lista de espera) ahora tiene disponibilidad.")
    return {
        "pendientes": pendientes, "activos": activos,
        "disponibles_hoy": disponibles_hoy, "prestados": prestados,
        "total_unidades": total_unidades, "bloqueados_hoy": bloq_hoy,
        "reservas_prox7": prox7, "devoluciones_hoy": dev_hoy, "devoluciones_vencidas": dev_venc,
        "alertas": alertas,
    }


@router.get("/estadisticas")
def estadisticas(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    rows = db.query(AtrilSolicitud).all()
    por_mes: dict = {}
    por_tipo: dict = {}
    instituciones = set()
    atriles_prestados = 0
    aprob = recha = 0
    interes: dict = {}
    for s in rows:
        if s.event_date:
            k = s.event_date.strftime("%Y-%m")
            por_mes[k] = por_mes.get(k, 0) + 1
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
    # solicitantes recurrentes (por teléfono/email con >1 solicitud)
    recur: dict = {}
    for s in rows:
        key = (s.phone or s.email or "").strip().lower()
        if key:
            recur[key] = recur.get(key, 0) + 1
    recurrentes = sum(1 for v in recur.values() if v > 1)
    total = len(rows)
    return {
        "total": total, "por_mes": por_mes, "por_tipo": por_tipo,
        "instituciones": len(instituciones), "atriles_prestados": atriles_prestados,
        "aprobadas": aprob, "rechazadas": recha,
        "pct_aprobadas": round(100 * aprob / total, 1) if total else 0,
        "recurrentes": recurrentes, "intereses": interes,
    }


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
    cur = _get_config(db)
    cur.update(body.data or {})
    if not row:
        row = AtrilConfig(id=1, data=json.dumps(cur)); db.add(row)
    else:
        row.data = json.dumps(cur)
    _audit(db, "config", "Configuración actualizada", usuario=user.username)
    db.commit()
    return {"data": cur}


# ── Plantilla de comunicación (texto, sin envío) ──────────────────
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
        f"Retiro: {_iso(s.pickup_date)} — {cfg.get('sucursal_retiro','')} ({cfg.get('horario_retiro','')}).\n"
        f"Devolución: {_iso(s.return_date)} ({cfg.get('horario_devolucion','')}).\n"
        f"{cfg.get('texto_condiciones','')}"
    )
    wa = "".join(ch for ch in (s.phone or "") if ch.isdigit())
    return {"texto": texto, "whatsapp": wa}

"""Módulo Taller — Fase 1.

Pedidos con fotos de referencia + calendario de entregas con alerta ROJA
automática a 3 días hábiles o menos (excluye sábados, domingos y feriados AR).
"""
import base64
import json
from datetime import datetime, timezone, timedelta, date
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models.users import User
from app.models.taller import TallerPedido, TallerImagen, TallerConfig
from app.permissions import effective_permissions, LEVEL_RANK

router = APIRouter(prefix="/taller", tags=["taller"])

AR = timezone(timedelta(hours=-3))
ESTADOS = ["pendiente", "en_produccion", "entregado", "entregado_parcial", "cancelado"]
ACTIVOS = ("pendiente", "en_produccion", "entregado_parcial")   # siguen pendientes de entrega

DEFAULT_CONFIG = {
    "dias_alerta":    3,                    # días hábiles para la alerta roja
    "dias_laborales": [0, 1, 2, 3, 4],      # 0=Lun ... 6=Dom
    "feriados":       [],                   # ["YYYY-MM-DD", ...]
    # Parámetros de costos (hoja Parámetros del Excel)
    "margen_default": 2.0,                  # precio = costo × (1 + margen)
    "desperdicio":    0.0,                  # merma de corte (fracción, 0.05 = 5%)
    "valor_hora":     10000.0,              # $/h de mano de obra
    "dias_produccion": 15,                  # plazo estándar (días hábiles)
}


# ── Auth ──────────────────────────────────────────────────────────
def _can(user: User, db: Session, level: str = "view") -> bool:
    if user.is_primary_admin:
        return True
    perms = effective_permissions(user, db)
    return LEVEL_RANK.get(perms.get("taller", "none"), 0) >= LEVEL_RANK[level]


def _admin(user: User, db: Session, level: str = "edit") -> User:
    if _can(user, db, level):
        return user
    raise HTTPException(403, "Necesitás permiso del módulo Taller.")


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
    row = db.query(TallerConfig).filter(TallerConfig.id == 1).first()
    cfg = dict(DEFAULT_CONFIG)
    if row:
        try:
            cfg.update(json.loads(row.data or "{}") or {})
        except Exception:
            pass
    if not cfg.get("dias_laborales"):
        cfg["dias_laborales"] = [0, 1, 2, 3, 4]
    return cfg


def _set_config_dict(db: Session, patch: dict) -> dict:
    """Mezcla `patch` en la config del taller y la guarda. Devuelve la config final."""
    row = db.query(TallerConfig).filter(TallerConfig.id == 1).first()
    cur = _get_config(db)
    cur.update(patch or {})
    if not row:
        row = TallerConfig(id=1, data=json.dumps(cur)); db.add(row)
    else:
        row.data = json.dumps(cur)
    db.commit()
    return cur


def _add_bd(start: date, n: int, laborales: set, feriados: set) -> date:
    """Suma n días hábiles a `start` (para la fecha estimada de entrega)."""
    if n <= 0:
        return start
    cur, added, guard = start, 0, 0
    while added < n and guard < 400:
        cur += timedelta(days=1); guard += 1
        if cur.weekday() in laborales and cur.isoformat() not in feriados:
            added += 1
    return cur


def _bd_until(hoy: date, entrega: date, laborales: set, feriados: set) -> int:
    """Días hábiles en (hoy, entrega] — cuenta la fecha de entrega, no el día de hoy."""
    if not entrega or entrega <= hoy:
        return 0
    cur, n, guard = hoy, 0, 0
    while cur < entrega and guard < 400:
        cur += timedelta(days=1); guard += 1
        if cur.weekday() in laborales and cur.isoformat() not in feriados:
            n += 1
    return n


def _alerta(p: TallerPedido, cfg: dict, hoy: Optional[date] = None) -> dict:
    """Devuelve {alerta, dias_habiles} según el estado y la fecha de entrega."""
    hoy = hoy or _today_ar()
    if p.estado == "cancelado":
        return {"alerta": "cancelado", "dias_habiles": None}
    if p.estado == "entregado":
        return {"alerta": "entregado", "dias_habiles": None}
    # pendiente / en_produccion / entregado_parcial → siguen activos
    if not p.fecha_entrega:
        return {"alerta": "normal", "dias_habiles": None}
    if p.fecha_entrega < hoy:
        return {"alerta": "vencido", "dias_habiles": -1}
    laborales = set(cfg.get("dias_laborales", [0, 1, 2, 3, 4]))
    feriados = set(cfg.get("feriados", []))
    bd = _bd_until(hoy, p.fecha_entrega, laborales, feriados)
    umbral = int(cfg.get("dias_alerta", 3) or 3)
    return {"alerta": "rojo" if bd <= umbral else "normal", "dias_habiles": bd}


def _next_numero(db: Session) -> str:
    last = db.query(TallerPedido).order_by(TallerPedido.id.desc()).first()
    n = 1
    if last and last.numero:
        try:
            n = int(last.numero.split("-")[-1]) + 1
        except Exception:
            n = db.query(TallerPedido).count() + 1
    numero = f"PED-{n:06d}"
    while db.query(TallerPedido).filter(TallerPedido.numero == numero).first():
        n += 1; numero = f"PED-{n:06d}"
    return numero


def _iso(dt) -> str:
    if not dt:
        return ""
    if isinstance(dt, date) and not isinstance(dt, datetime):
        return dt.isoformat()
    try:
        return dt.astimezone(AR).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(dt)


def _ped_dict(p: TallerPedido, cfg: dict, hoy: date, full: bool = False) -> dict:
    al = _alerta(p, cfg, hoy)
    d = {
        "id": p.id, "numero": p.numero, "branch": p.branch or "luro",
        "producto_id": getattr(p, "producto_id", None),
        "producto": p.producto or "", "es_personalizado": bool(p.es_personalizado),
        "cantidad": p.cantidad or 0, "cantidad_entregada": p.cantidad_entregada or 0,
        "cantidad_pendiente": max(0, (p.cantidad or 0) - (p.cantidad_entregada or 0)),
        "descripcion": p.descripcion or "", "aclaraciones": p.aclaraciones or "",
        "fecha_entrega": _iso(p.fecha_entrega), "estado": p.estado,
        "created_at": _iso(p.created_at),
        "alerta": al["alerta"], "dias_habiles": al["dias_habiles"],
        "imagenes_count": len(p.imagenes),
    }
    if full:
        d["imagenes"] = [{"id": im.id, "filename": im.filename, "content_type": im.content_type} for im in p.imagenes]
    return d


# ═══════════════════════════════════════════════════════════════════
#  PEDIDOS
# ═══════════════════════════════════════════════════════════════════
class PedidoIn(BaseModel):
    branch: str = "luro"
    producto_id: Optional[int] = None
    producto: str = ""
    es_personalizado: bool = True
    cantidad: int = 1
    descripcion: str = ""
    aclaraciones: str = ""
    fecha_entrega: Optional[str] = ""
    estado: Optional[str] = "pendiente"


@router.get("/pedidos")
def listar_pedidos(estado: str = "", branch: str = "", q: str = "",
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    cfg = _get_config(db); hoy = _today_ar()
    query = db.query(TallerPedido)
    if estado and estado != "todos":
        if estado == "activos":
            query = query.filter(TallerPedido.estado.in_(ACTIVOS))
        else:
            query = query.filter(TallerPedido.estado == estado)
    if branch:
        query = query.filter(TallerPedido.branch == branch)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter((TallerPedido.numero.ilike(like)) | (TallerPedido.producto.ilike(like)) |
                             (TallerPedido.descripcion.ilike(like)))
    rows = query.order_by(TallerPedido.fecha_entrega.is_(None), TallerPedido.fecha_entrega, TallerPedido.id.desc()).all()
    return [_ped_dict(p, cfg, hoy) for p in rows]


@router.get("/pedidos/{pid}")
def detalle_pedido(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    p = db.query(TallerPedido).filter(TallerPedido.id == pid).first()
    if not p:
        raise HTTPException(404, "Pedido no encontrado")
    cfg = _get_config(db)
    d = _ped_dict(p, cfg, _today_ar(), full=True)
    d["costos"] = _costos_pedido(p, cfg, db)
    return d


def _ped_pdf_dict(p: TallerPedido) -> dict:
    return {
        "numero": p.numero, "branch": p.branch or "luro",
        "producto": p.producto or "", "cantidad": p.cantidad or 0,
        "cantidad_entregada": p.cantidad_entregada or 0,
        "descripcion": p.descripcion or "", "aclaraciones": p.aclaraciones or "",
        "fecha_entrega": _iso(p.fecha_entrega), "estado": p.estado or "",
    }


@router.get("/pedidos/{pid}/remito.pdf")
def remito_pedido(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    p = db.query(TallerPedido).filter(TallerPedido.id == pid).first()
    if not p:
        raise HTTPException(404, "Pedido no encontrado")
    from app.services.taller_pdf import remito_pdf
    pdf = remito_pdf(_ped_pdf_dict(p))
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f"inline; filename=remito-{p.numero}.pdf"})


@router.get("/pedidos/{pid}/orden.pdf")
def orden_pedido(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    p = db.query(TallerPedido).filter(TallerPedido.id == pid).first()
    if not p:
        raise HTTPException(404, "Pedido no encontrado")
    # Receta del producto del catálogo (si está ligado), con cantidades y unidades
    receta = []
    horas_mo = None
    pidc = getattr(p, "producto_id", None)
    if pidc:
        from app.models.taller_costos import TallerProducto, TallerMaterial, TallerHerraje
        prod = db.query(TallerProducto).filter(TallerProducto.id == pidc).first()
        if prod:
            horas_mo = prod.horas_mo
            mats = {m.id: m for m in db.query(TallerMaterial).all()}
            herr = {h.id: h for h in db.query(TallerHerraje).all()}
            for it in sorted(prod.receta or [], key=lambda x: x.orden or 0):
                if it.tipo == "material" and it.material_id in mats:
                    receta.append({"tipo": "material", "nombre": mats[it.material_id].nombre,
                                   "cantidad": it.cantidad, "unidad": "m²"})
                elif it.tipo == "herraje" and it.herraje_id in herr:
                    receta.append({"tipo": "herraje", "nombre": herr[it.herraje_id].nombre,
                                   "cantidad": it.cantidad, "unidad": (herr[it.herraje_id].unidad or "Unidad").strip()})
    fotos = [{"content_type": im.content_type, "file_data": im.file_data} for im in p.imagenes]
    d = _ped_pdf_dict(p); d["horas_mo"] = horas_mo
    from app.services.taller_pdf import orden_pdf
    pdf = orden_pdf(d, receta, fotos)
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f"inline; filename=orden-{p.numero}.pdf"})


def _costos_pedido(p: TallerPedido, cfg: dict, db: Session) -> Optional[dict]:
    """Costo/precio/ganancia/m²/horas del pedido, si está ligado a un producto del catálogo."""
    pid = getattr(p, "producto_id", None)
    if not pid:
        return None
    from app.models.taller_costos import TallerMaterial, TallerHerraje, TallerProducto
    from app.services.taller_calc import calc_producto
    prod = db.query(TallerProducto).filter(TallerProducto.id == pid).first()
    if not prod:
        return None
    mats = {m.id: m for m in db.query(TallerMaterial).all()}
    herr = {h.id: h for h in db.query(TallerHerraje).all()}
    c = calc_producto(prod, mats, herr, cfg)
    cant = p.cantidad or 0
    # fecha estimada = creación + plazo estándar (días hábiles)
    laborales = set(cfg.get("dias_laborales", [0, 1, 2, 3, 4]))
    feriados = set(cfg.get("feriados", []))
    base = (p.created_at.astimezone(AR).date() if p.created_at else _today_ar())
    fest = _add_bd(base, int(cfg.get("dias_produccion", 15) or 15), laborales, feriados)
    return {
        "producto": prod.nombre, "codigo": prod.codigo or "",
        "costo_unitario": c["costo_total"], "precio_unitario": c["precio_sugerido"],
        "costo_total": round(c["costo_total"] * cant, 2),
        "venta_total": round(c["precio_sugerido"] * cant, 2),
        "ganancia": round((c["precio_sugerido"] - c["costo_total"]) * cant, 2),
        "m2_total": round(c["m2_total"] * cant, 3), "horas_total": round(c["horas"] * cant, 2),
        "fecha_estimada": fest.isoformat(),
    }


@router.post("/pedidos", status_code=201)
def crear_pedido(body: PedidoIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    p = TallerPedido(
        numero=_next_numero(db), branch=(body.branch or "luro"),
        producto_id=body.producto_id,
        producto=body.producto.strip(), es_personalizado=bool(body.es_personalizado),
        cantidad=max(1, int(body.cantidad or 1)),
        descripcion=(body.descripcion or "").strip(), aclaraciones=(body.aclaraciones or "").strip(),
        fecha_entrega=_d(body.fecha_entrega),
        estado=(body.estado if body.estado in ESTADOS else "pendiente"),
    )
    db.add(p); db.commit(); db.refresh(p)
    return _ped_dict(p, _get_config(db), _today_ar(), full=True)


@router.put("/pedidos/{pid}")
def editar_pedido(pid: int, body: PedidoIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    p = db.query(TallerPedido).filter(TallerPedido.id == pid).first()
    if not p:
        raise HTTPException(404, "Pedido no encontrado")
    p.branch = body.branch or p.branch
    p.producto_id = body.producto_id
    p.producto = body.producto.strip()
    p.es_personalizado = bool(body.es_personalizado)
    p.cantidad = max(1, int(body.cantidad or 1))
    p.descripcion = (body.descripcion or "").strip()
    p.aclaraciones = (body.aclaraciones or "").strip()
    p.fecha_entrega = _d(body.fecha_entrega)
    if body.estado in ESTADOS:
        p.estado = body.estado
    db.commit(); db.refresh(p)
    return _ped_dict(p, _get_config(db), _today_ar(), full=True)


class EntregaIn(BaseModel):
    cantidad_entregada: Optional[int] = None   # total entregado acumulado
    estado: Optional[str] = None               # fuerza un estado (cancelado, etc.)


@router.post("/pedidos/{pid}/entrega")
def registrar_entrega(pid: int, body: EntregaIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    p = db.query(TallerPedido).filter(TallerPedido.id == pid).first()
    if not p:
        raise HTTPException(404, "Pedido no encontrado")
    if body.estado in ESTADOS:
        p.estado = body.estado
        if body.estado == "entregado":
            p.cantidad_entregada = p.cantidad
    if body.cantidad_entregada is not None:
        ce = max(0, min(int(body.cantidad_entregada), p.cantidad or 0))
        p.cantidad_entregada = ce
        if ce <= 0:
            p.estado = "pendiente"
        elif ce >= (p.cantidad or 0):
            p.estado = "entregado"
        else:
            p.estado = "entregado_parcial"
    db.commit(); db.refresh(p)
    return _ped_dict(p, _get_config(db), _today_ar(), full=True)


@router.delete("/pedidos/{pid}", status_code=204)
def borrar_pedido(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    p = db.query(TallerPedido).filter(TallerPedido.id == pid).first()
    if p:
        db.delete(p); db.commit()


# ═══════════════════════════════════════════════════════════════════
#  IMÁGENES (base64 en la base)
# ═══════════════════════════════════════════════════════════════════
@router.post("/pedidos/{pid}/imagenes", status_code=201)
async def subir_imagen(pid: int, file: UploadFile = File(...),
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    p = db.query(TallerPedido).filter(TallerPedido.id == pid).first()
    if not p:
        raise HTTPException(404, "Pedido no encontrado")
    content = await file.read()
    if not content:
        raise HTTPException(400, "El archivo está vacío.")
    if len(content) > 12 * 1024 * 1024:
        raise HTTPException(400, "La imagen supera los 12 MB.")
    ct = (file.content_type or "").lower()
    name = (file.filename or "").lower()
    ok = ct.startswith("image/") or ct == "application/pdf" or name.endswith((".jpg", ".jpeg", ".png", ".webp", ".pdf"))
    if not ok:
        raise HTTPException(400, "Formato no permitido (JPG, PNG, WEBP o PDF).")
    im = TallerImagen(
        pedido_id=p.id, filename=(file.filename or "imagen"),
        content_type=(file.content_type or "image/jpeg"),
        file_data=base64.b64encode(content).decode("utf-8"),
    )
    db.add(im); db.commit(); db.refresh(im)
    return {"id": im.id, "filename": im.filename, "content_type": im.content_type}


@router.get("/imagenes/{iid}")
def ver_imagen(iid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    im = db.query(TallerImagen).filter(TallerImagen.id == iid).first()
    if not im:
        raise HTTPException(404, "Imagen no encontrada")
    return Response(content=base64.b64decode(im.file_data), media_type=(im.content_type or "image/jpeg"))


@router.delete("/imagenes/{iid}", status_code=204)
def borrar_imagen(iid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    im = db.query(TallerImagen).filter(TallerImagen.id == iid).first()
    if im:
        db.delete(im); db.commit()


# ═══════════════════════════════════════════════════════════════════
#  CALENDARIO / PRÓXIMAS ENTREGAS / DASHBOARD
# ═══════════════════════════════════════════════════════════════════
@router.get("/calendario")
def calendario(month: str = "", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    cfg = _get_config(db); hoy = _today_ar()
    if month:
        try:
            y, m = int(month[:4]), int(month[5:7])
        except Exception:
            y, m = hoy.year, hoy.month
    else:
        y, m = hoy.year, hoy.month
    ini = date(y, m, 1)
    fin = date(y + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1)
    rows = db.query(TallerPedido).filter(
        TallerPedido.fecha_entrega != None,
        TallerPedido.fecha_entrega >= ini, TallerPedido.fecha_entrega < fin).all()
    return {"month": f"{y:04d}-{m:02d}", "pedidos": [_ped_dict(p, cfg, hoy) for p in rows]}


@router.get("/proximas-entregas")
def proximas_entregas(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    cfg = _get_config(db); hoy = _today_ar()
    rows = db.query(TallerPedido).filter(TallerPedido.estado.in_(ACTIVOS)).all()
    out = []
    for p in rows:
        d = _ped_dict(p, cfg, hoy)
        if d["alerta"] in ("rojo", "vencido"):
            out.append(d)
    # vencidos primero, luego por fecha de entrega
    out.sort(key=lambda d: (0 if d["alerta"] == "vencido" else 1, d["fecha_entrega"] or "9999"))
    return out


@router.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    cfg = _get_config(db); hoy = _today_ar()
    rows = db.query(TallerPedido).all()
    pendientes = rojos = vencidos = entregados = 0
    for p in rows:
        al = _alerta(p, cfg, hoy)["alerta"]
        if p.estado in ACTIVOS:
            pendientes += 1
        if al == "rojo":
            rojos += 1
        if al == "vencido":
            vencidos += 1
        if p.estado == "entregado":
            entregados += 1
    return {"total": len(rows), "pendientes": pendientes, "en_rojo": rojos,
            "vencidos": vencidos, "entregados": entregados}


# ═══════════════════════════════════════════════════════════════════
#  CONFIGURACIÓN (feriados / días hábiles)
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
    row = db.query(TallerConfig).filter(TallerConfig.id == 1).first()
    cur = _get_config(db); cur.update(body.data or {})
    if not row:
        row = TallerConfig(id=1, data=json.dumps(cur)); db.add(row)
    else:
        row.data = json.dumps(cur)
    db.commit()
    return {"data": cur}

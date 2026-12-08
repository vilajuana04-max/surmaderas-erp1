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
from app.models.taller import TallerPedido, TallerPedidoItem, TallerImagen, TallerConfig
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


def _item_dict(it) -> dict:
    cant = it.cantidad or 0
    ent = min(it.cantidad_entregada or 0, cant)
    return {
        "id": it.id, "producto_id": it.producto_id, "producto": it.producto or "",
        "es_personalizado": bool(it.es_personalizado), "descripcion": it.descripcion or "",
        "cantidad": cant, "cantidad_entregada": ent, "cantidad_pendiente": max(0, cant - ent),
    }


def _ped_summary(items) -> str:
    """Texto resumen de los productos del pedido (para listado/búsqueda)."""
    nombres = [it.producto for it in items if it.producto]
    if not nombres:
        return ""
    if len(nombres) == 1:
        return nombres[0][:200]
    return (f"{nombres[0]} +{len(nombres) - 1} más")[:200]


def _ped_dict(p: TallerPedido, cfg: dict, hoy: date, full: bool = False) -> dict:
    al = _alerta(p, cfg, hoy)
    items = list(p.items or [])
    cant_tot = sum(it.cantidad or 0 for it in items)
    ent_tot = sum(min(it.cantidad_entregada or 0, it.cantidad or 0) for it in items)
    d = {
        "id": p.id, "numero": p.numero, "branch": p.branch or "luro",
        "producto": p.producto or _ped_summary(items),
        "es_personalizado": any(it.es_personalizado for it in items) if items else bool(p.es_personalizado),
        "cantidad": cant_tot or (p.cantidad or 0),
        "cantidad_entregada": ent_tot,
        "cantidad_pendiente": max(0, (cant_tot or (p.cantidad or 0)) - ent_tot),
        "items_count": len(items),
        "items": [_item_dict(it) for it in items],
        "aclaraciones": p.aclaraciones or "",
        "fecha_entrega": _iso(p.fecha_entrega), "estado": p.estado,
        "created_at": _iso(p.created_at),
        "alerta": al["alerta"], "dias_habiles": al["dias_habiles"],
        "imagenes_count": len(p.imagenes),
    }
    if full:
        d["imagenes"] = [{"id": im.id, "filename": im.filename, "content_type": im.content_type} for im in p.imagenes]
    return d


def _recompute_pedido(p: TallerPedido):
    """Recalcula agregados (producto/cantidad/entregada) y estado desde las líneas."""
    items = list(p.items or [])
    tot = sum(it.cantidad or 0 for it in items)
    ent = sum(min(it.cantidad_entregada or 0, it.cantidad or 0) for it in items)
    p.producto = _ped_summary(items)
    p.cantidad = tot or (p.cantidad or 0)
    p.cantidad_entregada = ent
    p.es_personalizado = any(it.es_personalizado for it in items) if items else bool(p.es_personalizado)
    if p.estado == "cancelado":
        return
    if tot > 0 and ent >= tot:
        p.estado = "entregado"
    elif ent > 0:
        p.estado = "entregado_parcial"
    elif p.estado not in ("pendiente", "en_produccion"):
        p.estado = "pendiente"


# ═══════════════════════════════════════════════════════════════════
#  PEDIDOS
# ═══════════════════════════════════════════════════════════════════
class PedidoItemIn(BaseModel):
    id: Optional[int] = None
    producto_id: Optional[int] = None
    producto: str = ""
    es_personalizado: bool = False
    descripcion: str = ""
    cantidad: int = 1
    cantidad_entregada: Optional[int] = None


class PedidoIn(BaseModel):
    branch: str = "luro"
    aclaraciones: str = ""
    fecha_entrega: Optional[str] = ""
    estado: Optional[str] = "pendiente"
    items: Optional[List[PedidoItemIn]] = None
    # Compatibilidad con la versión de un solo producto:
    producto_id: Optional[int] = None
    producto: str = ""
    es_personalizado: bool = True
    cantidad: int = 1
    descripcion: str = ""


def _items_from_body(body: PedidoIn) -> List[PedidoItemIn]:
    if body.items is not None:
        return [it for it in body.items if (it.producto or "").strip() or it.producto_id]
    # fallback: un solo producto (payload viejo)
    if (body.producto or "").strip() or body.producto_id:
        return [PedidoItemIn(producto_id=body.producto_id, producto=body.producto,
                             es_personalizado=body.es_personalizado, descripcion=body.descripcion,
                             cantidad=body.cantidad)]
    return []


def _apply_items(p: TallerPedido, items_in: List[PedidoItemIn], db: Session):
    """Reemplaza las líneas del pedido, preservando lo ya entregado por id de línea."""
    prev = {it.id: it for it in (p.items or [])}
    p.items.clear()
    db.flush()
    for i, itin in enumerate(items_in):
        cant = max(1, int(itin.cantidad or 1))
        ce = 0
        if itin.id and itin.id in prev:
            ce = prev[itin.id].cantidad_entregada or 0
        if itin.cantidad_entregada is not None:
            ce = int(itin.cantidad_entregada)
        p.items.append(TallerPedidoItem(
            producto_id=itin.producto_id, producto=(itin.producto or "").strip(),
            es_personalizado=bool(itin.es_personalizado), descripcion=(itin.descripcion or "").strip(),
            cantidad=cant, cantidad_entregada=max(0, min(ce, cant)), orden=i))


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
    items = [{
        "producto": it.producto or "", "cantidad": it.cantidad or 0,
        "cantidad_entregada": min(it.cantidad_entregada or 0, it.cantidad or 0),
        "descripcion": it.descripcion or "",
    } for it in (p.items or [])]
    return {
        "numero": p.numero, "branch": p.branch or "luro",
        "producto": p.producto or "",
        "cantidad": sum(i["cantidad"] for i in items),
        "cantidad_entregada": sum(i["cantidad_entregada"] for i in items),
        "aclaraciones": p.aclaraciones or "",
        "fecha_entrega": _iso(p.fecha_entrega), "estado": p.estado or "",
        "items": items,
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
    # Receta de cada producto del catálogo dentro del pedido
    from app.models.taller_costos import TallerProducto, TallerMaterial, TallerHerraje
    mats = {m.id: m for m in db.query(TallerMaterial).all()}
    herr = {h.id: h for h in db.query(TallerHerraje).all()}
    prod_by_id = {pr.id: pr for pr in db.query(TallerProducto).all()}
    bloques = []
    for it in (p.items or []):
        receta = []
        horas_mo = None
        prod = prod_by_id.get(it.producto_id) if it.producto_id else None
        if prod:
            horas_mo = prod.horas_mo
            for r in sorted(prod.receta or [], key=lambda x: x.orden or 0):
                if r.tipo == "material" and r.material_id in mats:
                    receta.append({"tipo": "material", "nombre": mats[r.material_id].nombre,
                                   "cantidad": r.cantidad, "unidad": "m²"})
                elif r.tipo == "herraje" and r.herraje_id in herr:
                    receta.append({"tipo": "herraje", "nombre": herr[r.herraje_id].nombre,
                                   "cantidad": r.cantidad, "unidad": (herr[r.herraje_id].unidad or "Unidad").strip()})
        bloques.append({"producto": it.producto or "", "cantidad": it.cantidad or 0,
                        "descripcion": it.descripcion or "", "horas_mo": horas_mo, "receta": receta})
    fotos = [{"content_type": im.content_type, "file_data": im.file_data} for im in p.imagenes]
    from app.services.taller_pdf import orden_pdf
    pdf = orden_pdf(_ped_pdf_dict(p), bloques, fotos)
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f"inline; filename=orden-{p.numero}.pdf"})


def _costos_pedido(p: TallerPedido, cfg: dict, db: Session) -> Optional[dict]:
    """Costo/precio/ganancia/m²/horas del pedido, sumando las líneas ligadas al catálogo."""
    from app.models.taller_costos import TallerMaterial, TallerHerraje, TallerProducto
    from app.services.taller_calc import calc_producto
    mats = {m.id: m for m in db.query(TallerMaterial).all()}
    herr = {h.id: h for h in db.query(TallerHerraje).all()}
    prod_by_id = {pr.id: pr for pr in db.query(TallerProducto).all()}

    # sumar costo/precio/ganancia/m²/horas de todas las líneas ligadas al catálogo
    costo_total = venta_total = m2_total = horas_total = 0.0
    costo_unit = precio_unit = None
    nombres = []
    n_costeadas = 0
    for it in (p.items or []):
        if not it.producto_id or it.producto_id not in prod_by_id:
            continue
        c = calc_producto(prod_by_id[it.producto_id], mats, herr, cfg)
        cant = it.cantidad or 0
        costo_total += c["costo_total"] * cant
        venta_total += c["precio_sugerido"] * cant
        m2_total += c["m2_total"] * cant
        horas_total += c["horas"] * cant
        nombres.append(prod_by_id[it.producto_id].nombre)
        n_costeadas += 1
        costo_unit = c["costo_total"]; precio_unit = c["precio_sugerido"]
    if n_costeadas == 0:
        return None
    if n_costeadas > 1:
        costo_unit = precio_unit = None   # no hay "unitario" único con varios productos

    laborales = set(cfg.get("dias_laborales", [0, 1, 2, 3, 4]))
    feriados = set(cfg.get("feriados", []))
    base = (p.created_at.astimezone(AR).date() if p.created_at else _today_ar())
    fest = _add_bd(base, int(cfg.get("dias_produccion", 15) or 15), laborales, feriados)
    return {
        "producto": nombres[0] if n_costeadas == 1 else f"{n_costeadas} productos del catálogo",
        "costo_unitario": costo_unit, "precio_unitario": precio_unit,
        "costo_total": round(costo_total, 2),
        "venta_total": round(venta_total, 2),
        "ganancia": round(venta_total - costo_total, 2),
        "m2_total": round(m2_total, 3), "horas_total": round(horas_total, 2),
        "fecha_estimada": fest.isoformat(),
    }


@router.post("/pedidos", status_code=201)
def crear_pedido(body: PedidoIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    items_in = _items_from_body(body)
    if not items_in:
        raise HTTPException(400, "El pedido debe tener al menos un producto.")
    p = TallerPedido(
        numero=_next_numero(db), branch=(body.branch or "luro"),
        aclaraciones=(body.aclaraciones or "").strip(),
        fecha_entrega=_d(body.fecha_entrega),
        estado=(body.estado if body.estado in ESTADOS else "pendiente"),
    )
    db.add(p); db.flush()
    _apply_items(p, items_in, db)
    _recompute_pedido(p)
    db.commit(); db.refresh(p)
    return _ped_dict(p, _get_config(db), _today_ar(), full=True)


@router.put("/pedidos/{pid}")
def editar_pedido(pid: int, body: PedidoIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    p = db.query(TallerPedido).filter(TallerPedido.id == pid).first()
    if not p:
        raise HTTPException(404, "Pedido no encontrado")
    p.branch = body.branch or p.branch
    p.aclaraciones = (body.aclaraciones or "").strip()
    p.fecha_entrega = _d(body.fecha_entrega)
    if body.estado in ESTADOS:
        p.estado = body.estado
    items_in = _items_from_body(body)
    if items_in:
        _apply_items(p, items_in, db)
    _recompute_pedido(p)
    db.commit(); db.refresh(p)
    return _ped_dict(p, _get_config(db), _today_ar(), full=True)


class EntregaIn(BaseModel):
    item_id: Optional[int] = None              # línea a actualizar (entrega parcial por producto)
    cantidad_entregada: Optional[int] = None   # total entregado acumulado de esa línea
    estado: Optional[str] = None               # fuerza un estado (cancelado / entregado todo)


@router.post("/pedidos/{pid}/entrega")
def registrar_entrega(pid: int, body: EntregaIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    p = db.query(TallerPedido).filter(TallerPedido.id == pid).first()
    if not p:
        raise HTTPException(404, "Pedido no encontrado")
    items = list(p.items or [])

    if body.estado == "cancelado":
        p.estado = "cancelado"
        db.commit(); db.refresh(p)
        return _ped_dict(p, _get_config(db), _today_ar(), full=True)

    if body.estado == "entregado":
        # entregar todo: cada línea completa
        for it in items:
            it.cantidad_entregada = it.cantidad or 0

    if body.cantidad_entregada is not None:
        target = None
        if body.item_id is not None:
            target = next((it for it in items if it.id == body.item_id), None)
        elif len(items) == 1:
            target = items[0]
        if target is None:
            raise HTTPException(400, "Indicá la línea (item_id) a entregar.")
        target.cantidad_entregada = max(0, min(int(body.cantidad_entregada), target.cantidad or 0))

    # si estaba cancelado y se registra entrega, vuelve a activo
    if p.estado == "cancelado" and (body.cantidad_entregada is not None or body.estado == "entregado"):
        p.estado = "pendiente"
    _recompute_pedido(p)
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

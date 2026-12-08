"""Taller — Fase 2: costos y precios (materiales, herrajes, productos con receta relacional).

Comparte prefijo /taller y la config (TallerConfig) con el router de pedidos.
La receta de cada producto es relacional (TallerRecetaItem): componentes ilimitados.
"""
import io
import json
import os
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models.users import User
from app.models.taller_costos import TallerMaterial, TallerHerraje, TallerProducto, TallerRecetaItem
from app.routers.taller import _can, _admin, _get_config, _set_config_dict
from app.services.taller_calc import calc_producto, costo_m2 as _costo_m2_svc

router = APIRouter(prefix="/taller", tags=["taller-costos"])

_SEED_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "taller_seed.json")


# ── Mapas y receta ─────────────────────────────────────────────────
def _maps(db: Session):
    mats = {m.id: m for m in db.query(TallerMaterial).all()}
    herr = {h.id: h for h in db.query(TallerHerraje).all()}
    return mats, herr


def _receta_map(db: Session, prod_ids=None) -> dict:
    """{producto_id: [TallerRecetaItem...]} para evitar N+1 en listados."""
    q = db.query(TallerRecetaItem)
    if prod_ids is not None:
        if not prod_ids:
            return {}
        q = q.filter(TallerRecetaItem.producto_id.in_(list(prod_ids)))
    out: dict = {}
    for it in q.order_by(TallerRecetaItem.producto_id, TallerRecetaItem.orden).all():
        out.setdefault(it.producto_id, []).append(it)
    return out


def _calc(p, mats, herr, params, items=None):
    return calc_producto(p, mats, herr, params, items=items)


# ── Serializadores ────────────────────────────────────────────────
def _mat_dict(m: TallerMaterial) -> dict:
    return {"id": m.id, "nombre": m.nombre, "codigo_sistema": m.codigo_sistema or "",
            "ancho_cm": m.ancho_cm, "alto_cm": m.alto_cm, "costo_placa": m.costo_placa,
            "m2_placa": m.m2_placa, "costo_m2": m.costo_m2, "unidad": "m²",
            "actualizado": m.actualizado or "", "activo": bool(m.activo)}


def _herr_dict(h: TallerHerraje) -> dict:
    return {"id": h.id, "nombre": h.nombre, "unidad": (h.unidad or "Unidad").strip(),
            "costo_unitario": h.costo_unitario, "actualizado": h.actualizado or "", "activo": bool(h.activo)}


def _comp_dict(it: TallerRecetaItem, mats: dict, herr: dict, desp: float) -> dict:
    cant = float(it.cantidad or 0)
    if it.tipo == "material":
        m = mats.get(it.material_id)
        cu = (m.costo_m2 or 0) if m else 0
        return {"tipo": "material", "material_id": it.material_id, "herraje_id": None,
                "nombre": m.nombre if m else "(material eliminado)",
                "unidad": "m²", "cantidad": it.cantidad,
                "costo_unitario": cu,
                "costo_linea": round(cant * (1 + desp) * (cu or 0), 2)}
    h = herr.get(it.herraje_id)
    cu = (h.costo_unitario or 0) if h else 0
    return {"tipo": "herraje", "material_id": None, "herraje_id": it.herraje_id,
            "nombre": h.nombre if h else "(insumo eliminado)",
            "unidad": (h.unidad or "Unidad").strip() if h else "Unidad", "cantidad": it.cantidad,
            "costo_unitario": cu,
            "costo_linea": round(cant * (cu or 0), 2)}


def _prod_dict(p: TallerProducto, mats: dict, herr: dict, params: dict, items=None) -> dict:
    if items is None:
        items = list(p.receta or [])
    desp = float(params.get("desperdicio", 0) or 0)
    d = {
        "id": p.id, "codigo": p.codigo or "", "nombre": p.nombre,
        "rubro": p.rubro or "", "subrubro": p.subrubro or "", "medidas": p.medidas or "",
        "descripcion": getattr(p, "descripcion", "") or "",
        "horas_mo": p.horas_mo, "otros_costos": p.otros_costos,
        "margen_propio": p.margen_propio, "precio_lista1": p.precio_lista1,
        "costeo_aprobado": bool(getattr(p, "costeo_aprobado", False)),
        "es_personalizado": bool(getattr(p, "es_personalizado", False)),
        "origen_id": getattr(p, "origen_id", None),
        "activo": bool(p.activo),
        "componentes": [_comp_dict(it, mats, herr, desp) for it in items],
    }
    d.update(_calc(p, mats, herr, params, items=items))
    return d


# ═══════════════════════════════════════════════════════════════════
#  MATERIALES
# ═══════════════════════════════════════════════════════════════════
class MaterialIn(BaseModel):
    nombre: str
    codigo_sistema: Optional[str] = ""
    ancho_cm: Optional[float] = None
    alto_cm: Optional[float] = None
    costo_placa: Optional[float] = None
    m2_placa: Optional[float] = None
    actualizado: Optional[str] = ""
    activo: Optional[bool] = True


@router.get("/materiales")
def listar_materiales(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    return [_mat_dict(m) for m in db.query(TallerMaterial).order_by(TallerMaterial.nombre).all()]


@router.post("/materiales", status_code=201)
def crear_material(body: MaterialIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    if db.query(TallerMaterial).filter(TallerMaterial.nombre == body.nombre.strip()).first():
        raise HTTPException(409, "Ya existe un material con ese nombre.")
    m = TallerMaterial(**body.model_dump()); m.nombre = m.nombre.strip()
    db.add(m); db.commit(); db.refresh(m)
    return _mat_dict(m)


@router.put("/materiales/{mid}")
def editar_material(mid: int, body: MaterialIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    m = db.query(TallerMaterial).filter(TallerMaterial.id == mid).first()
    if not m:
        raise HTTPException(404, "Material no encontrado")
    for k, v in body.model_dump().items():
        setattr(m, k, v)
    m.nombre = m.nombre.strip()
    db.commit(); db.refresh(m)
    return _mat_dict(m)


@router.delete("/materiales/{mid}", status_code=204)
def borrar_material(mid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    m = db.query(TallerMaterial).filter(TallerMaterial.id == mid).first()
    if m:
        db.delete(m); db.commit()


# ═══════════════════════════════════════════════════════════════════
#  HERRAJES / INSUMOS
# ═══════════════════════════════════════════════════════════════════
class HerrajeIn(BaseModel):
    nombre: str
    unidad: Optional[str] = "Unidad"
    costo_unitario: Optional[float] = None
    actualizado: Optional[str] = ""
    activo: Optional[bool] = True


@router.get("/herrajes")
def listar_herrajes(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    return [_herr_dict(h) for h in db.query(TallerHerraje).order_by(TallerHerraje.nombre).all()]


@router.post("/herrajes", status_code=201)
def crear_herraje(body: HerrajeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    if db.query(TallerHerraje).filter(TallerHerraje.nombre == body.nombre.strip()).first():
        raise HTTPException(409, "Ya existe un herraje/insumo con ese nombre.")
    h = TallerHerraje(**body.model_dump()); h.nombre = h.nombre.strip()
    db.add(h); db.commit(); db.refresh(h)
    return _herr_dict(h)


@router.put("/herrajes/{hid}")
def editar_herraje(hid: int, body: HerrajeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    h = db.query(TallerHerraje).filter(TallerHerraje.id == hid).first()
    if not h:
        raise HTTPException(404, "Herraje/insumo no encontrado")
    for k, v in body.model_dump().items():
        setattr(h, k, v)
    h.nombre = h.nombre.strip()
    db.commit(); db.refresh(h)
    return _herr_dict(h)


@router.delete("/herrajes/{hid}", status_code=204)
def borrar_herraje(hid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    h = db.query(TallerHerraje).filter(TallerHerraje.id == hid).first()
    if h:
        db.delete(h); db.commit()


# ═══════════════════════════════════════════════════════════════════
#  PRODUCTOS  (receta relacional, componentes ilimitados)
# ═══════════════════════════════════════════════════════════════════
class ComponenteIn(BaseModel):
    tipo: str                               # 'material' | 'herraje'
    material_id: Optional[int] = None
    herraje_id: Optional[int] = None
    cantidad: Optional[float] = None


class ProductoIn(BaseModel):
    codigo: Optional[str] = ""
    nombre: str
    rubro: Optional[str] = ""
    subrubro: Optional[str] = ""
    medidas: Optional[str] = ""
    descripcion: Optional[str] = ""
    horas_mo: Optional[float] = None
    otros_costos: Optional[float] = None
    margen_propio: Optional[float] = None
    precio_lista1: Optional[float] = None
    costeo_aprobado: Optional[bool] = None
    es_personalizado: Optional[bool] = None
    origen_id: Optional[int] = None
    activo: Optional[bool] = True
    componentes: Optional[List[ComponenteIn]] = None


_SCALAR_FIELDS = ("codigo", "nombre", "rubro", "subrubro", "medidas", "descripcion",
                  "horas_mo", "otros_costos", "margen_propio", "precio_lista1",
                  "es_personalizado", "origen_id")


def _apply_componentes(p: TallerProducto, componentes, db: Session):
    """Reemplaza la receta del producto por la lista dada."""
    p.receta.clear()
    db.flush()
    for i, c in enumerate(componentes or []):
        tipo = (c.tipo or "material").strip()
        if tipo == "material" and c.material_id:
            p.receta.append(TallerRecetaItem(tipo="material", material_id=c.material_id,
                                             cantidad=c.cantidad, orden=i))
        elif tipo == "herraje" and c.herraje_id:
            p.receta.append(TallerRecetaItem(tipo="herraje", herraje_id=c.herraje_id,
                                             cantidad=c.cantidad, orden=i))


@router.get("/productos")
def listar_productos(rubro: str = "", q: str = "", solo_pendientes: bool = False,
                     user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    mats, herr = _maps(db)
    params = _get_config(db)
    query = db.query(TallerProducto)
    if rubro:
        query = query.filter(TallerProducto.rubro == rubro)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter((TallerProducto.nombre.ilike(like)) | (TallerProducto.codigo.ilike(like)))
    prods = query.order_by(TallerProducto.rubro, TallerProducto.nombre).all()
    rmap = _receta_map(db, [p.id for p in prods])
    rows = [_prod_dict(p, mats, herr, params, items=rmap.get(p.id, [])) for p in prods]
    if solo_pendientes:
        rows = [r for r in rows if r["estado_costo"] == "Pendiente"]
    return rows


@router.get("/productos/{pid}")
def detalle_producto(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    p = db.query(TallerProducto).filter(TallerProducto.id == pid).first()
    if not p:
        raise HTTPException(404, "Producto no encontrado")
    mats, herr = _maps(db)
    return _prod_dict(p, mats, herr, _get_config(db))


@router.post("/productos", status_code=201)
def crear_producto(body: ProductoIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    data = body.model_dump()
    p = TallerProducto()
    for f in _SCALAR_FIELDS:
        if data.get(f) is not None:
            setattr(p, f, data[f])
    p.nombre = (p.nombre or "").strip()
    if data.get("costeo_aprobado") is not None:
        p.costeo_aprobado = data["costeo_aprobado"]
    if data.get("activo") is not None:
        p.activo = data["activo"]
    db.add(p); db.flush()
    _apply_componentes(p, body.componentes, db)
    db.commit(); db.refresh(p)
    mats, herr = _maps(db)
    return _prod_dict(p, mats, herr, _get_config(db))


@router.put("/productos/{pid}")
def editar_producto(pid: int, body: ProductoIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    p = db.query(TallerProducto).filter(TallerProducto.id == pid).first()
    if not p:
        raise HTTPException(404, "Producto no encontrado")
    data = body.model_dump()
    for f in _SCALAR_FIELDS:
        if f in data:
            setattr(p, f, data[f])
    p.nombre = (p.nombre or "").strip()
    if data.get("costeo_aprobado") is not None:
        p.costeo_aprobado = data["costeo_aprobado"]
    if data.get("activo") is not None:
        p.activo = data["activo"]
    if body.componentes is not None:
        _apply_componentes(p, body.componentes, db)
    db.commit(); db.refresh(p)
    mats, herr = _maps(db)
    return _prod_dict(p, mats, herr, _get_config(db))


@router.post("/productos/{pid}/duplicar", status_code=201)
def duplicar_producto(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Duplica un producto estándar para crear uno personalizado, conservando la receta original."""
    _admin(user, db)
    base = db.query(TallerProducto).filter(TallerProducto.id == pid).first()
    if not base:
        raise HTTPException(404, "Producto no encontrado")
    nuevo = TallerProducto(
        codigo="", nombre=f"{base.nombre} (personalizado)", rubro=base.rubro, subrubro=base.subrubro,
        medidas=base.medidas, descripcion=getattr(base, "descripcion", "") or "",
        horas_mo=base.horas_mo, otros_costos=base.otros_costos, margen_propio=base.margen_propio,
        precio_lista1=base.precio_lista1, es_personalizado=True, origen_id=base.id,
        costeo_aprobado=False, activo=True,
    )
    db.add(nuevo); db.flush()
    for it in list(base.receta or []):
        nuevo.receta.append(TallerRecetaItem(tipo=it.tipo, material_id=it.material_id,
                                             herraje_id=it.herraje_id, cantidad=it.cantidad, orden=it.orden))
    db.commit(); db.refresh(nuevo)
    mats, herr = _maps(db)
    return _prod_dict(nuevo, mats, herr, _get_config(db))


@router.delete("/productos/{pid}", status_code=204)
def borrar_producto(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    p = db.query(TallerProducto).filter(TallerProducto.id == pid).first()
    if p:
        db.delete(p); db.commit()


# ═══════════════════════════════════════════════════════════════════
#  PARÁMETROS  (recargo como %, IVA como %)
# ═══════════════════════════════════════════════════════════════════
class ParamsIn(BaseModel):
    # recargo_pct: % sobre costo (65 => precio = costo × 1,65). Interno: margen_default = pct/100.
    recargo_pct: Optional[float] = None
    desperdicio_pct: Optional[float] = None
    valor_hora: Optional[float] = None
    iva_pct: Optional[float] = None
    dias_produccion: Optional[int] = None


def _params_out(c: dict) -> dict:
    margen = float(c.get("margen_default", 2.0) or 0)
    desp = float(c.get("desperdicio", 0.0) or 0)
    iva = float(c.get("iva", 0.21) or 0)
    return {
        "recargo_pct": round(margen * 100, 2),
        "desperdicio_pct": round(desp * 100, 2),
        "iva_pct": round(iva * 100, 2),
        "valor_hora": c.get("valor_hora", 10000.0),
        "dias_produccion": c.get("dias_produccion", 15),
        "margen_default": margen, "desperdicio": desp, "iva": iva,
    }


@router.get("/parametros")
def get_parametros(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    out = _params_out(_get_config(db))
    out["can_edit"] = _can(user, db, "edit")
    return out


@router.put("/parametros")
def set_parametros(body: ParamsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    patch = {}
    if body.recargo_pct is not None:     patch["margen_default"] = body.recargo_pct / 100.0
    if body.desperdicio_pct is not None: patch["desperdicio"] = body.desperdicio_pct / 100.0
    if body.iva_pct is not None:         patch["iva"] = body.iva_pct / 100.0
    if body.valor_hora is not None:      patch["valor_hora"] = body.valor_hora
    if body.dias_produccion is not None: patch["dias_produccion"] = int(body.dias_produccion)
    c = _set_config_dict(db, patch)
    return _params_out(c)


# ═══════════════════════════════════════════════════════════════════
#  RESUMEN
# ═══════════════════════════════════════════════════════════════════
@router.get("/resumen")
def resumen(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    mats, herr = _maps(db)
    params = _get_config(db)
    prods = db.query(TallerProducto).all()
    rmap = _receta_map(db, [p.id for p in prods])
    total = len(prods)
    con_costo = 0
    por_rubro: dict = {}
    for p in prods:
        c = _calc(p, mats, herr, params, items=rmap.get(p.id, []))
        rub = p.rubro or "(sin rubro)"
        r = por_rubro.setdefault(rub, {"rubro": rub, "productos": 0, "con_costo": 0, "costo_total": 0.0})
        r["productos"] += 1
        if c["costo_total"] > 0:
            con_costo += 1; r["con_costo"] += 1; r["costo_total"] += c["costo_total"]
    for r in por_rubro.values():
        r["costo_promedio"] = round(r["costo_total"] / r["con_costo"], 2) if r["con_costo"] else 0
    return {"total": total, "con_costo": con_costo, "pendientes": total - con_costo,
            "pct_avance": round(100 * con_costo / total, 1) if total else 0,
            "por_rubro": sorted(por_rubro.values(), key=lambda x: x["rubro"])}


# ═══════════════════════════════════════════════════════════════════
#  SEED / IMPORT  (desde el Excel "Costos taller FINAL")
# ═══════════════════════════════════════════════════════════════════
def _num(v):
    try:
        if v is None or v == "":
            return None
        return float(v)
    except Exception:
        return None


def _seed_from_data(db: Session, data: dict, *, overwrite_costs: bool = False) -> dict:
    """Inserta materiales, herrajes y productos (con receta) desde un dict ya parseado.

    Idempotente: materiales/herrajes por nombre, productos por código (o nombre).
    No duplica. No borra pedidos ni productos existentes.
    overwrite_costs=False: no pisa costos ya cargados (sólo completa faltantes).
    """
    res = {"materiales": 0, "herrajes": 0, "productos": 0, "componentes": 0, "conflictos": []}

    for md in data.get("materiales", []):
        nombre = (md.get("nombre") or "").strip()
        if not nombre:
            continue
        m = db.query(TallerMaterial).filter(TallerMaterial.nombre == nombre).first()
        if not m:
            m = TallerMaterial(nombre=nombre); db.add(m); res["materiales"] += 1
        m.codigo_sistema = md.get("codigo_sistema") or m.codigo_sistema or ""
        for f in ("ancho_cm", "alto_cm", "costo_placa", "m2_placa"):
            val = _num(md.get(f))
            if val is not None and (overwrite_costs or getattr(m, f) is None):
                setattr(m, f, val)
        m.actualizado = md.get("actualizado") or m.actualizado or ""
    db.flush()

    for hd in data.get("herrajes", []):
        nombre = (hd.get("nombre") or "").strip()
        if not nombre:
            continue
        h = db.query(TallerHerraje).filter(TallerHerraje.nombre == nombre).first()
        if not h:
            h = TallerHerraje(nombre=nombre); db.add(h); res["herrajes"] += 1
        h.unidad = (hd.get("unidad") or h.unidad or "Unidad").strip()
        cu = _num(hd.get("costo_unitario"))
        if cu is not None and (overwrite_costs or h.costo_unitario is None):
            h.costo_unitario = cu
        h.actualizado = hd.get("actualizado") or h.actualizado or ""
    db.flush()

    mat_by_name = {m.nombre.strip().lower(): m for m in db.query(TallerMaterial).all()}
    her_by_name = {h.nombre.strip().lower(): h for h in db.query(TallerHerraje).all()}

    for pd_ in data.get("productos", []):
        nombre = (pd_.get("nombre") or "").strip()
        if not nombre:
            continue
        codigo = (pd_.get("codigo") or "").strip()
        p = None
        if codigo:
            p = db.query(TallerProducto).filter(TallerProducto.codigo == codigo).first()
        if not p:
            p = db.query(TallerProducto).filter(TallerProducto.nombre == nombre).first()
        nuevo = p is None
        if nuevo:
            p = TallerProducto(nombre=nombre); db.add(p); res["productos"] += 1
        p.codigo = codigo or p.codigo or ""
        p.nombre = nombre
        p.rubro = pd_.get("rubro") or ""
        p.subrubro = pd_.get("subrubro") or ""
        p.medidas = pd_.get("medidas") or ""
        if _num(pd_.get("horas_mo")) is not None and (overwrite_costs or p.horas_mo is None):
            p.horas_mo = _num(pd_.get("horas_mo"))
        if _num(pd_.get("otros_costos")) is not None and (overwrite_costs or p.otros_costos is None):
            p.otros_costos = _num(pd_.get("otros_costos"))
        if _num(pd_.get("margen_propio")) is not None:
            p.margen_propio = _num(pd_.get("margen_propio"))
        if _num(pd_.get("precio_lista1")) is not None:
            p.precio_lista1 = _num(pd_.get("precio_lista1"))
        db.flush()
        # Receta: sólo si el producto es nuevo o aún no tiene receta (no pisar ediciones manuales)
        if nuevo or not (p.receta or []):
            p.receta.clear(); db.flush()
            orden = 0
            for c in pd_.get("componentes", []):
                key = (c.get("nombre") or "").strip().lower()
                cant = _num(c.get("cantidad"))
                if c.get("tipo") == "material" and key in mat_by_name:
                    p.receta.append(TallerRecetaItem(tipo="material", material_id=mat_by_name[key].id,
                                                     cantidad=cant, orden=orden)); orden += 1; res["componentes"] += 1
                elif c.get("tipo") == "herraje" and key in her_by_name:
                    p.receta.append(TallerRecetaItem(tipo="herraje", herraje_id=her_by_name[key].id,
                                                     cantidad=cant, orden=orden)); orden += 1; res["componentes"] += 1
                elif key:
                    res["conflictos"].append({"producto": nombre, "componente": c.get("nombre"), "tipo": c.get("tipo")})
    db.commit()
    return res


def seed_taller_if_empty(db: Session) -> dict:
    """Auto-seed en startup: si no hay productos, carga el seed bundleado. Idempotente."""
    try:
        if db.query(TallerProducto).count() > 0:
            return {"skipped": "ya hay productos"}
        if not os.path.exists(_SEED_PATH):
            return {"skipped": "sin archivo de seed"}
        data = json.load(open(_SEED_PATH, encoding="utf-8"))
        return _seed_from_data(db, data)
    except Exception as e:
        db.rollback()
        return {"error": str(e)}


@router.get("/lista-precios.pdf")
def lista_precios_pdf_endpoint(rubro: str = "", solo_con_precio: bool = False,
                               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from fastapi import Response
    _admin(user, db, "view")
    mats, herr = _maps(db)
    params = _get_config(db)
    query = db.query(TallerProducto).filter(TallerProducto.activo == True)  # noqa: E712
    if rubro:
        query = query.filter(TallerProducto.rubro == rubro)
    prods = query.order_by(TallerProducto.rubro, TallerProducto.nombre).all()
    rmap = _receta_map(db, [p.id for p in prods])
    items = []
    for p in prods:
        d = _prod_dict(p, mats, herr, params, items=rmap.get(p.id, []))
        if solo_con_precio and not d.get("precio_sugerido"):
            continue
        items.append(d)
    from app.services.taller_pdf import lista_precios_pdf
    pdf = lista_precios_pdf(items, rubro=rubro, con_iva=True)
    fname = f"lista-precios{('-' + rubro.lower().replace(' ', '-')) if rubro else ''}.pdf"
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f"inline; filename={fname}"})


@router.post("/importar-seed")
def importar_seed(overwrite_costs: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Importa/actualiza desde el seed bundleado del Excel (manual, idempotente)."""
    _admin(user, db)
    if not os.path.exists(_SEED_PATH):
        raise HTTPException(404, "No hay archivo de seed en el servidor.")
    data = json.load(open(_SEED_PATH, encoding="utf-8"))
    return {"ok": True, "importado": _seed_from_data(db, data, overwrite_costs=overwrite_costs)}


@router.post("/import")
async def importar_excel(file: UploadFile = File(...), overwrite_costs: bool = False,
                         user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Importa desde un Excel con el formato de 'Costos taller FINAL'."""
    _admin(user, db)
    import openpyxl
    content = await file.read()
    if not content:
        raise HTTPException(400, "El archivo está vacío.")
    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    except Exception as e:
        raise HTTPException(400, f"No se pudo leer el Excel: {e}")

    def s(v):
        if v is None:
            return ""
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v).strip()

    data = {"materiales": [], "herrajes": [], "productos": []}

    if "Parámetros" in wb.sheetnames:
        pv = {}
        for row in wb["Parámetros"].iter_rows(values_only=True):
            if not row or row[0] is None:
                continue
            key = str(row[0]).lower()
            val = row[1] if len(row) > 1 else None
            if "margen" in key and _num(val) is not None: pv["margen_default"] = _num(val)
            elif "desperdicio" in key and _num(val) is not None: pv["desperdicio"] = _num(val)
            elif "valor hora" in key and _num(val) is not None: pv["valor_hora"] = _num(val)
            elif "días hábiles" in key and _num(val) is not None: pv["dias_produccion"] = int(_num(val))
        if pv:
            _set_config_dict(db, pv)

    if "Materiales" in wb.sheetnames:
        for r in list(wb["Materiales"].iter_rows(min_row=2, values_only=True)):
            nombre = s(r[0]) if r else ""
            if not nombre or (len(nombre) > 60 and not s(r[1])):
                continue
            data["materiales"].append({"nombre": nombre, "codigo_sistema": s(r[1]),
                "ancho_cm": _num(r[2]), "alto_cm": _num(r[3]), "costo_placa": _num(r[4]),
                "m2_placa": _num(r[5]), "actualizado": s(r[7]) if len(r) > 7 else ""})

    if "Herrajes_Insumos" in wb.sheetnames:
        for r in list(wb["Herrajes_Insumos"].iter_rows(min_row=2, values_only=True)):
            nombre = s(r[0]) if r else ""
            if not nombre:
                continue
            data["herrajes"].append({"nombre": nombre,
                "unidad": s(r[1]) if len(r) > 1 and r[1] else "Unidad",
                "costo_unitario": _num(r[2]) if len(r) > 2 else None,
                "actualizado": s(r[3]) if len(r) > 3 else ""})

    if "Productos" in wb.sheetnames:
        for r in list(wb["Productos"].iter_rows(min_row=2, values_only=True)):
            nombre = s(r[1]) if r and len(r) > 1 else ""
            if not nombre:
                continue
            comp = []
            if s(r[5]): comp.append({"tipo": "material", "nombre": s(r[5]), "cantidad": _num(r[6])})
            if s(r[7]): comp.append({"tipo": "material", "nombre": s(r[7]), "cantidad": _num(r[8])})
            for hn, cn in ((9, 10), (11, 12), (13, 14)):
                if s(r[hn]): comp.append({"tipo": "herraje", "nombre": s(r[hn]), "cantidad": _num(r[cn])})
            data["productos"].append({"codigo": s(r[0]), "nombre": nombre, "rubro": s(r[2]),
                "subrubro": s(r[3]), "medidas": s(r[4]), "horas_mo": _num(r[15]),
                "otros_costos": _num(r[16]), "margen_propio": _num(r[21]),
                "precio_lista1": _num(r[25]), "componentes": comp})

    return {"ok": True, "importado": _seed_from_data(db, data, overwrite_costs=overwrite_costs)}


# ═══════════════════════════════════════════════════════════════════
#  COMPRA DE PLACAS (m² de pedidos no entregados → placas a comprar)
# ═══════════════════════════════════════════════════════════════════
@router.get("/compra-placas")
def compra_placas(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    import math as _math
    from app.models.taller import TallerPedido
    from app.routers.taller import ACTIVOS
    _admin(user, db, "view")
    mats, herr = _maps(db)
    params = _get_config(db)
    prod_by_id = {p.id: p for p in db.query(TallerProducto).all()}
    rmap = _receta_map(db, list(prod_by_id.keys()))

    need: dict = {}   # material_id -> m² con merma
    for ped in db.query(TallerPedido).filter(TallerPedido.estado.in_(ACTIVOS)).all():
        for it in (ped.items or []):
            pid = it.producto_id
            if not pid or pid not in prod_by_id:
                continue
            pend = max(0, (it.cantidad or 0) - (it.cantidad_entregada or 0))
            if pend <= 0:
                continue
            calc = calc_producto(prod_by_id[pid], mats, herr, params, items=rmap.get(pid, []))
            for mid, m2 in (calc.get("por_material") or {}).items():
                need[mid] = need.get(mid, 0.0) + m2 * pend

    out = []
    total_costo = 0.0
    for mid, m2need in need.items():
        m = mats.get(mid)
        if not m:
            continue
        m2placa = float(m.m2_placa) if m.m2_placa else 0
        placas = _math.ceil(m2need / m2placa) if m2placa else 0
        costo = placas * float(m.costo_placa) if m.costo_placa else 0
        total_costo += costo
        out.append({"material_id": mid, "material": m.nombre,
            "m2_necesarios": round(m2need, 2), "m2_placa": m2placa,
            "placas_a_comprar": placas, "costo_estimado": round(costo, 2)})
    out.sort(key=lambda r: r["material"])
    return {"items": out, "total_costo": round(total_costo, 2)}

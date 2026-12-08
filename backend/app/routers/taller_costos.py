"""Taller — Fase 2: costos y precios (materiales, herrajes, productos con receta).

Comparte prefijo /taller y la config (TallerConfig) con el router de pedidos.
"""
import io
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models.users import User
from app.models.taller_costos import TallerMaterial, TallerHerraje, TallerProducto
from app.models.taller import TallerConfig
from app.routers.taller import _can, _admin, _get_config, _set_config_dict
from app.services.taller_calc import calc_producto, costo_m2 as _costo_m2_svc

router = APIRouter(prefix="/taller", tags=["taller-costos"])


# ── Cálculo de costo/precio ────────────────────────────────────────
def _calc(p, mats: dict, herr: dict, params: dict) -> dict:
    return calc_producto(p, mats, herr, params)


def _maps(db: Session):
    mats = {m.id: m for m in db.query(TallerMaterial).all()}
    herr = {h.id: h for h in db.query(TallerHerraje).all()}
    return mats, herr


# ── Serializadores ────────────────────────────────────────────────
def _mat_dict(m: TallerMaterial) -> dict:
    return {"id": m.id, "nombre": m.nombre, "codigo_sistema": m.codigo_sistema or "",
            "ancho_cm": m.ancho_cm, "alto_cm": m.alto_cm, "costo_placa": m.costo_placa,
            "m2_placa": m.m2_placa, "costo_m2": m.costo_m2, "actualizado": m.actualizado or "", "activo": bool(m.activo)}


def _herr_dict(h: TallerHerraje) -> dict:
    return {"id": h.id, "nombre": h.nombre, "unidad": h.unidad or "Unidad",
            "costo_unitario": h.costo_unitario, "actualizado": h.actualizado or "", "activo": bool(h.activo)}


def _prod_dict(p: TallerProducto, mats: dict, herr: dict, params: dict) -> dict:
    d = {
        "id": p.id, "codigo": p.codigo or "", "nombre": p.nombre,
        "rubro": p.rubro or "", "subrubro": p.subrubro or "", "medidas": p.medidas or "",
        "material1_id": p.material1_id, "m2_material1": p.m2_material1,
        "material2_id": p.material2_id, "m2_material2": p.m2_material2,
        "herraje1_id": p.herraje1_id, "cant1": p.cant1,
        "herraje2_id": p.herraje2_id, "cant2": p.cant2,
        "herraje3_id": p.herraje3_id, "cant3": p.cant3,
        "horas_mo": p.horas_mo, "otros_costos": p.otros_costos,
        "margen_propio": p.margen_propio, "precio_lista1": p.precio_lista1, "activo": bool(p.activo),
        "material1": mats[p.material1_id].nombre if p.material1_id in mats else "",
        "material2": mats[p.material2_id].nombre if p.material2_id in mats else "",
        "herraje1": herr[p.herraje1_id].nombre if p.herraje1_id in herr else "",
        "herraje2": herr[p.herraje2_id].nombre if p.herraje2_id in herr else "",
        "herraje3": herr[p.herraje3_id].nombre if p.herraje3_id in herr else "",
    }
    d.update(_calc(p, mats, herr, params))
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
#  HERRAJES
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
        raise HTTPException(409, "Ya existe un herraje con ese nombre.")
    h = TallerHerraje(**body.model_dump()); h.nombre = h.nombre.strip()
    db.add(h); db.commit(); db.refresh(h)
    return _herr_dict(h)


@router.put("/herrajes/{hid}")
def editar_herraje(hid: int, body: HerrajeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    h = db.query(TallerHerraje).filter(TallerHerraje.id == hid).first()
    if not h:
        raise HTTPException(404, "Herraje no encontrado")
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
#  PRODUCTOS
# ═══════════════════════════════════════════════════════════════════
class ProductoIn(BaseModel):
    codigo: Optional[str] = ""
    nombre: str
    rubro: Optional[str] = ""
    subrubro: Optional[str] = ""
    medidas: Optional[str] = ""
    material1_id: Optional[int] = None
    m2_material1: Optional[float] = None
    material2_id: Optional[int] = None
    m2_material2: Optional[float] = None
    herraje1_id: Optional[int] = None
    cant1: Optional[float] = None
    herraje2_id: Optional[int] = None
    cant2: Optional[float] = None
    herraje3_id: Optional[int] = None
    cant3: Optional[float] = None
    horas_mo: Optional[float] = None
    otros_costos: Optional[float] = None
    margen_propio: Optional[float] = None
    precio_lista1: Optional[float] = None
    activo: Optional[bool] = True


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
    rows = [_prod_dict(p, mats, herr, params) for p in query.order_by(TallerProducto.rubro, TallerProducto.nombre).all()]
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
    p = TallerProducto(**body.model_dump()); p.nombre = p.nombre.strip()
    db.add(p); db.commit(); db.refresh(p)
    mats, herr = _maps(db)
    return _prod_dict(p, mats, herr, _get_config(db))


@router.put("/productos/{pid}")
def editar_producto(pid: int, body: ProductoIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    p = db.query(TallerProducto).filter(TallerProducto.id == pid).first()
    if not p:
        raise HTTPException(404, "Producto no encontrado")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    p.nombre = p.nombre.strip()
    db.commit(); db.refresh(p)
    mats, herr = _maps(db)
    return _prod_dict(p, mats, herr, _get_config(db))


@router.delete("/productos/{pid}", status_code=204)
def borrar_producto(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    p = db.query(TallerProducto).filter(TallerProducto.id == pid).first()
    if p:
        db.delete(p); db.commit()


# ═══════════════════════════════════════════════════════════════════
#  PARÁMETROS
# ═══════════════════════════════════════════════════════════════════
class ParamsIn(BaseModel):
    margen_default: Optional[float] = None
    desperdicio: Optional[float] = None
    valor_hora: Optional[float] = None
    dias_produccion: Optional[int] = None


@router.get("/parametros")
def get_parametros(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    c = _get_config(db)
    return {"margen_default": c.get("margen_default", 2.0), "desperdicio": c.get("desperdicio", 0.0),
            "valor_hora": c.get("valor_hora", 10000.0), "dias_produccion": c.get("dias_produccion", 15),
            "can_edit": _can(user, db, "edit")}


@router.put("/parametros")
def set_parametros(body: ParamsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    patch = {k: v for k, v in body.model_dump().items() if v is not None}
    c = _set_config_dict(db, patch)
    return {"margen_default": c.get("margen_default", 2.0), "desperdicio": c.get("desperdicio", 0.0),
            "valor_hora": c.get("valor_hora", 10000.0), "dias_produccion": c.get("dias_produccion", 15)}


# ═══════════════════════════════════════════════════════════════════
#  RESUMEN
# ═══════════════════════════════════════════════════════════════════
@router.get("/resumen")
def resumen(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db, "view")
    mats, herr = _maps(db)
    params = _get_config(db)
    prods = db.query(TallerProducto).all()
    total = len(prods)
    con_costo = 0
    por_rubro: dict = {}
    for p in prods:
        c = _calc(p, mats, herr, params)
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
#  IMPORT del Excel "Costos taller"
# ═══════════════════════════════════════════════════════════════════
def _num(v):
    try:
        if v is None or v == "":
            return None
        return float(v)
    except Exception:
        return None


@router.post("/import")
async def importar_excel(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _admin(user, db)
    import openpyxl
    content = await file.read()
    if not content:
        raise HTTPException(400, "El archivo está vacío.")
    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    except Exception as e:
        raise HTTPException(400, f"No se pudo leer el Excel: {e}")

    res = {"materiales": 0, "herrajes": 0, "productos": 0}

    # ── Parámetros ──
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

    # ── Materiales ──
    if "Materiales" in wb.sheetnames:
        for row in list(wb["Materiales"].iter_rows(values_only=True))[1:]:
            if not row or not row[0]:
                continue
            nombre = str(row[0]).strip()
            m = db.query(TallerMaterial).filter(TallerMaterial.nombre == nombre).first() or TallerMaterial(nombre=nombre)
            m.codigo_sistema = str(row[1]).strip() if len(row) > 1 and row[1] else (m.codigo_sistema or "")
            m.ancho_cm = _num(row[2]) if len(row) > 2 else m.ancho_cm
            m.alto_cm  = _num(row[3]) if len(row) > 3 else m.alto_cm
            m.costo_placa = _num(row[4]) if len(row) > 4 else m.costo_placa
            m.m2_placa = _num(row[5]) if len(row) > 5 else m.m2_placa
            m.actualizado = str(row[7]).strip() if len(row) > 7 and row[7] else (m.actualizado or "")
            if not m.id:
                db.add(m); res["materiales"] += 1
            else:
                res["materiales"] += 1
        db.flush()

    # ── Herrajes ──
    if "Herrajes_Insumos" in wb.sheetnames:
        for row in list(wb["Herrajes_Insumos"].iter_rows(values_only=True))[1:]:
            if not row or not row[0]:
                continue
            nombre = str(row[0]).strip()
            h = db.query(TallerHerraje).filter(TallerHerraje.nombre == nombre).first() or TallerHerraje(nombre=nombre)
            h.unidad = str(row[1]).strip() if len(row) > 1 and row[1] else (h.unidad or "Unidad")
            h.costo_unitario = _num(row[2]) if len(row) > 2 else h.costo_unitario
            if not h.id:
                db.add(h); res["herrajes"] += 1
            else:
                res["herrajes"] += 1
        db.flush()

    # mapas por nombre (para resolver materiales/herrajes de los productos)
    mat_by_name = {m.nombre.strip().lower(): m for m in db.query(TallerMaterial).all()}
    her_by_name = {h.nombre.strip().lower(): h for h in db.query(TallerHerraje).all()}

    def _mat_id(v):
        if v and str(v).strip().lower() in mat_by_name:
            return mat_by_name[str(v).strip().lower()].id
        return None

    def _her_id(v):
        if v and str(v).strip().lower() in her_by_name:
            return her_by_name[str(v).strip().lower()].id
        return None

    # ── Productos ──
    if "Productos" in wb.sheetnames:
        for row in list(wb["Productos"].iter_rows(values_only=True))[1:]:
            if not row or not row[1]:   # col1 = Producto
                continue
            codigo = str(row[0]).strip() if row[0] else ""
            nombre = str(row[1]).strip()
            p = None
            if codigo:
                p = db.query(TallerProducto).filter(TallerProducto.codigo == codigo).first()
            if not p:
                p = db.query(TallerProducto).filter(TallerProducto.nombre == nombre).first()
            if not p:
                p = TallerProducto(nombre=nombre); db.add(p)
            g = lambda i: row[i] if len(row) > i else None
            p.codigo = codigo or p.codigo
            p.nombre = nombre
            p.rubro = str(g(2)).strip() if g(2) else ""
            p.subrubro = str(g(3)).strip() if g(3) else ""
            p.medidas = str(g(4)).strip() if g(4) else ""
            p.material1_id = _mat_id(g(5));  p.m2_material1 = _num(g(6))
            p.material2_id = _mat_id(g(7));  p.m2_material2 = _num(g(8))
            p.herraje1_id = _her_id(g(9));   p.cant1 = _num(g(10))
            p.herraje2_id = _her_id(g(11));  p.cant2 = _num(g(12))
            p.herraje3_id = _her_id(g(13));  p.cant3 = _num(g(14))
            p.horas_mo = _num(g(15));        p.otros_costos = _num(g(16))
            p.margen_propio = _num(g(21))
            p.precio_lista1 = _num(g(25))
            res["productos"] += 1
        db.flush()

    db.commit()
    return {"ok": True, "importado": res}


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

    # m² necesarios por material (de pedidos activos con producto del catálogo)
    need: dict = {}   # material_id -> m² con merma
    for ped in db.query(TallerPedido).filter(TallerPedido.estado.in_(ACTIVOS)).all():
        pid = getattr(ped, "producto_id", None)
        if not pid or pid not in prod_by_id:
            continue
        pend = max(0, (ped.cantidad or 0) - (ped.cantidad_entregada or 0))
        if pend <= 0:
            continue
        calc = calc_producto(prod_by_id[pid], mats, herr, params)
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
        out.append({
            "material_id": mid, "material": m.nombre,
            "m2_necesarios": round(m2need, 2), "m2_placa": m2placa,
            "placas_a_comprar": placas, "costo_estimado": round(costo, 2),
        })
    out.sort(key=lambda r: r["material"])
    return {"items": out, "total_costo": round(total_costo, 2)}

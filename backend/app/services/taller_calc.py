"""Cálculo de costo/precio de productos del taller (puro, sin dependencias de routers).

Usado por el router de costos (productos) y por el de pedidos (para traer
costo/precio/ganancia/m² automáticamente al elegir un producto).
"""
import math


def costo_m2(mat) -> float:
    if mat and mat.costo_placa and mat.m2_placa:
        return float(mat.costo_placa) / float(mat.m2_placa)
    return 0.0


def calc_producto(p, mats: dict, herr: dict, params: dict) -> dict:
    """mats/herr: {id: modelo}. params: config (margen_default, desperdicio, valor_hora)."""
    desp = float(params.get("desperdicio", 0) or 0)
    vh   = float(params.get("valor_hora", 0) or 0)

    m2_total = 0.0           # m² de placa con merma (para compra de placas)
    costo_mat = 0.0
    por_material = {}        # {material_id: m² con merma}
    for mid, m2 in ((p.material1_id, p.m2_material1), (p.material2_id, p.m2_material2)):
        if mid and m2:
            m2m = float(m2) * (1 + desp)
            m2_total += m2m
            por_material[mid] = por_material.get(mid, 0.0) + m2m
            costo_mat += m2m * costo_m2(mats.get(mid))

    costo_her = 0.0
    for hid, cant in ((p.herraje1_id, p.cant1), (p.herraje2_id, p.cant2), (p.herraje3_id, p.cant3)):
        if hid and cant:
            h = herr.get(hid)
            if h and h.costo_unitario:
                costo_her += float(cant) * float(h.costo_unitario)

    horas = float(p.horas_mo or 0)
    costo_mo = horas * vh
    otros = float(p.otros_costos or 0)
    costo_total = costo_mat + costo_her + costo_mo + otros
    margen = float(p.margen_propio) if p.margen_propio is not None else float(params.get("margen_default", 2) or 2)
    precio = costo_total * (1 + margen)
    return {
        "costo_material": round(costo_mat, 2), "costo_herrajes": round(costo_her, 2),
        "costo_mano_obra": round(costo_mo, 2), "otros_costos": round(otros, 2),
        "costo_total": round(costo_total, 2), "margen_aplicado": margen,
        "precio_sugerido": round(precio, 2),
        "estado_costo": "Con costo" if costo_total > 0 else "Pendiente",
        "horas": horas, "m2_total": round(m2_total, 4), "por_material": por_material,
    }

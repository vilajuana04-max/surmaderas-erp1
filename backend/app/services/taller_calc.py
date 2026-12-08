"""Cálculo de costo/precio de productos del taller (puro, sin dependencias de routers).

Receta relacional (TallerRecetaItem): cantidad ilimitada de componentes.
- material: cantidad en m² → m² × (1 + desperdicio) × costo_m2(material)
- herraje/insumo: cantidad × costo_unitario

Precio sin IVA = costo_total × (1 + recargo)        (recargo propio o el de Parámetros)
Precio con IVA = precio sin IVA × (1 + iva)
"""


def costo_m2(mat) -> float:
    if mat and mat.costo_placa and mat.m2_placa:
        return float(mat.costo_placa) / float(mat.m2_placa)
    return 0.0


def calc_producto(p, mats: dict, herr: dict, params: dict, items=None) -> dict:
    """mats/herr: {id: modelo}. params: config (margen_default, desperdicio, valor_hora, iva).

    items: lista de TallerRecetaItem. Si es None se usa p.receta (relación).
    """
    desp = float(params.get("desperdicio", 0) or 0)
    vh   = float(params.get("valor_hora", 0) or 0)
    iva  = float(params.get("iva", 0.21) or 0)

    if items is None:
        items = list(getattr(p, "receta", []) or [])

    m2_total = 0.0           # m² de placa con merma (para compra de placas)
    costo_mat = 0.0
    costo_her = 0.0
    por_material = {}        # {material_id: m² con merma}
    faltan_costos = False    # algún componente sin costo cargado

    for it in items:
        if it.tipo == "material" and it.material_id:
            m = mats.get(it.material_id)
            cant = float(it.cantidad or 0)
            if cant:
                m2m = cant * (1 + desp)
                m2_total += m2m
                por_material[it.material_id] = por_material.get(it.material_id, 0.0) + m2m
                cm2 = costo_m2(m)
                if cm2 <= 0:
                    faltan_costos = True
                costo_mat += m2m * cm2
        elif it.tipo == "herraje" and it.herraje_id:
            h = herr.get(it.herraje_id)
            cant = float(it.cantidad or 0)
            if cant:
                cu = float(h.costo_unitario) if (h and h.costo_unitario) else 0.0
                if cu <= 0:
                    faltan_costos = True
                costo_her += cant * cu

    horas = float(p.horas_mo or 0)
    costo_mo = horas * vh
    otros = float(p.otros_costos or 0)
    costo_total = costo_mat + costo_her + costo_mo + otros
    recargo = float(p.margen_propio) if p.margen_propio is not None else float(params.get("margen_default", 2) or 2)
    precio = costo_total * (1 + recargo)
    precio_iva = precio * (1 + iva)
    return {
        "costo_material": round(costo_mat, 2), "costo_herrajes": round(costo_her, 2),
        "costo_mano_obra": round(costo_mo, 2), "otros_costos": round(otros, 2),
        "costo_total": round(costo_total, 2), "margen_aplicado": recargo,
        "recargo_pct": round(recargo * 100, 2), "iva_pct": round(iva * 100, 2),
        "precio_sugerido": round(precio, 2), "precio_sugerido_iva": round(precio_iva, 2),
        "estado_costo": "Con costo" if costo_total > 0 else "Pendiente",
        "costo_completo": bool(costo_total > 0 and not faltan_costos),
        "faltan_costos": faltan_costos,
        "horas": horas, "m2_total": round(m2_total, 4), "por_material": por_material,
    }

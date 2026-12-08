"""PDFs del Taller en A5 vertical (WeasyPrint).

Tres documentos:
- remito_pdf          → Remito de entrega de un pedido (productos + cantidades, sin precios ni fotos).
- orden_pdf           → Orden de producción de un pedido (receta/materiales + fotos de referencia).
- lista_precios_pdf   → Lista de precios del catálogo (por rubro, varias páginas).

Reglas de paginado (comunes): página A5 vertical, encabezado de tabla que se repite en
cada página (thead), filas que nunca se parten (break-inside: avoid) y pie
"Página X de Y" + fecha de emisión.
"""
from datetime import date

from weasyprint import HTML

BRAND = "#3D2B1F"
ACCENT = "#C8964C"


def _money(v) -> str:
    try:
        return "$" + f"{int(round(float(v))):,}".replace(",", ".")
    except Exception:
        return "—"


def _esc(s) -> str:
    s = "" if s is None else str(s)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _branch_label(b: str) -> str:
    return {"luro": "Sucursal Luro", "independencia": "Sucursal Independencia"}.get((b or "").lower(), "Sur Maderas")


def _hoy() -> str:
    return date.today().strftime("%d/%m/%Y")


_BASE_CSS = f"""
  @page {{
    size: A5 portrait;
    margin: 12mm 11mm 14mm 11mm;
    @bottom-center {{ content: "Página " counter(page) " de " counter(pages); font-size: 7pt; color: #999; }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: Arial, Helvetica, sans-serif; font-size: 9pt; color: #222; margin: 0; }}
  .head {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 2px solid {ACCENT}; padding-bottom: 6px; margin-bottom: 10px; }}
  .brand {{ font-size: 15pt; font-weight: bold; color: {BRAND}; letter-spacing: 1px; }}
  .brand small {{ display:block; font-size: 7pt; font-weight: normal; color:#777; letter-spacing:0; }}
  .doc {{ text-align: right; }}
  .doc .t {{ font-size: 12pt; font-weight: bold; color: {BRAND}; }}
  .doc .n {{ font-size: 10pt; color: #444; }}
  .doc .d {{ font-size: 7.5pt; color: #888; }}
  .meta {{ width: 100%; border-collapse: collapse; margin-bottom: 10px; }}
  .meta td {{ font-size: 8pt; padding: 2px 4px; }}
  .meta .k {{ color: #888; width: 32%; }}
  table.items {{ width: 100%; border-collapse: collapse; }}
  table.items thead {{ display: table-header-group; }}
  table.items th {{ background: {BRAND}; color: #fff; padding: 5px 6px; text-align: left; font-size: 8pt; }}
  table.items td {{ padding: 4px 6px; border-bottom: 1px solid #eee; font-size: 8.5pt; }}
  table.items tr {{ break-inside: avoid; }}
  table.items tr:nth-child(even) td {{ background: #FAF6F2; }}
  .right {{ text-align: right; }}
  .rubro-row td {{ background: #F0E8DF; color: {BRAND}; font-weight: bold; font-size: 8.5pt; }}
  .total-row td {{ font-weight: bold; background: #F0E8DF; border-top: 2px solid {ACCENT}; }}
  .notas {{ margin-top: 8px; font-size: 8pt; color: #444; }}
  .notas b {{ color: {BRAND}; }}
  .firma {{ margin-top: 26px; display:flex; justify-content: space-between; font-size: 8pt; color:#555; }}
  .firma div {{ width: 45%; border-top: 1px solid #999; padding-top: 3px; text-align: center; }}
  .fotos {{ margin-top: 10px; }}
  .fotos .grid {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .fotos img {{ width: 48%; height: auto; border: 1px solid #ddd; break-inside: avoid; }}
  h3.sec {{ color: {BRAND}; font-size: 9.5pt; border-bottom: 1px solid {ACCENT}; padding-bottom: 2px; margin: 12px 0 4px; }}
"""


def _head(doc_title: str, numero: str) -> str:
    return f"""
    <div class="head">
      <div class="brand">SUR MADERAS<small>Taller · Mar del Plata</small></div>
      <div class="doc">
        <div class="t">{_esc(doc_title)}</div>
        <div class="n">{_esc(numero)}</div>
        <div class="d">Emitido: {_hoy()}</div>
      </div>
    </div>
    """


def _render(body_html: str) -> bytes:
    html = f"<html><head><meta charset='utf-8'><style>{_BASE_CSS}</style></head><body>{body_html}</body></html>"
    return HTML(string=html).write_pdf()


# ─────────────────────────────────────────────────────────────
#  REMITO DE ENTREGA  (sin precios, sin fotos)
# ─────────────────────────────────────────────────────────────
def remito_pdf(ped: dict) -> bytes:
    meta = f"""
    <table class="meta">
      <tr><td class="k">Pedido</td><td>{_esc(ped.get('numero'))}</td>
          <td class="k">Sucursal</td><td>{_esc(_branch_label(ped.get('branch')))}</td></tr>
      <tr><td class="k">Fecha de entrega</td><td>{_esc(ped.get('fecha_entrega') or '—')}</td>
          <td class="k">Estado</td><td>{_esc((ped.get('estado') or '').replace('_', ' ').capitalize())}</td></tr>
    </table>
    """
    items = ped.get("items") or []
    if not items:
        items = [{"producto": ped.get("producto") or "—", "cantidad_entregada": ped.get("cantidad_entregada") or ped.get("cantidad") or 0, "descripcion": ped.get("descripcion") or ""}]
    rows = "".join(
        f"<tr><td class='right'>{int(it.get('cantidad_entregada') or 0)}</td>"
        f"<td>{_esc(it.get('producto') or '—')}</td>"
        f"<td>{_esc(it.get('descripcion') or '')}</td></tr>"
        for it in items
    )
    tabla = f"""
    <table class="items">
      <thead><tr><th style="width:14%">Entreg.</th><th style="width:50%">Producto</th><th>Detalle</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
    """
    notas = f"<div class='notas'><b>Aclaraciones:</b> {_esc(ped.get('aclaraciones'))}</div>" if ped.get("aclaraciones") else ""
    firma = """
    <div class="firma"><div>Entregó</div><div>Recibió (aclaración y firma)</div></div>
    """
    return _render(_head("REMITO DE ENTREGA", ped.get("numero", "")) + meta + tabla + notas + firma)


# ─────────────────────────────────────────────────────────────
#  ORDEN DE PRODUCCIÓN  (receta + fotos de referencia)
# ─────────────────────────────────────────────────────────────
def orden_pdf(ped: dict, bloques: list, fotos: list) -> bytes:
    meta = f"""
    <table class="meta">
      <tr><td class="k">Pedido</td><td>{_esc(ped.get('numero'))}</td>
          <td class="k">Sucursal</td><td>{_esc(_branch_label(ped.get('branch')))}</td></tr>
      <tr><td class="k">Productos</td><td>{len(bloques)}</td>
          <td class="k">Fecha de entrega</td><td>{_esc(ped.get('fecha_entrega') or '—')}</td></tr>
    </table>
    """
    tabla = ""
    for b in bloques:
        horas = b.get("horas_mo")
        cab = (f"<h3 class='sec'>{_esc(b.get('producto') or '—')} — {int(b.get('cantidad') or 0)} u."
               f"{(' · ' + str(horas) + ' h MO') if horas is not None else ''}</h3>")
        if b.get("descripcion"):
            cab += f"<div class='notas'>{_esc(b.get('descripcion'))}</div>"
        receta = b.get("receta") or []
        if receta:
            filas = "".join(
                f"<tr><td>{_esc(c.get('tipo','').capitalize())}</td><td>{_esc(c.get('nombre'))}</td>"
                f"<td class='right'>{_esc(c.get('cantidad'))}</td><td>{_esc(c.get('unidad'))}</td></tr>"
                for c in receta
            )
            cab += f"""
            <table class="items">
              <thead><tr><th style="width:20%">Tipo</th><th>Componente</th><th class="right" style="width:18%">Cant.</th><th style="width:16%">Unidad</th></tr></thead>
              <tbody>{filas}</tbody>
            </table>
            """
        else:
            cab += "<div class='notas'>Producto personalizado o sin receta cargada en el catálogo.</div>"
        tabla += cab

    desc = ""
    acl = f"<div class='notas'><b>Aclaraciones del pedido:</b> {_esc(ped.get('aclaraciones'))}</div>" if ped.get("aclaraciones") else ""

    fotos_html = ""
    if fotos:
        imgs = "".join(
            f"<img src='data:{_esc(f.get('content_type') or 'image/jpeg')};base64,{f.get('file_data','')}' />"
            for f in fotos
        )
        fotos_html = f"<h3 class='sec'>Fotos de referencia</h3><div class='fotos'><div class='grid'>{imgs}</div></div>"

    return _render(_head("ORDEN DE PRODUCCIÓN", ped.get("numero", "")) + meta + tabla + desc + acl + fotos_html)


# ─────────────────────────────────────────────────────────────
#  LISTA DE PRECIOS  (catálogo, por rubro, varias páginas)
# ─────────────────────────────────────────────────────────────
def lista_precios_pdf(productos: list, rubro: str = "", con_iva: bool = True) -> bytes:
    titulo = "LISTA DE PRECIOS"
    sub = f"<div class='notas' style='margin:0 0 8px'>Rubro: <b>{_esc(rubro)}</b></div>" if rubro else ""
    precio_key = "precio_sugerido_iva" if con_iva else "precio_sugerido"
    encab = "Precio c/IVA" if con_iva else "Precio s/IVA"

    # agrupar por rubro conservando orden alfabético
    grupos: dict = {}
    for p in productos:
        grupos.setdefault(p.get("rubro") or "(sin rubro)", []).append(p)

    cuerpo = ""
    for rub in sorted(grupos):
        cuerpo += f"<tr class='rubro-row'><td colspan='4'>{_esc(rub)}</td></tr>"
        for p in sorted(grupos[rub], key=lambda x: x.get("nombre", "")):
            precio = p.get(precio_key)
            precio_txt = _money(precio) if precio else "—"
            cuerpo += (
                f"<tr><td style='width:16%'>{_esc(p.get('codigo') or '')}</td>"
                f"<td>{_esc(p.get('nombre'))}</td>"
                f"<td style='width:20%'>{_esc(p.get('medidas') or '')}</td>"
                f"<td class='right' style='width:20%'>{precio_txt}</td></tr>"
            )

    tabla = f"""
    <table class="items">
      <thead><tr><th>Código</th><th>Producto</th><th>Medidas</th><th class="right">{encab}</th></tr></thead>
      <tbody>{cuerpo}</tbody>
    </table>
    """
    nota = "<div class='notas' style='margin-top:10px'>Precios sugeridos de referencia. Sujetos a modificación sin previo aviso.</div>"
    return _render(_head(titulo, f"{len(productos)} productos") + sub + tabla + nota)

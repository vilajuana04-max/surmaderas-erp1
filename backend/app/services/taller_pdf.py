"""PDFs del Taller en A5 vertical (fpdf2 — liviano, sin WeasyPrint).

Tres documentos:
- remito_pdf          → Remito de entrega de un pedido (productos + cantidades, sin precios ni fotos).
- orden_pdf           → Orden de producción de un pedido (receta/materiales + fotos de referencia).
- lista_precios_pdf   → Lista de precios del catálogo (por rubro, varias páginas).

Se usa fpdf2 en vez de WeasyPrint porque este último agota la memoria del
contenedor (512 MB en Render) y el worker muere a mitad de la generación
("Failed to fetch"). fpdf2 es Python puro, no tiene dependencias nativas y
genera estos PDFs en milisegundos. El encabezado de cada tabla se repite
automáticamente en cada página y el pie muestra "Página X de Y" + fecha.
"""
from datetime import date
from io import BytesIO
import base64

from fpdf import FPDF
from fpdf.enums import XPos, YPos
try:
    from fpdf.fonts import FontFace
except Exception:  # pragma: no cover
    FontFace = None

BRAND  = (61, 43, 31)      # marrón
ACCENT = (200, 150, 76)    # dorado
GREY_L = (240, 232, 223)   # fondo rubro
GREY_T = (136, 136, 136)   # texto gris

USABLE = 126  # ancho útil aprox. en A5 con márgenes de 11 mm


def _money(v) -> str:
    try:
        return "$" + f"{int(round(float(v))):,}".replace(",", ".")
    except Exception:
        return "-"


def _lat(s) -> str:
    """Sanitiza a latin-1 (fuentes core de fpdf2) reemplazando caracteres típicos."""
    s = "" if s is None else str(s)
    for k, v in (("—", "-"), ("–", "-"), ("“", '"'), ("”", '"'),
                 ("‘", "'"), ("’", "'"), ("•", "-"), ("→", "->"), (" ", " ")):
        s = s.replace(k, v)
    return s.encode("latin-1", "replace").decode("latin-1")


def _branch_label(b: str) -> str:
    return {"luro": "Sucursal Luro", "independencia": "Sucursal Independencia"}.get((b or "").lower(), "Sur Maderas")


def _hoy() -> str:
    return date.today().strftime("%d/%m/%Y")


class _PDF(FPDF):
    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 7)
        self.set_text_color(150, 150, 150)
        self.cell(0, 6, _lat(f"Página {self.page_no()} de {{nb}}"), align="C")


def _new() -> "_PDF":
    pdf = _PDF(orientation="P", unit="mm", format="A5")
    pdf.set_margins(11, 12, 11)
    pdf.set_auto_page_break(auto=True, margin=14)
    try:
        pdf.alias_nb_pages()
    except Exception:
        pass
    pdf.add_page()
    return pdf


def _head(pdf: "_PDF", title: str, numero: str):
    top = pdf.get_y()
    # Marca (izquierda)
    pdf.set_xy(11, top)
    pdf.set_font("Helvetica", "B", 15)
    pdf.set_text_color(*BRAND)
    pdf.cell(70, 7, _lat("SUR MADERAS"))
    pdf.set_xy(11, top + 7)
    pdf.set_font("Helvetica", "", 7)
    pdf.set_text_color(*GREY_T)
    pdf.cell(70, 4, _lat("Taller - Mar del Plata"))
    # Documento (derecha)
    rx = pdf.w - 11 - 60
    pdf.set_xy(rx, top)
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(*BRAND)
    pdf.cell(60, 6, _lat(title), align="R")
    pdf.set_xy(rx, top + 6)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(68, 68, 68)
    pdf.cell(60, 5, _lat(numero or ""), align="R")
    pdf.set_xy(rx, top + 11)
    pdf.set_font("Helvetica", "", 7.5)
    pdf.set_text_color(*GREY_T)
    pdf.cell(60, 4, _lat("Emitido: " + _hoy()), align="R")
    # Línea divisoria
    y = top + 16
    pdf.set_draw_color(*ACCENT)
    pdf.set_line_width(0.5)
    pdf.line(11, y, pdf.w - 11, y)
    pdf.set_xy(11, y + 3)
    pdf.set_text_color(34, 34, 34)


def _meta(pdf: "_PDF", pairs: list):
    """pares (clave, valor) en dos columnas."""
    pdf.set_font("Helvetica", "", 8)
    col_k, col_v = 22, 41
    for i, (k, v) in enumerate(pairs):
        if i % 2 == 0:
            pdf.set_x(11)
        pdf.set_text_color(*GREY_T)
        pdf.cell(col_k, 5, _lat(k))
        pdf.set_text_color(34, 34, 34)
        if i % 2 == 1:
            pdf.cell(col_v, 5, _lat(v), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        else:
            pdf.cell(col_v, 5, _lat(v))
    if len(pairs) % 2 == 1:
        pdf.ln(5)
    pdf.ln(2)


def _section(pdf: "_PDF", text: str):
    if pdf.get_y() + 14 > pdf.h - 14:
        pdf.add_page()
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_text_color(*BRAND)
    pdf.cell(0, 5, _lat(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    y = pdf.get_y()
    pdf.set_draw_color(*ACCENT)
    pdf.set_line_width(0.3)
    pdf.line(11, y, pdf.w - 11, y)
    pdf.ln(1.5)
    pdf.set_text_color(34, 34, 34)


def _note(pdf: "_PDF", label: str, text: str):
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(68, 68, 68)
    if label:
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_text_color(*BRAND)
        pdf.cell(pdf.get_string_width(_lat(label)) + 1, 5, _lat(label))
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(68, 68, 68)
    pdf.multi_cell(0, 5, _lat(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(34, 34, 34)


def _hstyle():
    if FontFace is None:
        return None
    return FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=BRAND)


# ─────────────────────────────────────────────────────────────
#  REMITO DE ENTREGA  (sin precios, sin fotos)
# ─────────────────────────────────────────────────────────────
def remito_pdf(ped: dict) -> bytes:
    pdf = _new()
    _head(pdf, "REMITO DE ENTREGA", ped.get("numero", ""))
    _meta(pdf, [
        ("Pedido", ped.get("numero") or "-"),
        ("Sucursal", _branch_label(ped.get("branch"))),
        ("Entrega", ped.get("fecha_entrega") or "-"),
        ("Estado", (ped.get("estado") or "").replace("_", " ").capitalize() or "-"),
    ])

    items = ped.get("items") or []
    if not items:
        items = [{"producto": ped.get("producto") or "-",
                  "cantidad_entregada": ped.get("cantidad_entregada") or ped.get("cantidad") or 0,
                  "descripcion": ped.get("descripcion") or ""}]

    pdf.set_font("Helvetica", "", 8.5)
    with pdf.table(col_widths=(16, 50, 34), text_align=("CENTER", "LEFT", "LEFT"),
                   headings_style=_hstyle(), line_height=5.5, width=pdf.epw) as table:
        hr = table.row()
        for h in ("Entreg.", "Producto", "Detalle"):
            hr.cell(_lat(h))
        for it in items:
            r = table.row()
            r.cell(_lat(str(int(it.get("cantidad_entregada") or 0))))
            r.cell(_lat(it.get("producto") or "-"))
            r.cell(_lat(it.get("descripcion") or ""))

    if ped.get("aclaraciones"):
        pdf.ln(2)
        _note(pdf, "Aclaraciones: ", ped.get("aclaraciones"))

    # Firmas
    pdf.ln(16)
    y = pdf.get_y()
    w = (pdf.epw - 10) / 2
    pdf.set_draw_color(150, 150, 150)
    pdf.set_line_width(0.2)
    pdf.line(11, y, 11 + w, y)
    pdf.line(pdf.w - 11 - w, y, pdf.w - 11, y)
    pdf.set_xy(11, y + 1)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(85, 85, 85)
    pdf.cell(w, 5, _lat("Entregó"), align="C")
    pdf.set_xy(pdf.w - 11 - w, y + 1)
    pdf.cell(w, 5, _lat("Recibió (aclaración y firma)"), align="C")

    return bytes(pdf.output())


# ─────────────────────────────────────────────────────────────
#  ORDEN DE PRODUCCIÓN  (receta + fotos de referencia)
# ─────────────────────────────────────────────────────────────
def orden_pdf(ped: dict, bloques: list, fotos: list) -> bytes:
    pdf = _new()
    _head(pdf, "ORDEN DE PRODUCCIÓN", ped.get("numero", ""))
    _meta(pdf, [
        ("Pedido", ped.get("numero") or "-"),
        ("Sucursal", _branch_label(ped.get("branch"))),
        ("Productos", str(len(bloques))),
        ("Entrega", ped.get("fecha_entrega") or "-"),
    ])

    for b in bloques:
        horas = b.get("horas_mo")
        titulo = f"{b.get('producto') or '-'} - {int(b.get('cantidad') or 0)} u."
        if horas is not None:
            titulo += f" - {horas} h MO"
        _section(pdf, titulo)
        if b.get("descripcion"):
            _note(pdf, "", b.get("descripcion"))

        receta = b.get("receta") or []
        if receta:
            pdf.set_font("Helvetica", "", 8.5)
            with pdf.table(col_widths=(20, 46, 17, 17),
                           text_align=("LEFT", "LEFT", "RIGHT", "CENTER"),
                           headings_style=_hstyle(), line_height=5.5, width=pdf.epw) as table:
                hr = table.row()
                for h in ("Tipo", "Componente", "Cant.", "Unidad"):
                    hr.cell(_lat(h))
                for c in receta:
                    r = table.row()
                    r.cell(_lat((c.get("tipo") or "").capitalize()))
                    r.cell(_lat(c.get("nombre") or ""))
                    r.cell(_lat(str(c.get("cantidad") if c.get("cantidad") is not None else "")))
                    r.cell(_lat(c.get("unidad") or ""))
        else:
            _note(pdf, "", "Producto personalizado o sin receta cargada en el catálogo.")

    if ped.get("aclaraciones"):
        pdf.ln(1)
        _note(pdf, "Aclaraciones del pedido: ", ped.get("aclaraciones"))

    if fotos:
        _section(pdf, "Fotos de referencia")
        for f in fotos:
            data = f.get("file_data") or ""
            if not data:
                continue
            try:
                raw = base64.b64decode(data)
            except Exception:
                continue
            if pdf.get_y() + 95 > pdf.h - 14:
                pdf.add_page()
            try:
                info = pdf.image(BytesIO(raw), x=11, y=pdf.get_y(), w=70)
            except Exception:
                continue
            h = 70
            for attr in ("rendered_height",):
                try:
                    h = float(getattr(info, attr))
                    break
                except Exception:
                    try:
                        h = float(info[attr])
                        break
                    except Exception:
                        pass
            pdf.set_y(pdf.get_y() + min(h, 95) + 4)

    return bytes(pdf.output())


# ─────────────────────────────────────────────────────────────
#  LISTA DE PRECIOS  (catálogo, por rubro, varias páginas)
# ─────────────────────────────────────────────────────────────
def lista_precios_pdf(productos: list, rubro: str = "", con_iva: bool = True) -> bytes:
    pdf = _new()
    _head(pdf, "LISTA DE PRECIOS", f"{len(productos)} productos")
    if rubro:
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(68, 68, 68)
        pdf.cell(0, 5, _lat(f"Rubro: {rubro}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(1)
        pdf.set_text_color(34, 34, 34)

    precio_key = "precio_sugerido_iva" if con_iva else "precio_sugerido"
    encab = "Precio c/IVA" if con_iva else "Precio s/IVA"

    grupos: dict = {}
    for p in productos:
        grupos.setdefault(p.get("rubro") or "(sin rubro)", []).append(p)

    rubro_style = FontFace(emphasis="BOLD", color=BRAND, fill_color=GREY_L) if FontFace else None

    pdf.set_font("Helvetica", "", 8.5)
    with pdf.table(col_widths=(18, 46, 18, 18),
                   text_align=("LEFT", "LEFT", "LEFT", "RIGHT"),
                   headings_style=_hstyle(), line_height=5.5, width=pdf.epw) as table:
        hr = table.row()
        for h in ("Código", "Producto", "Medidas", encab):
            hr.cell(_lat(h))
        for rub in sorted(grupos):
            rr = table.row()
            rr.cell(_lat(rub), colspan=4, style=rubro_style)
            for p in sorted(grupos[rub], key=lambda x: x.get("nombre") or ""):
                precio = p.get(precio_key)
                r = table.row()
                r.cell(_lat(p.get("codigo") or ""))
                r.cell(_lat(p.get("nombre") or ""))
                r.cell(_lat(p.get("medidas") or ""))
                r.cell(_money(precio) if precio else "-")

    pdf.ln(3)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(*GREY_T)
    pdf.multi_cell(0, 4.5, _lat("Precios sugeridos de referencia. Sujetos a modificación sin previo aviso."),
                   new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    return bytes(pdf.output())

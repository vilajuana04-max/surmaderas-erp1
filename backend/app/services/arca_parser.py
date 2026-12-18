"""
Parser de "Mis Comprobantes — Recibidos" de ARCA (ex AFIP).

Objetivos:
  · Reconocer el formato real del archivo (xlsx o csv), encabezado en
    cualquiera de las primeras filas, separador ; o , y encoding latino/utf-8.
  · Usar los importes REALES del archivo (neto gravado, IVA, total…).
    Nunca inventa importes ni aplica 21% a todo.
  · Detectar notas de crédito / débito por código y por texto.

No depende de pandas: usa openpyxl para xlsx y csv para texto.
"""
import csv
import io
import re
import unicodedata
from datetime import date, datetime


# Códigos de comprobante ARCA
NC_CODES = {"3", "8", "13", "53", "203", "208", "213", "20", "120"}   # notas de crédito
ND_CODES = {"2", "7", "12", "52", "202", "207", "212"}                # notas de débito


def _norm(s) -> str:
    """minúsculas, sin acentos, sin puntos, espacios colapsados."""
    if s is None:
        return ""
    s = str(s)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower().replace(".", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _to_float(v) -> float:
    """Convierte un importe a float. Soporta float/int directos y strings
    en formato argentino (1.234,56) o internacional (1234.56)."""
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if not s:
        return 0.0
    s = s.replace("$", "").replace(" ", "")
    neg = s.startswith("-")
    s = s.lstrip("-+")
    # Formato argentino: coma decimal + punto de miles
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):     # 1.234,56
            s = s.replace(".", "").replace(",", ".")
        else:                                # 1,234.56
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        f = float(s)
    except ValueError:
        return 0.0
    return -f if neg else f


def _to_date(v):
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d/%m/%y", "%Y%m%d"):
        try:
            return datetime.strptime(s[:10] if fmt != "%Y%m%d" else s[:8], fmt).date()
        except ValueError:
            continue
    return None


# Mapa campo -> función que decide si un encabezado normalizado le corresponde.
def _match_field(h: str):
    if h.startswith("fecha"):
        return "fecha"
    if "tipo de comprobante" in h or h == "tipo comprobante" or h == "tipo cbte":
        return "tipo"
    if "punto de venta" in h or h == "pto venta" or h == "ptovta":
        return "punto_venta"
    if "numero desde" in h or h == "numero" or h == "nro comprobante" or h == "numero comprobante":
        return "numero"
    if ("doc emisor" in h and "tipo" not in h) or h == "cuit" or h == "cuit emisor" or "nro doc emisor" in h:
        return "cuit"
    if "denominacion emisor" in h or h == "denominacion" or "razon social" in h:
        return "denominacion"
    if "neto no gravado" in h:
        return "neto_no_gravado"
    # Neto gravado TOTAL. Excluye las columnas por alícuota ("...neto gravado iva 21%").
    if "neto gravado" in h and "iva" not in h:
        return "neto_gravado"
    if "op exentas" in h or "exenta" in h or h == "exento":
        return "exento"
    if "otros tributos" in h:
        return "otros_tributos"
    # IVA: la columna TOTAL de IVA ("Total IVA" o simplemente "IVA"),
    # nunca las columnas por alícuota ("IVA 21%", "IVA 2,5%"…) que llevan dígitos,
    # ni las de neto gravado por alícuota.
    toks = h.split()
    if "iva" in toks and not any(ch.isdigit() for ch in h) \
       and "neto" not in h and "gravado" not in h and "percep" not in h and "ret" not in toks:
        return "iva"
    if "imp total" in h or "importe total" in h or h == "total":
        return "total"
    return None


def _rows_from_bytes(content: bytes, filename: str):
    """Devuelve una lista de filas (cada fila = lista de celdas)."""
    name = (filename or "").lower()
    is_xlsx = name.endswith((".xlsx", ".xlsm", ".xltx")) or content[:2] == b"PK"
    if is_xlsx:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        rows = []
        for r in ws.iter_rows(values_only=True):
            rows.append(list(r))
        wb.close()
        return rows
    # CSV / texto
    text = None
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = content.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = content.decode("latin-1", errors="replace")
    sample = text[:5000]
    delim = ";" if sample.count(";") >= sample.count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    return [list(r) for r in reader]


def parse_arca(content: bytes, filename: str) -> dict:
    """
    Parsea el archivo y devuelve:
      { "ok": bool, "error": str|None, "colmap": {campo: idx},
        "rows": [ {fecha, tipo_codigo, comprobante_tipo, punto_venta, numero,
                   cuit, denominacion, neto_gravado, neto_no_gravado, exento,
                   iva, otros_tributos, total, is_nc, is_nd, errores:[...] } ] }
    """
    try:
        raw = _rows_from_bytes(content, filename)
    except Exception as e:
        return {"ok": False, "error": f"No se pudo leer el archivo: {e}", "rows": [], "colmap": {}}

    # 1) Localizar la fila de encabezados (entre las primeras 8 filas)
    header_idx, colmap = None, {}
    for i, row in enumerate(raw[:8]):
        m = {}
        for j, cell in enumerate(row):
            f = _match_field(_norm(cell))
            if f and f not in m:
                m[f] = j
        # Requisito mínimo para considerarlo encabezado válido
        if "fecha" in m and ("total" in m or "tipo" in m) and ("cuit" in m or "denominacion" in m):
            header_idx, colmap = i, m
            break

    if header_idx is None:
        return {"ok": False,
                "error": "No se reconocieron las columnas de ARCA (Fecha, Tipo, CUIT, Importes). "
                         "¿Es la descarga de Mis Comprobantes → Recibidos?",
                "rows": [], "colmap": {}}

    def cell(row, field):
        j = colmap.get(field)
        if j is None or j >= len(row):
            return None
        return row[j]

    out = []
    for row in raw[header_idx + 1:]:
        if not any(c not in (None, "") for c in row):
            continue  # fila vacía

        tipo_raw = cell(row, "tipo")
        tipo_txt = str(tipo_raw or "").strip()
        tn = _norm(tipo_txt)
        m_code = re.match(r"^(\d+)", tipo_txt.strip())
        tipo_codigo = m_code.group(1) if m_code else ""
        is_nc = (tipo_codigo in NC_CODES) or ("credito" in tn)
        is_nd = (tipo_codigo in ND_CODES) or ("debito" in tn)

        cuit = re.sub(r"\D", "", str(cell(row, "cuit") or ""))
        numero = str(cell(row, "numero") or "").strip()
        pv = str(cell(row, "punto_venta") or "").strip()

        rec = {
            "fecha":           _to_date(cell(row, "fecha")),
            "tipo_codigo":     tipo_codigo,
            "comprobante_tipo": tipo_txt,
            "punto_venta":     pv,
            "numero":          numero,
            "cuit":            cuit,
            "denominacion":    str(cell(row, "denominacion") or "").strip(),
            "neto_gravado":    _to_float(cell(row, "neto_gravado")),
            "neto_no_gravado": _to_float(cell(row, "neto_no_gravado")),
            "exento":          _to_float(cell(row, "exento")),
            "iva":             _to_float(cell(row, "iva")),
            "otros_tributos":  _to_float(cell(row, "otros_tributos")),
            "total":           _to_float(cell(row, "total")),
            "is_nc":           is_nc,
            "is_nd":           is_nd,
            "errores":         [],
        }
        if not rec["cuit"] or len(rec["cuit"]) < 11:
            rec["errores"].append("CUIT del emisor ausente o inválido")
        if rec["fecha"] is None:
            rec["errores"].append("Fecha ausente o ilegible")
        if rec["total"] == 0 and rec["neto_gravado"] == 0 and rec["iva"] == 0:
            rec["errores"].append("Sin importes")
        out.append(rec)

    return {"ok": True, "error": None, "colmap": colmap, "rows": out}


MONTHS = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO",
          "JULIO", "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]


def month_label_from_date(d: date) -> str:
    return MONTHS[d.month - 1] if d else ""

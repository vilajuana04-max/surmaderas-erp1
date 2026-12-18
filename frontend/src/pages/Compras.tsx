import React, { useEffect, useMemo, useRef, useState } from 'react'
import {
  Upload, Plus, Trash2, FileDown, FileSpreadsheet, Search, Paperclip,
  ChevronDown, ChevronRight, X, AlertTriangle, Calculator, Check, Download,
} from 'lucide-react'
import { api, fmt$, MONTHS, CURRENT_YEAR, CURRENT_MONTH_IDX } from '../api'
import { useBranch, branchLabel } from '../context/BranchContext'

const NAVY  = '#070614'
const CORAL = '#C8603A'
const ALL_YEARS = [2024, 2025, 2026, 2027]

/* ── Tipos ───────────────────────────────────────────────────────── */
type Purchase = {
  id: number
  purchase_date: string | null
  invoice_number: string | null
  provider_id: number | null
  provider_name: string | null
  cuit: string | null
  comprobante_tipo: string | null
  tipo_codigo: string | null
  punto_venta: string | null
  total_amount: number
  neto_gravado: number | null
  iva: number | null
  otros_tributos: number | null
  iva_computable: boolean
  iva_condicion: string
  origen: string
  arca_matched: boolean
  recibido: boolean
  adjunto_nombre: string | null
  has_adjunto: boolean
  flag: string | null
  month_label: string
  year: number
}
type Iva = {
  credito_estimado: number; credito_no_computable: number
  compras_neto: number; compras_total: number; comprobantes: number
  pendientes_verificacion: number; pendientes_recibir: number
  debito_estimado: number; ajuste_debito: number; ajuste_credito: number
  diferencia_preliminar: number; resultado_estudio: number | null; notas: string
}

const TIPOS = [
  'Factura A', 'Factura B', 'Factura C', 'Factura M',
  'Nota de Crédito A', 'Nota de Crédito B', 'Nota de Crédito C',
  'Nota de Débito A', 'Nota de Débito B', 'Nota de Débito C',
  'Recibo', 'Tique', 'Otro',
]

const emptyManual = {
  purchase_date: '', provider_name: '', cuit: '', comprobante_tipo: 'Factura A',
  punto_venta: '', invoice_number: '', neto_gravado: '', iva: '', total_amount: '',
  iva_condicion: 'pendiente', recibido: false,
  adjunto: '' as string, adjunto_nombre: '' as string,
}

/* ── Adjunto: imagen comprimida a ~1200px, PDF tal cual (máx 4MB) ── */
async function fileToAdjunto(file: File): Promise<{ data: string; nombre: string }> {
  const nombre = file.name
  if (file.type.startsWith('image/')) {
    const dataUrl = await new Promise<string>((res, rej) => {
      const r = new FileReader(); r.onload = () => res(r.result as string); r.onerror = rej
      r.readAsDataURL(file)
    })
    const img = await new Promise<HTMLImageElement>((res, rej) => {
      const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = dataUrl
    })
    const max = 1400
    const scale = Math.min(1, max / Math.max(img.width, img.height))
    const cv = document.createElement('canvas')
    cv.width = Math.round(img.width * scale); cv.height = Math.round(img.height * scale)
    cv.getContext('2d')!.drawImage(img, 0, 0, cv.width, cv.height)
    return { data: cv.toDataURL('image/jpeg', 0.75), nombre }
  }
  // PDF u otro
  if (file.size > 4 * 1024 * 1024) throw new Error('El archivo supera 4 MB.')
  const data = await new Promise<string>((res, rej) => {
    const r = new FileReader(); r.onload = () => res(r.result as string); r.onerror = rej
    r.readAsDataURL(file)
  })
  return { data, nombre }
}

/* ── Componente ──────────────────────────────────────────────────── */
export default function Compras() {
  const { branch, canSwitch, setBranch } = useBranch()
  const [year,  setYear]  = useState(CURRENT_YEAR)
  const [month, setMonth] = useState(MONTHS[CURRENT_MONTH_IDX])

  const [purchases, setPurchases] = useState<Purchase[]>([])
  const [iva, setIva] = useState<Iva | null>(null)
  const [loading, setLoading] = useState(true)

  // Filtros
  const [estado, setEstado] = useState<'todas'|'recibido'|'pendiente'>('todas')
  const [origen, setOrigen] = useState<'todas'|'arca'|'manual'>('todas')
  const [q, setQ] = useState('')

  // Importación ARCA
  const fileRef = useRef<HTMLInputElement>(null)
  const [importing, setImporting] = useState(false)
  const [importRes, setImportRes] = useState<any | null>(null)

  // Carga manual
  const [showManual, setShowManual] = useState(false)
  const [manual, setManual] = useState(emptyManual)
  const [savingManual, setSavingManual] = useState(false)

  // Grupos desplegados + panel IVA
  const [open, setOpen] = useState<Set<number>>(new Set())
  const [showIva, setShowIva] = useState(false)
  const [showExport, setShowExport] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams({ year: String(year), month, branch })
      if (estado !== 'todas') params.set('estado', estado)
      if (origen !== 'todas') params.set('origen', origen)
      if (q.trim()) params.set('q', q.trim())
      const [list, ivaRes] = await Promise.all([
        api.get<Purchase[]>(`/purchases/?${params.toString()}`),
        api.get<Iva>(`/purchases/iva/${year}/${month}?branch=${branch}`),
      ])
      // Los importes llegan como Decimal (texto en JSON): coercionar a número.
      const num = (v: any) => { const n = Number(v); return Number.isFinite(n) ? n : 0 }
      const numN = (v: any) => (v === null || v === undefined || v === '') ? null : num(v)
      setPurchases(list.map(p => ({
        ...p,
        total_amount: num(p.total_amount),
        neto_gravado: numN(p.neto_gravado),
        iva: numN(p.iva),
        otros_tributos: numN(p.otros_tributos),
      })))
      setIva(ivaRes)
    } catch (e: any) { console.error(e) }
    finally { setLoading(false) }
  }
  useEffect(() => { load() /* eslint-disable-next-line */ }, [year, month, branch, estado, origen])

  // Agrupar por proveedor (client-side, respeta filtros)
  const groups = useMemo(() => {
    const m = new Map<string, { id: number|null; name: string; cuit: string|null; items: Purchase[]; total: number; iva: number; pend: number }>()
    for (const p of purchases) {
      const key = String(p.provider_id ?? p.provider_name ?? '—')
      const g = m.get(key) ?? { id: p.provider_id, name: p.provider_name || '—', cuit: p.cuit, items: [], total: 0, iva: 0, pend: 0 }
      g.items.push(p); g.total += p.total_amount || 0; g.iva += p.iva || 0
      if (!p.recibido) g.pend += 1
      if (!g.cuit && p.cuit) g.cuit = p.cuit
      m.set(key, g)
    }
    return Array.from(m.values()).sort((a, b) => b.total - a.total)
  }, [purchases])

  const toggleOpen = (id: number) => setOpen(s => {
    const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n
  })

  const setRecibido = async (p: Purchase, val: boolean) => {
    setPurchases(ps => ps.map(x => x.id === p.id ? { ...x, recibido: val } : x))
    try { await api.patch(`/purchases/${p.id}`, { recibido: val }); load() }
    catch { setPurchases(ps => ps.map(x => x.id === p.id ? { ...x, recibido: !val } : x)) }
  }

  const attach = async (p: Purchase, file: File) => {
    try {
      const { data, nombre } = await fileToAdjunto(file)
      await api.patch(`/purchases/${p.id}`, { adjunto: data, adjunto_nombre: nombre })
      load()
    } catch (e: any) { alert('No se pudo adjuntar: ' + (e?.message || e)) }
  }

  const viewAdjunto = async (p: Purchase) => {
    try {
      const r = await api.get<{ nombre: string; data: string }>(`/purchases/${p.id}/adjunto`)
      const w = window.open(); if (w) w.document.write(
        `<title>${r.nombre || 'adjunto'}</title><body style="margin:0"><iframe src="${r.data}" style="border:0;width:100vw;height:100vh"></iframe>`)
    } catch { alert('No se pudo abrir el adjunto.') }
  }

  const del = async (p: Purchase) => {
    if (!confirm(`¿Eliminar el comprobante ${p.comprobante_tipo || ''} ${p.invoice_number || ''} de ${p.provider_name}?`)) return
    try { await api.delete(`/purchases/${p.id}`); load() } catch (e: any) { alert(e?.message || e) }
  }

  // ── Importar ARCA ──────────────────────────────────────────────
  const onFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]; if (!file) return
    e.target.value = ''
    setImporting(true); setImportRes(null)
    try {
      const fd = new FormData(); fd.append('file', file)
      const res = await api.upload<any>(`/purchases/import-arca?branch=${branch}`, fd)
      setImportRes(res); load()
    } catch (err: any) {
      setImportRes({ error: err?.message || String(err) })
    } finally { setImporting(false) }
  }

  // ── Guardar manual ─────────────────────────────────────────────
  const saveManual = async () => {
    if (!manual.provider_name.trim()) { alert('Ingresá el proveedor.'); return }
    const total = parseFloat(manual.total_amount || '0')
    if (!total && !parseFloat(manual.neto_gravado || '0')) { alert('Ingresá el importe total.'); return }
    const isNC = manual.comprobante_tipo.toLowerCase().includes('crédito')
    setSavingManual(true)
    try {
      await api.post('/purchases/', {
        purchase_date: manual.purchase_date || null,
        invoice_number: manual.invoice_number || null,
        provider_name: manual.provider_name.trim(),
        cuit: manual.cuit.replace(/\D/g, '') || null,
        comprobante_tipo: manual.comprobante_tipo,
        punto_venta: manual.punto_venta || null,
        total_amount: isNC ? -Math.abs(total) : total,
        neto_gravado: manual.neto_gravado ? (isNC ? -Math.abs(parseFloat(manual.neto_gravado)) : parseFloat(manual.neto_gravado)) : null,
        iva: manual.iva ? (isNC ? -Math.abs(parseFloat(manual.iva)) : parseFloat(manual.iva)) : null,
        iva_condicion: manual.iva_condicion,
        recibido: manual.recibido,
        adjunto: manual.adjunto || null,
        adjunto_nombre: manual.adjunto_nombre || null,
        month_label: manual.purchase_date ? undefined : month,
        year: manual.purchase_date ? undefined : year,
        branch,
      })
      setShowManual(false); setManual(emptyManual); load()
    } catch (e: any) { alert(e?.message || e) }
    finally { setSavingManual(false) }
  }

  const exportFile = (kind: 'pdf'|'xlsx', view: string, pid?: number) => {
    const pq = pid ? `&provider_id=${pid}` : ''
    const path = `/purchases/${kind}/${year}/${month}?branch=${branch}&view=${view}${pq}`
    const fname = `compras_${view}_${month}_${year}.${kind}`
    setShowExport(false)
    if (kind === 'pdf') api.pdf(path, fname); else api.download(path, fname)
  }

  const F = (v: number | null | undefined) => fmt$(v || 0)

  return (
    <div className="p-4 md:p-6 max-w-6xl mx-auto">
      {/* Encabezado */}
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <div className="mr-auto">
          <h1 className="text-2xl font-bold" style={{ color: NAVY }}>Compras y Gastos</h1>
          <p className="text-sm text-gray-500">Control interno de facturas e IVA · {branchLabel(branch)}</p>
        </div>
        {canSwitch && (
          <div className="flex rounded-lg overflow-hidden border border-gray-200">
            {(['luro','independencia'] as const).map(b => (
              <button key={b} onClick={() => setBranch(b)}
                className={`px-3 py-1.5 text-sm font-semibold ${branch===b ? 'text-white' : 'bg-white text-gray-500'}`}
                style={branch===b ? { background: CORAL } : {}}>{branchLabel(b)}</button>
            ))}
          </div>
        )}
        <select value={month} onChange={e => setMonth(e.target.value)} className="border border-gray-200 rounded-lg px-3 py-1.5 text-sm">
          {MONTHS.map(m => <option key={m} value={m}>{m}</option>)}
        </select>
        <select value={year} onChange={e => setYear(Number(e.target.value))} className="border border-gray-200 rounded-lg px-3 py-1.5 text-sm">
          {ALL_YEARS.map(y => <option key={y} value={y}>{y}</option>)}
        </select>
      </div>

      {/* Acciones principales */}
      <div className="flex flex-wrap gap-2 mb-4">
        <input ref={fileRef} type="file" accept=".xlsx,.xls,.csv" onChange={onFile} className="hidden" />
        <button onClick={() => fileRef.current?.click()} disabled={importing}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-white font-semibold disabled:opacity-60"
          style={{ background: CORAL }}>
          <Upload size={18} /> {importing ? 'Importando…' : 'Importar facturas de ARCA'}
        </button>
        <button onClick={() => { setManual(emptyManual); setShowManual(true) }}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl font-semibold border border-gray-200 bg-white text-gray-700">
          <Plus size={18} /> Agregar factura manual
        </button>
        <div className="relative">
          <button onClick={() => setShowExport(v => !v)}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl font-semibold border border-gray-200 bg-white text-gray-700">
            <FileDown size={18} /> Exportar <ChevronDown size={15} />
          </button>
          {showExport && (
            <div className="absolute z-20 mt-1 w-64 bg-white border border-gray-200 rounded-xl shadow-lg p-1 text-sm">
              {[
                ['mensual', 'Compras del mes'],
                ['pendientes', 'Pendientes de recibir'],
                ['manuales', 'Cargadas manualmente'],
                ['iva', 'Resumen de IVA'],
              ].map(([v, label]) => (
                <div key={v} className="flex items-center justify-between px-2 py-1.5 hover:bg-gray-50 rounded-lg">
                  <span>{label}</span>
                  <span className="flex gap-1">
                    <button onClick={() => exportFile('xlsx', v)} title="Excel" className="p-1 text-green-700 hover:bg-green-50 rounded"><FileSpreadsheet size={16} /></button>
                    <button onClick={() => exportFile('pdf', v)} title="PDF" className="p-1 text-red-600 hover:bg-red-50 rounded"><Download size={16} /></button>
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Totales del mes */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
        <Stat label="Comprobantes" value={String(iva?.comprobantes ?? 0)} />
        <Stat label="Total compras" value={F(iva?.compras_total)} />
        <Stat label="IVA crédito (est.)" value={F(iva?.credito_estimado)} accent />
        <Stat label="Pendientes de recibir" value={String(iva?.pendientes_recibir ?? 0)}
          warn={(iva?.pendientes_recibir ?? 0) > 0} />
      </div>

      {/* Filtros */}
      <div className="flex flex-wrap items-center gap-2 mb-3">
        {([['todas','Todas'],['recibido','Recibido'],['pendiente','Pendiente']] as const).map(([v,l]) => (
          <button key={v} onClick={() => setEstado(v)}
            className={`px-3 py-1.5 rounded-full text-sm font-medium border ${estado===v ? 'text-white border-transparent' : 'bg-white text-gray-600 border-gray-200'}`}
            style={estado===v ? { background: NAVY } : {}}>{l}</button>
        ))}
        <span className="w-px h-5 bg-gray-200 mx-1" />
        {([['todas','Origen: todas'],['arca','De ARCA'],['manual','Manuales']] as const).map(([v,l]) => (
          <button key={v} onClick={() => setOrigen(v)}
            className={`px-3 py-1.5 rounded-full text-sm font-medium border ${origen===v ? 'text-white border-transparent' : 'bg-white text-gray-600 border-gray-200'}`}
            style={origen===v ? { background: CORAL } : {}}>{l}</button>
        ))}
        <div className="relative ml-auto">
          <Search size={15} className="absolute left-2.5 top-2.5 text-gray-400" />
          <input value={q} onChange={e => setQ(e.target.value)} onKeyDown={e => e.key==='Enter' && load()}
            placeholder="Buscar nombre, CUIT o Nº…"
            className="pl-8 pr-3 py-1.5 border border-gray-200 rounded-lg text-sm w-56" />
        </div>
      </div>

      {/* Listado agrupado por proveedor */}
      {loading ? (
        <p className="text-center py-10 text-gray-400">Cargando…</p>
      ) : groups.length === 0 ? (
        <div className="text-center py-12 text-gray-400 border border-dashed border-gray-200 rounded-2xl">
          No hay comprobantes para {month} {year}. Importá el archivo de ARCA o cargá uno manual.
        </div>
      ) : (
        <div className="space-y-2">
          {groups.map(g => {
            const gid = Number(g.id ?? -1)
            const isOpen = open.has(gid)
            return (
              <div key={String(g.id ?? g.name)} className="border border-gray-200 rounded-xl overflow-hidden bg-white">
                <button onClick={() => toggleOpen(gid)} className="w-full flex items-center gap-3 px-4 py-3 hover:bg-gray-50 text-left">
                  {isOpen ? <ChevronDown size={18} className="text-gray-400" /> : <ChevronRight size={18} className="text-gray-400" />}
                  <div className="min-w-0 flex-1">
                    <div className="font-semibold truncate" style={{ color: NAVY }}>{g.name}</div>
                    <div className="text-xs text-gray-400">{g.cuit || 'sin CUIT'} · {g.items.length} comprob.</div>
                  </div>
                  <div className="text-right">
                    <div className="font-bold">{F(g.total)}</div>
                    <div className="text-xs text-gray-400">IVA {F(g.iva)}</div>
                  </div>
                  {g.pend > 0 && (
                    <span className="ml-2 text-xs font-semibold px-2 py-0.5 rounded-full bg-amber-100 text-amber-700">
                      {g.pend} s/recibir
                    </span>
                  )}
                </button>
                {isOpen && (
                  <div className="border-t border-gray-100 divide-y divide-gray-50">
                    {g.items.map(p => (
                      <PurchaseRow key={p.id} p={p} onRecibido={setRecibido} onAttach={attach}
                        onView={viewAdjunto} onDelete={del} />
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}

      {/* Panel de IVA */}
      <IvaPanel iva={iva} year={year} month={month} branch={branch}
        open={showIva} setOpen={setShowIva} onSaved={load} />

      {/* Resultado de importación */}
      {importRes && (
        <Modal onClose={() => setImportRes(null)} title="Importación de ARCA">
          {importRes.error ? (
            <p className="text-red-600 text-sm">{importRes.error}</p>
          ) : (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2 text-sm">
                <Badge n={importRes.importados} label="Importados nuevos" color="#16a34a" />
                <Badge n={importRes.duplicados} label="Ya existían" color="#6b7280" />
                <Badge n={importRes.vinculados} label="Vinculados a manual" color="#2563eb" />
                <Badge n={importRes.errores} label="Con errores" color="#dc2626" />
              </div>
              <p className="text-xs text-gray-500">{importRes.proveedores} proveedores · {importRes.total_filas} filas leídas · sucursal {branchLabel(branch)}</p>
              {importRes.detalle_errores?.length > 0 && (
                <div className="bg-red-50 rounded-lg p-2 text-xs text-red-700 max-h-32 overflow-auto">
                  {importRes.detalle_errores.map((e: string, i: number) => <div key={i}>{e}</div>)}
                </div>
              )}
            </div>
          )}
          <button onClick={() => setImportRes(null)} className="mt-4 w-full py-2.5 rounded-xl text-white font-semibold" style={{ background: NAVY }}>Listo</button>
        </Modal>
      )}

      {/* Carga manual */}
      {showManual && (
        <Modal onClose={() => setShowManual(false)} title="Cargar comprobante manual">
          <ManualForm manual={manual} setManual={setManual} saving={savingManual} onSave={saveManual} />
        </Modal>
      )}
    </div>
  )
}

/* ── Subcomponentes ──────────────────────────────────────────────── */
function Stat({ label, value, accent, warn }: { label: string; value: string; accent?: boolean; warn?: boolean }) {
  return (
    <div className="rounded-xl border border-gray-200 bg-white p-3">
      <div className="text-xs text-gray-400">{label}</div>
      <div className="text-lg font-bold" style={{ color: warn ? '#b45309' : accent ? CORAL : NAVY }}>{value}</div>
    </div>
  )
}

function Badge({ n, label, color }: { n: number; label: string; color: string }) {
  return (
    <div className="rounded-lg border border-gray-100 p-2">
      <div className="text-xl font-bold" style={{ color }}>{n}</div>
      <div className="text-xs text-gray-500">{label}</div>
    </div>
  )
}

function fdate(s: string | null) {
  if (!s) return '—'
  const [y, m, d] = s.split('-'); return d ? `${d}/${m}/${y.slice(2)}` : s
}

function PurchaseRow({ p, onRecibido, onAttach, onView, onDelete }: {
  p: Purchase
  onRecibido: (p: Purchase, v: boolean) => void
  onAttach: (p: Purchase, f: File) => void
  onView: (p: Purchase) => void
  onDelete: (p: Purchase) => void
}) {
  const ref = useRef<HTMLInputElement>(null)
  return (
    <div className="flex items-center gap-3 px-4 py-2.5 text-sm">
      <label className="flex items-center cursor-pointer" title="Comprobante recibido">
        <input type="checkbox" checked={p.recibido} onChange={e => onRecibido(p, e.target.checked)}
          className="w-4 h-4 accent-[#16a34a]" />
      </label>
      <div className="w-14 text-gray-500">{fdate(p.purchase_date)}</div>
      <div className="min-w-0 flex-1">
        <div className="truncate">
          {p.comprobante_tipo || p.flag || '—'}
          {(p.punto_venta || p.invoice_number) && (
            <span className="text-gray-400"> · {p.punto_venta ? p.punto_venta + '-' : ''}{p.invoice_number || ''}</span>
          )}
        </div>
        <div className="text-xs text-gray-400 flex items-center gap-1.5">
          <span className={`px-1.5 rounded ${p.origen==='arca' ? 'bg-orange-50 text-orange-600' : 'bg-gray-100 text-gray-500'}`}>
            {p.origen === 'arca' ? 'ARCA' : 'Manual'}
          </span>
          {p.arca_matched && <span className="text-blue-500">vinculada</span>}
          {p.iva_condicion === 'pendiente' && <span className="text-amber-600">IVA a verificar</span>}
          {!p.iva_computable && <span className="text-gray-500">no computable</span>}
        </div>
      </div>
      <div className="text-right w-24">
        <div className={`font-semibold ${p.total_amount < 0 ? 'text-red-600' : ''}`}>{fmt$(p.total_amount)}</div>
        <div className="text-xs text-gray-400">IVA {fmt$(p.iva || 0)}</div>
      </div>
      <input ref={ref} type="file" accept="application/pdf,image/*" className="hidden"
        onChange={e => { const f = e.target.files?.[0]; if (f) onAttach(p, f); e.target.value = '' }} />
      <button onClick={() => p.has_adjunto ? onView(p) : ref.current?.click()}
        title={p.has_adjunto ? 'Ver adjunto' : 'Adjuntar PDF/foto'}
        className={`p-1.5 rounded ${p.has_adjunto ? 'text-green-600 bg-green-50' : 'text-gray-400 hover:bg-gray-100'}`}>
        <Paperclip size={15} />
      </button>
      <button onClick={() => onDelete(p)} className="p-1.5 rounded text-gray-300 hover:text-red-600 hover:bg-red-50">
        <Trash2 size={15} />
      </button>
    </div>
  )
}

function ManualForm({ manual, setManual, saving, onSave }: {
  manual: typeof emptyManual
  setManual: React.Dispatch<React.SetStateAction<typeof emptyManual>>
  saving: boolean
  onSave: () => void
}) {
  const set = (k: keyof typeof emptyManual, v: any) => setManual(m => ({ ...m, [k]: v }))
  const inp = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm outline-none focus:border-[#C8603A]'
  const lbl = 'text-xs font-semibold text-gray-600 block mb-1'
  const onAdj = async (f?: File) => {
    if (!f) return
    try { const { data, nombre } = await fileToAdjunto(f); set('adjunto', data); set('adjunto_nombre', nombre) }
    catch (e: any) { alert(e?.message || e) }
  }
  return (
    <div className="space-y-3">
      <p className="text-xs text-gray-500">Se marca automáticamente como <strong>Carga manual</strong>. Si después aparece en ARCA, se vincula sin duplicar.</p>
      <div className="grid grid-cols-2 gap-3">
        <div><label className={lbl}>Fecha</label><input type="date" className={inp} value={manual.purchase_date} onChange={e => set('purchase_date', e.target.value)} /></div>
        <div><label className={lbl}>Tipo</label>
          <select className={inp} value={manual.comprobante_tipo} onChange={e => set('comprobante_tipo', e.target.value)}>
            {TIPOS.map(t => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
      </div>
      <div><label className={lbl}>Proveedor *</label><input className={inp} value={manual.provider_name} onChange={e => set('provider_name', e.target.value.toUpperCase())} placeholder="Nombre del proveedor" /></div>
      <div className="grid grid-cols-3 gap-3">
        <div><label className={lbl}>CUIT</label><input className={inp} value={manual.cuit} onChange={e => set('cuit', e.target.value)} placeholder="30xxxxxxxx" /></div>
        <div><label className={lbl}>Pto venta</label><input className={inp} value={manual.punto_venta} onChange={e => set('punto_venta', e.target.value)} /></div>
        <div><label className={lbl}>Número</label><input className={inp} value={manual.invoice_number} onChange={e => set('invoice_number', e.target.value)} /></div>
      </div>
      <div className="grid grid-cols-3 gap-3">
        <div><label className={lbl}>Neto</label><input className={inp} inputMode="decimal" value={manual.neto_gravado} onChange={e => set('neto_gravado', e.target.value)} /></div>
        <div><label className={lbl}>IVA</label><input className={inp} inputMode="decimal" value={manual.iva} onChange={e => set('iva', e.target.value)} /></div>
        <div><label className={lbl}>Total *</label><input className={inp} inputMode="decimal" value={manual.total_amount} onChange={e => set('total_amount', e.target.value)} /></div>
      </div>
      <div className="flex items-center gap-4">
        <div className="flex-1">
          <label className={lbl}>Condición IVA</label>
          <select className={inp} value={manual.iva_condicion} onChange={e => set('iva_condicion', e.target.value)}>
            <option value="pendiente">Pendiente de verificar</option>
            <option value="validada">Validada</option>
          </select>
        </div>
        <label className="flex items-center gap-2 text-sm mt-5">
          <input type="checkbox" checked={manual.recibido} onChange={e => set('recibido', e.target.checked)} className="w-4 h-4 accent-[#16a34a]" />
          Comprobante recibido
        </label>
      </div>
      <div>
        <label className={lbl}>Adjunto (PDF o foto, opcional)</label>
        <input type="file" accept="application/pdf,image/*" onChange={e => onAdj(e.target.files?.[0])} className="text-sm" />
        {manual.adjunto_nombre && <span className="text-xs text-green-600 ml-2">✓ {manual.adjunto_nombre}</span>}
      </div>
      <button onClick={onSave} disabled={saving} className="w-full py-2.5 rounded-xl text-white font-semibold disabled:opacity-60" style={{ background: CORAL }}>
        {saving ? 'Guardando…' : 'Guardar comprobante'}
      </button>
    </div>
  )
}

function IvaPanel({ iva, year, month, branch, open, setOpen, onSaved }: {
  iva: Iva | null; year: number; month: string; branch: string
  open: boolean; setOpen: (v: boolean) => void; onSaved: () => void
}) {
  const [debito, setDebito] = useState(''); const [ajD, setAjD] = useState('')
  const [ajC, setAjC] = useState(''); const [res, setRes] = useState(''); const [notas, setNotas] = useState('')
  const [saving, setSaving] = useState(false)
  useEffect(() => {
    if (iva) {
      setDebito(String(iva.debito_estimado || '')); setAjD(String(iva.ajuste_debito || ''))
      setAjC(String(iva.ajuste_credito || '')); setRes(iva.resultado_estudio != null ? String(iva.resultado_estudio) : '')
      setNotas(iva.notas || '')
    }
  }, [iva, year, month, branch])
  if (!iva) return null
  const save = async () => {
    setSaving(true)
    try {
      await api.put(`/purchases/iva/${year}/${month}?branch=${branch}`, {
        debito_estimado: parseFloat(debito || '0'),
        ajuste_debito: parseFloat(ajD || '0'),
        ajuste_credito: parseFloat(ajC || '0'),
        resultado_estudio: res === '' ? null : parseFloat(res),
        notas,
      })
      onSaved()
    } catch (e: any) { alert(e?.message || e) }
    finally { setSaving(false) }
  }
  const diff = (parseFloat(debito || '0') + parseFloat(ajD || '0')) - (iva.credito_estimado + parseFloat(ajC || '0'))
  const inp = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm outline-none focus:border-[#C8603A]'
  return (
    <div className="mt-6 border border-gray-200 rounded-2xl bg-white overflow-hidden">
      <button onClick={() => setOpen(!open)} className="w-full flex items-center gap-2 px-4 py-3 hover:bg-gray-50">
        <Calculator size={18} style={{ color: CORAL }} />
        <span className="font-semibold" style={{ color: NAVY }}>Resumen de IVA — {month} {year}</span>
        <span className="ml-auto text-sm font-bold" style={{ color: diff >= 0 ? '#b45309' : '#16a34a' }}>{fmt$(diff)}</span>
        {open ? <ChevronDown size={18} className="text-gray-400" /> : <ChevronRight size={18} className="text-gray-400" />}
      </button>
      {open && (
        <div className="px-4 pb-4">
          <div className="flex items-start gap-2 bg-amber-50 border border-amber-200 rounded-lg p-2.5 text-xs text-amber-800 mb-3">
            <AlertTriangle size={15} className="mt-0.5 shrink-0" />
            <span><strong>Estimación interna — no es una declaración jurada.</strong> La liquidación oficial la realiza el estudio contable.</span>
          </div>
          <div className="grid md:grid-cols-2 gap-x-6 gap-y-3">
            <div className="space-y-2">
              <Row label="Crédito fiscal estimado (compras)" value={fmt$(iva.credito_estimado)} strong />
              <Row label="Crédito NO computable" value={fmt$(iva.credito_no_computable)} />
              <Row label="Compras netas" value={fmt$(iva.compras_neto)} />
              <Row label="Comprobantes pendientes de verificar" value={String(iva.pendientes_verificacion)} />
              <Row label="Pendientes de recibir" value={String(iva.pendientes_recibir)} />
            </div>
            <div className="space-y-2">
              <div><label className="text-xs font-semibold text-gray-600">Débito fiscal estimado (ventas)</label><input className={inp} inputMode="decimal" value={debito} onChange={e => setDebito(e.target.value)} /></div>
              <div className="grid grid-cols-2 gap-2">
                <div><label className="text-xs font-semibold text-gray-600">Ajuste débito</label><input className={inp} inputMode="decimal" value={ajD} onChange={e => setAjD(e.target.value)} /></div>
                <div><label className="text-xs font-semibold text-gray-600">Ajuste crédito</label><input className={inp} inputMode="decimal" value={ajC} onChange={e => setAjC(e.target.value)} /></div>
              </div>
              <div className="flex items-center justify-between bg-gray-50 rounded-lg px-3 py-2">
                <span className="text-sm font-semibold" style={{ color: NAVY }}>Diferencia preliminar</span>
                <span className="font-bold" style={{ color: diff >= 0 ? '#b45309' : '#16a34a' }}>{fmt$(diff)}</span>
              </div>
              <div><label className="text-xs font-semibold text-gray-600">Resultado final informado por el estudio</label><input className={inp} inputMode="decimal" value={res} onChange={e => setRes(e.target.value)} placeholder="opcional" /></div>
            </div>
          </div>
          <div className="mt-3"><label className="text-xs font-semibold text-gray-600">Notas</label>
            <textarea className={inp} rows={2} value={notas} onChange={e => setNotas(e.target.value)} /></div>
          <button onClick={save} disabled={saving} className="mt-3 inline-flex items-center gap-2 px-4 py-2 rounded-xl text-white font-semibold disabled:opacity-60" style={{ background: NAVY }}>
            <Check size={16} /> {saving ? 'Guardando…' : 'Guardar resumen'}
          </button>
        </div>
      )}
    </div>
  )
}

function Row({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div className="flex items-center justify-between text-sm">
      <span className="text-gray-500">{label}</span>
      <span className={strong ? 'font-bold' : 'font-medium'} style={strong ? { color: CORAL } : {}}>{value}</span>
    </div>
  )
}

function Modal({ title, children, onClose }: { title: string; children: React.ReactNode; onClose: () => void }) {
  return (
    <div className="fixed inset-0 z-40 bg-black/40 flex items-start justify-center p-4 overflow-auto" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-lg mt-10 p-5" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-bold text-lg" style={{ color: NAVY }}>{title}</h3>
          <button onClick={onClose} className="p-1 text-gray-400 hover:text-gray-700"><X size={20} /></button>
        </div>
        {children}
      </div>
    </div>
  )
}

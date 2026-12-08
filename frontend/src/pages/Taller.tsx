import { useEffect, useState } from 'react'
import { api } from '../api'
import { useBranch, branchLabel } from '../context/BranchContext'
import {
  Hammer, RefreshCw, Search, X, Plus, Trash2, Pencil, AlertTriangle, Image as ImageIcon,
  CalendarDays, Settings, ChevronLeft, ChevronRight, PackageCheck, Upload, Check, Boxes, Wrench, FileText,
  DollarSign, Tags, FileDown,
} from 'lucide-react'
import { ProductosTab, MaterialesTab, HerrajesTab, CostosPanel } from './TallerCostos'

const CORAL = '#C8603A'
const NAVY = '#070614'
const API = ((import.meta as any).env?.VITE_API_URL ?? '') as string
const tok = () => localStorage.getItem('erp_token') || ''

// ── Estados y alertas ──────────────────────────────────────────────
const EST: Record<string, { l: string; c: string; bg: string }> = {
  pendiente:         { l: 'Pendiente',       c: '#92700A', bg: '#FEF9C3' },
  en_produccion:     { l: 'En producción',   c: '#1E40AF', bg: '#DBEAFE' },
  entregado_parcial: { l: 'Entrega parcial', c: '#9A3412', bg: '#FFEDD5' },
  entregado:         { l: 'Entregado',       c: '#166534', bg: '#DCFCE7' },
  cancelado:         { l: 'Cancelado',       c: '#4B5563', bg: '#F3F4F6' },
}
const ALERTA: Record<string, { l: string; c: string; bg: string; dot: string }> = {
  normal:    { l: 'En fecha',  c: '#4B5563', bg: '#F3F4F6', dot: '#9CA3AF' },
  rojo:      { l: 'Por vencer', c: '#B91C1C', bg: '#FEE2E2', dot: '#DC2626' },
  vencido:   { l: 'VENCIDO',   c: '#fff',    bg: '#991B1B', dot: '#7F1D1D' },
  entregado: { l: 'Entregado', c: '#166534', bg: '#DCFCE7', dot: '#16A34A' },
  cancelado: { l: 'Cancelado', c: '#4B5563', bg: '#F3F4F6', dot: '#9CA3AF' },
}
const DOW = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']
const ESTADOS_FILTRO: [string, string][] = [
  ['todos', 'Todos'], ['activos', 'Activos'], ['pendiente', 'Pendientes'], ['en_produccion', 'En producción'],
  ['entregado_parcial', 'Parciales'], ['entregado', 'Entregados'], ['cancelado', 'Cancelados'],
]

interface Costos { producto: string; codigo: string; costo_unitario: number; precio_unitario: number; costo_total: number; venta_total: number; ganancia: number; m2_total: number; horas_total: number; fecha_estimada: string }
interface PedItem {
  id: number; producto_id: number | null; producto: string; es_personalizado: boolean
  descripcion: string; cantidad: number; cantidad_entregada: number; cantidad_pendiente: number
}
interface Ped {
  id: number; numero: string; branch: string; producto: string; es_personalizado: boolean; costos?: Costos | null
  cantidad: number; cantidad_entregada: number; cantidad_pendiente: number; items_count?: number; items?: PedItem[]
  aclaraciones: string; fecha_entrega: string; estado: string
  created_at: string; alerta: string; dias_habiles: number | null; imagenes_count: number
  imagenes?: { id: number; filename: string; content_type: string }[]
}
interface Dash { total: number; pendientes: number; en_rojo: number; vencidos: number; entregados: number }

const badge = (m?: { l: string; c: string; bg: string }) => m
  ? <span className="inline-block px-2 py-0.5 rounded-full text-[11px] font-bold" style={{ color: m.c, background: m.bg }}>{m.l}</span> : null
const money = (n: number | null | undefined) => n == null ? '—' : '$' + Math.round(n).toLocaleString('es-AR')
const ddmm = (f: string) => !f ? '—' : f.split(' ')[0].split('-').reverse().slice(0, 2).join('/')
const fmtDate = (f: string) => !f ? '—' : f.split(' ')[0].split('-').reverse().join('/')

// Abre un PDF generado por el backend (usa el helper del cliente API)
const openPdf = (path: string) => api.openPdf(path).catch((e: any) => alert(e?.message || 'Error al generar el PDF'))

// ── Imagen con token (blob) ────────────────────────────────────────
function AuthImg({ id, className, onClick }: { id: number; className?: string; onClick?: () => void }) {
  const [url, setUrl] = useState('')
  useEffect(() => {
    let active = true; let obj = ''
    fetch(`${API}/taller/imagenes/${id}`, { headers: { Authorization: `Bearer ${tok()}` } })
      .then(r => r.ok ? r.blob() : Promise.reject()).then(b => { if (active) { obj = URL.createObjectURL(b); setUrl(obj) } })
      .catch(() => {})
    return () => { active = false; if (obj) URL.revokeObjectURL(obj) }
  }, [id])
  return url
    ? <img src={url} className={className} onClick={onClick} alt="" />
    : <div className={className} style={{ background: '#f3f4f6', display: 'flex', alignItems: 'center', justifyContent: 'center' }}><ImageIcon size={18} className="text-gray-300" /></div>
}

async function uploadImg(pid: number, file: File) {
  const fd = new FormData(); fd.append('file', file)
  const r = await fetch(`${API}/taller/pedidos/${pid}/imagenes`, { method: 'POST', headers: { Authorization: `Bearer ${tok()}` }, body: fd })
  if (!r.ok) { const e = await r.json().catch(() => ({})); throw new Error((e as any).detail || 'No se pudo subir la imagen') }
  return r.json()
}

export default function Taller() {
  const [tab, setTab] = useState<'pedidos' | 'calendario' | 'compra' | 'productos' | 'materiales' | 'herrajes' | 'listas' | 'config'>('pedidos')
  const [dash, setDash] = useState<Dash | null>(null)
  const [proximas, setProximas] = useState<Ped[]>([])
  const [peds, setPeds] = useState<Ped[]>([])
  const [filter, setFilter] = useState('activos')
  const [q, setQ] = useState('')
  const [loading, setLoading] = useState(false)
  const [sel, setSel] = useState<number | null>(null)
  const [nuevo, setNuevo] = useState(false)
  const [canEdit, setCanEdit] = useState(true)

  const loadDash = () => { api.get<Dash>('/taller/dashboard').then(setDash).catch(() => {}); api.get<Ped[]>('/taller/proximas-entregas').then(setProximas).catch(() => {}) }
  const loadPeds = () => {
    setLoading(true)
    const p = new URLSearchParams(); if (filter !== 'todos') p.set('estado', filter); if (q.trim()) p.set('q', q.trim())
    api.get<Ped[]>(`/taller/pedidos?${p}`).then(setPeds).catch(() => setPeds([])).finally(() => setLoading(false))
  }
  useEffect(() => { loadDash(); api.get<{ can_edit: boolean }>('/taller/config').then(r => setCanEdit(r.can_edit)).catch(() => {}) }, [])
  useEffect(() => { if (tab === 'pedidos') loadPeds() }, [tab, filter])
  const refresh = () => { loadDash(); if (tab === 'pedidos') loadPeds() }

  return (
    <div className="p-4 sm:p-6 max-w-[1200px] mx-auto">
      <div className="flex items-center gap-3 mb-1">
        <Hammer size={24} style={{ color: CORAL }} />
        <h1 className="text-xl sm:text-2xl font-bold" style={{ color: NAVY }}>Taller</h1>
        <button onClick={refresh} className="ml-auto p-2 rounded-lg hover:bg-gray-100"><RefreshCw size={16} /></button>
        {canEdit && <button onClick={() => setNuevo(true)} className="flex items-center gap-1.5 text-sm font-semibold px-3 py-2 rounded-lg text-white" style={{ background: CORAL }}><Plus size={16} /> Nuevo pedido</button>}
      </div>
      <p className="text-sm text-gray-500 mb-4">Pedidos de fabricación, fotos de referencia y calendario de entregas.</p>

      <div className="flex flex-col md:flex-row gap-5 items-start">
        {/* ── Menú lateral fijo ── */}
        <aside className="w-full md:w-56 shrink-0 md:sticky md:top-4">
          <nav className="flex flex-col gap-4 rounded-2xl border bg-white p-3">
            {([
              ['Pedidos', [['pedidos', 'Pedidos', PackageCheck], ['calendario', 'Calendario', CalendarDays], ['compra', 'Compra de placas', Boxes]]],
              ['Productos', [['productos', 'Costos de productos', DollarSign], ['materiales', 'Materiales', Boxes], ['herrajes', 'Herrajes e insumos', Wrench], ['listas', 'Listas de precios', Tags]]],
            ] as const).map(([titulo, items]) => (
              <div key={titulo}>
                <div className="text-[10px] font-bold uppercase tracking-wider text-gray-400 px-2 mb-1">{titulo}</div>
                <div className="flex flex-col gap-0.5">
                  {items.map(([k, l, Icon]) => {
                    const on = tab === k
                    return (
                      <button key={k} onClick={() => setTab(k as any)}
                        className="flex items-center gap-2 px-2.5 py-2 rounded-lg text-sm font-semibold text-left transition-colors"
                        style={on ? { background: '#FCECE5', color: CORAL } : { color: '#4B5563' }}>
                        <Icon size={16} style={{ color: on ? CORAL : '#9CA3AF' }} /> {l}
                      </button>
                    )
                  })}
                </div>
              </div>
            ))}
            <div className="border-t pt-2">
              <button onClick={() => setTab('config')}
                className="flex items-center gap-2 px-2.5 py-2 rounded-lg text-sm font-semibold text-left w-full"
                style={tab === 'config' ? { background: '#FCECE5', color: CORAL } : { color: '#4B5563' }}>
                <Settings size={16} style={{ color: tab === 'config' ? CORAL : '#9CA3AF' }} /> Configuración
              </button>
            </div>
          </nav>
        </aside>

        {/* ── Contenido ── */}
        <main className="flex-1 min-w-0 w-full">
          {(['pedidos', 'calendario', 'compra'] as const).includes(tab as any) && dash && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
              <Tile label="Pendientes" value={dash.pendientes} />
              <Tile label="Por vencer (3 días)" value={dash.en_rojo} accent={dash.en_rojo ? '#B91C1C' : undefined} />
              <Tile label="Vencidos" value={dash.vencidos} accent={dash.vencidos ? '#991B1B' : undefined} />
              <Tile label="Entregados" value={dash.entregados} />
            </div>
          )}

          {tab === 'pedidos' && proximas.length > 0 && (
            <div className="mb-4 rounded-xl border overflow-hidden" style={{ borderColor: '#FDE68A' }}>
              <div className="px-4 py-2 text-[12px] font-bold uppercase tracking-wide flex items-center gap-2" style={{ background: '#FFFBEB', color: '#92400E' }}>
                <AlertTriangle size={14} /> Próximas entregas
              </div>
              <div className="divide-y">
                {proximas.map(p => (
                  <button key={p.id} onClick={() => setSel(p.id)} className="w-full flex items-center gap-3 px-4 py-2.5 text-left hover:bg-amber-50/40">
                    <span className="w-2 h-2 rounded-full" style={{ background: ALERTA[p.alerta]?.dot }} />
                    <span className="font-mono text-[12px] font-bold">{p.numero}</span>
                    <span className="text-sm flex-1 truncate">{p.producto || '—'}</span>
                    <span className="text-[12px] text-gray-500 whitespace-nowrap">{fmtDate(p.fecha_entrega)}</span>
                    {badge(ALERTA[p.alerta])}
                  </button>
                ))}
              </div>
            </div>
          )}

          {tab === 'pedidos' && (
            <>
              <div className="flex flex-wrap gap-2 mb-3">
                {ESTADOS_FILTRO.map(([k, l]) => (
                  <button key={k} onClick={() => setFilter(k)} className="px-3 py-1.5 rounded-full text-[12px] font-semibold border"
                    style={filter === k ? { background: CORAL, color: '#fff', borderColor: CORAL } : { background: '#fff', color: '#4B5563', borderColor: '#E5E7EB' }}>{l}</button>
                ))}
              </div>
              <div className="relative mb-3 max-w-md">
                <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                <input value={q} onChange={e => setQ(e.target.value)} onKeyDown={e => e.key === 'Enter' && loadPeds()}
                  placeholder="Buscar por N°, producto o descripción…" className="w-full pl-9 pr-3 py-2 border rounded-lg text-sm" />
              </div>
              {loading ? <div className="text-center text-gray-400 py-10">Cargando…</div> : (
                peds.length === 0 ? <div className="text-center text-gray-400 py-10">No hay pedidos.</div> : (
                  <div className="grid sm:grid-cols-2 lg:grid-cols-2 xl:grid-cols-3 gap-3">
                    {peds.map(p => <PedCard key={p.id} p={p} onClick={() => setSel(p.id)} />)}
                  </div>
                )
              )}
            </>
          )}

          {tab === 'calendario' && <Calendario onOpen={setSel} />}
          {tab === 'compra' && <CompraPlacas />}
          {tab === 'productos' && <ProductosTab canEdit={canEdit} />}
          {tab === 'materiales' && <MaterialesTab canEdit={canEdit} />}
          {tab === 'herrajes' && <HerrajesTab canEdit={canEdit} />}
          {tab === 'listas' && <ListasPrecios onExport={openPdf} />}
          {tab === 'config' && <div className="flex flex-col gap-6"><Config canEdit={canEdit} onSaved={refresh} /><CostosPanel canEdit={canEdit} onChange={refresh} /></div>}
        </main>
      </div>

      {sel != null && <DetalleModal id={sel} canEdit={canEdit} onClose={() => setSel(null)} onChanged={refresh} />}
      {nuevo && <PedidoForm onClose={() => setNuevo(false)} onDone={id => { setNuevo(false); refresh(); setSel(id) }} />}
    </div>
  )
}

function ListasPrecios({ onExport }: { onExport: (path: string) => void }) {
  const [rubros, setRubros] = useState<{ rubro: string; productos: number; con_costo: number }[]>([])
  const [soloConPrecio, setSoloConPrecio] = useState(false)
  useEffect(() => {
    api.get<{ por_rubro: any[] }>('/taller/resumen').then(r => setRubros(r.por_rubro || [])).catch(() => setRubros([]))
  }, [])
  const extra = soloConPrecio ? '&solo_con_precio=true' : ''
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-start justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-lg font-bold" style={{ color: NAVY }}>Listas de precios</h2>
          <p className="text-sm text-gray-500">Exportá el catálogo en PDF (A5), completo o por rubro.</p>
        </div>
        <label className="flex items-center gap-2 text-sm text-gray-600 cursor-pointer">
          <input type="checkbox" checked={soloConPrecio} onChange={e => setSoloConPrecio(e.target.checked)} />
          Solo productos con precio
        </label>
      </div>

      <button onClick={() => onExport(`/taller/lista-precios.pdf?all=1${extra}`)}
        className="flex items-center justify-center gap-2 px-4 py-3 rounded-xl text-white font-semibold" style={{ background: CORAL }}>
        <FileDown size={18} /> Exportar lista completa
      </button>

      <div>
        <div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mb-2">Exportar por rubro</div>
        {rubros.length === 0 ? (
          <div className="text-sm text-gray-400 py-6 text-center border rounded-xl">No hay rubros cargados todavía.</div>
        ) : (
          <div className="grid sm:grid-cols-2 gap-2">
            {rubros.map(r => (
              <button key={r.rubro} onClick={() => onExport(`/taller/lista-precios.pdf?rubro=${encodeURIComponent(r.rubro)}${extra}`)}
                className="flex items-center gap-3 px-3 py-2.5 rounded-xl border bg-white hover:bg-gray-50 text-left">
                <Tags size={16} style={{ color: CORAL }} />
                <span className="flex-1 min-w-0">
                  <span className="block text-sm font-semibold truncate">{r.rubro || '(sin rubro)'}</span>
                  <span className="block text-[11px] text-gray-400">{r.productos} productos · {r.con_costo} con costo</span>
                </span>
                <FileDown size={15} className="text-gray-400 shrink-0" />
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

function Tile({ label, value, accent }: { label: string; value: number | string; accent?: string }) {
  return (
    <div className="border rounded-xl p-3 bg-white">
      <div className="text-[11px] uppercase tracking-wide text-gray-400 font-semibold">{label}</div>
      <div className="text-2xl font-bold mt-0.5" style={{ color: accent || NAVY }}>{value}</div>
    </div>
  )
}

function PedCard({ p, onClick }: { p: Ped; onClick: () => void }) {
  const borderC = p.alerta === 'vencido' ? '#991B1B' : p.alerta === 'rojo' ? '#DC2626' : '#E5E7EB'
  return (
    <button onClick={onClick} className="text-left border rounded-xl bg-white overflow-hidden hover:shadow-md transition-shadow" style={{ borderColor: borderC, borderLeftWidth: 4 }}>
      <div className="p-3">
        <div className="flex items-center justify-between gap-2">
          <span className="font-mono text-[12px] font-bold">{p.numero}</span>
          {badge(EST[p.estado])}
        </div>
        <div className="font-semibold mt-1 truncate">{p.producto || 'Pedido'}</div>
        <div className="text-[13px] text-gray-500 line-clamp-2">{(p.items_count ?? 0) > 1 ? `${p.items_count} productos` : 'Pedido de taller'}</div>
        <div className="flex items-center gap-2 mt-2 text-[12px] text-gray-500">
          <span>{p.cantidad} u.</span>
          <span>· {branchLabel(p.branch as any)}</span>
          {p.imagenes_count > 0 && <span className="flex items-center gap-0.5"><ImageIcon size={12} /> {p.imagenes_count}</span>}
        </div>
      </div>
      <div className="px-3 py-2 flex items-center justify-between" style={{ background: ALERTA[p.alerta]?.bg }}>
        <span className="text-[12px] font-semibold" style={{ color: ALERTA[p.alerta]?.c }}>
          Entrega {fmtDate(p.fecha_entrega)}
        </span>
        <span className="text-[11px] font-bold" style={{ color: ALERTA[p.alerta]?.c }}>
          {p.alerta === 'vencido' ? 'VENCIDO' : p.alerta === 'rojo' ? (p.dias_habiles === 0 ? 'Hoy' : `${p.dias_habiles} días háb.`) : ALERTA[p.alerta]?.l}
        </span>
      </div>
    </button>
  )
}

// ════════════════ FORM NUEVO/EDITAR ════════════════
type Linea = { id: number | null; producto_id: number | null; producto: string; prodInput: string; es_personalizado: boolean; cantidad: number; descripcion: string }

function PedidoForm({ ped, onClose, onDone }: { ped?: Ped; onClose: () => void; onDone: (id: number) => void }) {
  const { branch } = useBranch()
  const [f, setF] = useState<any>({
    branch: ped?.branch || branch,
    aclaraciones: ped?.aclaraciones || '',
    fecha_entrega: ped?.fecha_entrega ? ped.fecha_entrega.split(' ')[0] : '',
  })
  const emptyLinea = (): Linea => ({ id: null, producto_id: null, producto: '', prodInput: '', es_personalizado: true, cantidad: 1, descripcion: '' })
  const [lineas, setLineas] = useState<Linea[]>(() =>
    (ped?.items && ped.items.length)
      ? ped.items.map(it => ({ id: it.id, producto_id: it.producto_id ?? null, producto: it.producto, prodInput: '', es_personalizado: it.es_personalizado, cantidad: it.cantidad, descripcion: it.descripcion || '' }))
      : [emptyLinea()])
  const [catal, setCatal] = useState<{ id: number; codigo: string; nombre: string; precio_sugerido: number }[]>([])
  const prodKey = (p: { codigo: string; nombre: string }) => `${p.codigo ? p.codigo + ' — ' : ''}${p.nombre}`
  useEffect(() => {
    api.get<any[]>('/taller/productos').then(cat => {
      setCatal(cat)
      // completar el texto visible de las líneas que vienen del catálogo
      setLineas(ls => ls.map(l => {
        if (l.producto_id) { const m = cat.find(c => c.id === l.producto_id); if (m) return { ...l, prodInput: prodKey(m) } }
        return l.prodInput ? l : { ...l, prodInput: l.producto }
      }))
    }).catch(() => {})
  }, [])

  const setLinea = (i: number, patch: Partial<Linea>) => setLineas(ls => ls.map((l, idx) => idx === i ? { ...l, ...patch } : l))
  const addLinea = () => setLineas(ls => [...ls, emptyLinea()])
  const delLinea = (i: number) => setLineas(ls => ls.length > 1 ? ls.filter((_, idx) => idx !== i) : ls)
  const onProd = (i: number, v: string) => {
    const m = catal.find(c => prodKey(c) === v)
    if (m) setLinea(i, { prodInput: v, producto_id: m.id, producto: m.nombre, es_personalizado: false })
    else setLinea(i, { prodInput: v, producto_id: null, producto: v })
  }
  const [files, setFiles] = useState<File[]>([])
  const [busy, setBusy] = useState(false)
  const set = (k: string, v: any) => setF((p: any) => ({ ...p, [k]: v }))
  const go = async () => {
    const items = lineas.filter(l => l.producto.trim() || l.producto_id)
    if (!items.length) { alert('Agregá al menos un producto.'); return }
    if (!f.fecha_entrega) { alert('Indicá la fecha de entrega.'); return }
    setBusy(true)
    try {
      const body = {
        branch: f.branch, aclaraciones: f.aclaraciones, fecha_entrega: f.fecha_entrega,
        items: items.map(l => ({ id: l.id ?? undefined, producto_id: l.producto_id, producto: l.producto, es_personalizado: l.es_personalizado, cantidad: Math.max(1, Number(l.cantidad) || 1), descripcion: l.descripcion })),
      }
      const saved: Ped = ped
        ? await api.put(`/taller/pedidos/${ped.id}`, body)
        : await api.post('/taller/pedidos', body)
      for (const file of files) { try { await uploadImg(saved.id, file) } catch (e: any) { alert(e?.message) } }
      onDone(saved.id)
    } catch (e: any) { alert(e?.message || 'Error'); setBusy(false) }
  }
  return (
    <Overlay onClose={onClose} narrow>
      <div className="p-5">
        <h3 className="font-bold text-lg mb-3">{ped ? `Editar ${ped.numero}` : 'Nuevo pedido'}</h3>

        <div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mb-1.5">Productos del pedido</div>
        <div className="flex flex-col gap-2 mb-2">
          {lineas.map((l, i) => {
            const chosen = catal.find(c => c.id === l.producto_id)
            return (
              <div key={i} className="border rounded-xl p-2.5">
                <div className="flex gap-2 items-start">
                  <div className="flex-1 min-w-0">
                    <input list="sm-catalogo" value={l.prodInput} onChange={e => onProd(i, e.target.value)}
                      placeholder="Producto del catálogo o personalizado…" className={INP} />
                  </div>
                  <input type="number" min={1} value={l.cantidad} onChange={e => setLinea(i, { cantidad: Number(e.target.value) })}
                    className="w-20 border rounded-lg px-2 py-2 text-sm text-right" title="Cantidad" />
                  <button onClick={() => delLinea(i)} disabled={lineas.length <= 1}
                    className="p-2 text-gray-300 hover:text-red-500 disabled:opacity-30" title="Quitar producto"><Trash2 size={16} /></button>
                </div>
                <input value={l.descripcion} onChange={e => setLinea(i, { descripcion: e.target.value })}
                  placeholder="Detalle / medidas de este producto (opcional)" className={INP + ' mt-2 text-[13px]'} />
                {chosen
                  ? <div className="text-[11px] text-gray-500 mt-1">Catálogo · {'$' + Math.round(chosen.precio_sugerido).toLocaleString('es-AR')} c/u</div>
                  : l.producto.trim() ? <div className="text-[11px] text-amber-600 mt-1">Personalizado (fuera del catálogo)</div> : null}
              </div>
            )
          })}
        </div>
        <datalist id="sm-catalogo">{catal.map(c => <option key={c.id} value={prodKey(c)} />)}</datalist>
        <button onClick={addLinea} className="mb-4 flex items-center gap-1 text-[13px] font-semibold px-3 py-1.5 rounded-lg border hover:bg-amber-50/50" style={{ color: CORAL, borderColor: CORAL }}><Plus size={14} /> Agregar producto</button>

        <div className="grid grid-cols-2 gap-3">
          <Field label="Sucursal">
            <select value={f.branch} onChange={e => set('branch', e.target.value)} className={INP}>
              <option value="luro">Luro</option><option value="independencia">Independencia</option>
            </select>
          </Field>
          <Field label="Fecha de entrega"><input type="date" value={f.fecha_entrega} onChange={e => set('fecha_entrega', e.target.value)} className={INP} /></Field>
          <Field label="Aclaraciones del pedido" full><textarea value={f.aclaraciones} onChange={e => set('aclaraciones', e.target.value)} rows={2} placeholder="Terminación, confirmaciones, etc." className={INP} /></Field>
          <div className="col-span-2">
            <label className="text-[13px] font-semibold text-gray-700 block mb-1.5">Fotos de referencia</label>
            <label className="inline-flex items-center gap-2 text-sm font-semibold px-3 py-2 rounded-lg border cursor-pointer hover:bg-gray-50">
              <Upload size={15} /> Adjuntar foto
              <input type="file" accept="image/*,application/pdf" multiple className="hidden"
                onChange={e => setFiles(prev => [...prev, ...Array.from(e.target.files || [])])} />
            </label>
            {files.length > 0 && (
              <div className="flex flex-wrap gap-2 mt-2">
                {files.map((fl, i) => (
                  <div key={i} className="relative">
                    <img src={URL.createObjectURL(fl)} className="w-16 h-16 object-cover rounded-lg border" alt="" />
                    <button onClick={() => setFiles(files.filter((_, j) => j !== i))} className="absolute -top-1.5 -right-1.5 bg-white border rounded-full p-0.5 shadow"><X size={12} /></button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
        <div className="flex justify-end gap-2 mt-4">
          <BtnGhost onClick={onClose}>Cancelar</BtnGhost>
          <BtnPrimary disabled={busy} onClick={go}>{ped ? 'Guardar' : 'Crear pedido'}</BtnPrimary>
        </div>
      </div>
    </Overlay>
  )
}

// ════════════════ DETALLE ════════════════
function DetalleModal({ id, canEdit, onClose, onChanged }: { id: number; canEdit: boolean; onClose: () => void; onChanged: () => void }) {
  const [p, setP] = useState<Ped | null>(null)
  const [busy, setBusy] = useState(false)
  const [editing, setEditing] = useState(false)
  const [viewImg, setViewImg] = useState<number | null>(null)
  const [entregas, setEntregas] = useState<Record<number, string>>({})
  const load = () => api.get<Ped>(`/taller/pedidos/${id}`).then(p => {
    setP(p)
    setEntregas(Object.fromEntries((p.items || []).map(it => [it.id, String(it.cantidad_entregada)])))
  }).catch(() => {})
  useEffect(() => { load() }, [id])
  if (!p) return <Overlay onClose={onClose}><div className="p-10 text-center text-gray-400">Cargando…</div></Overlay>
  if (editing) return <PedidoForm ped={p} onClose={() => setEditing(false)} onDone={() => { setEditing(false); load(); onChanged() }} />

  const act = async (fn: () => Promise<any>) => { setBusy(true); try { await fn(); await load(); onChanged() } catch (e: any) { alert(e?.message) } finally { setBusy(false) } }
  const addFiles = async (fl: FileList | null) => { if (!fl) return; setBusy(true); try { for (const file of Array.from(fl)) await uploadImg(p.id, file); await load(); onChanged() } catch (e: any) { alert(e?.message) } finally { setBusy(false) } }

  return (
    <Overlay onClose={onClose}>
      <div className="flex items-center justify-between px-5 py-3 border-b sticky top-0 bg-white z-10">
        <div className="flex items-center gap-3"><span className="font-mono font-bold">{p.numero}</span>{badge(EST[p.estado])}{p.alerta === 'vencido' && badge(ALERTA.vencido)}{p.alerta === 'rojo' && badge(ALERTA.rojo)}</div>
        <button onClick={onClose} className="p-1.5 rounded hover:bg-gray-100"><X size={18} /></button>
      </div>
      <div className="p-5 grid md:grid-cols-2 gap-5">
        <div>
          <div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mb-2">Pedido</div>
          <Row k="Sucursal" v={branchLabel(p.branch as any)} />
          <Row k="Fecha de entrega" v={fmtDate(p.fecha_entrega)} />
          <Row k="Creado" v={fmtDate(p.created_at)} />
          <Row k="Total" v={`${p.cantidad} u. · entregadas ${p.cantidad_entregada}`} />
        </div>
        <div>
          <div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mb-2">Productos ({p.items_count ?? (p.items || []).length}) · entrega parcial</div>
          <div className="flex flex-col gap-2">
            {(p.items || []).map(it => {
              const canDeliver = canEdit && p.estado !== 'cancelado'
              return (
                <div key={it.id} className="border rounded-lg px-3 py-2">
                  <div className="flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="text-[13px] font-semibold truncate">{it.producto || '—'}{it.es_personalizado && <span className="ml-1 text-[10px] text-amber-600">(pers.)</span>}</div>
                      {it.descripcion && <div className="text-[11px] text-gray-500 truncate">{it.descripcion}</div>}
                    </div>
                    <span className="text-[12px] whitespace-nowrap text-gray-500">{it.cantidad_entregada}/{it.cantidad} u.</span>
                  </div>
                  {canDeliver && (
                    <div className="flex items-center gap-1.5 mt-1.5">
                      <span className="text-[11px] text-gray-400">Entregadas</span>
                      <input type="number" min={0} max={it.cantidad} value={entregas[it.id] ?? ''} onChange={e => setEntregas(s => ({ ...s, [it.id]: e.target.value }))}
                        className="w-16 border rounded-lg px-2 py-1 text-[13px]" />
                      <button onClick={() => act(() => api.post(`/taller/pedidos/${p.id}/entrega`, { item_id: it.id, cantidad_entregada: Number(entregas[it.id] ?? 0) }))}
                        className="text-[12px] font-semibold px-2 py-1 rounded-lg border hover:bg-gray-50 flex items-center gap-1"><Check size={13} /> Registrar</button>
                      {it.cantidad_entregada < it.cantidad && <button onClick={() => act(() => api.post(`/taller/pedidos/${p.id}/entrega`, { item_id: it.id, cantidad_entregada: it.cantidad }))}
                        className="text-[11px] text-gray-400 hover:text-gray-700">todo</button>}
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </div>
        {p.aclaraciones ? (
          <div className="md:col-span-2">
            <div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mb-1">Aclaraciones</div>
            <div className="text-[13px] whitespace-pre-wrap">{p.aclaraciones}</div>
          </div>
        ) : null}
        {p.costos && (
          <div className="md:col-span-2 rounded-lg border p-3" style={{ background: '#FBF7F2', borderColor: '#EADFD3' }}>
            <div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mb-2">Costos del pedido ({p.costos.producto})</div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-y-1 gap-x-4 text-[13px]">
              <div><span className="text-gray-400">Costo u.</span> <b>{money(p.costos.costo_unitario)}</b></div>
              <div><span className="text-gray-400">Precio u.</span> <b style={{ color: CORAL }}>{money(p.costos.precio_unitario)}</b></div>
              <div><span className="text-gray-400">Costo total</span> <b>{money(p.costos.costo_total)}</b></div>
              <div><span className="text-gray-400">Venta total</span> <b>{money(p.costos.venta_total)}</b></div>
              <div><span className="text-gray-400">Ganancia</span> <b style={{ color: '#166534' }}>{money(p.costos.ganancia)}</b></div>
              <div><span className="text-gray-400">m² placa</span> <b>{p.costos.m2_total}</b></div>
              <div><span className="text-gray-400">Horas</span> <b>{p.costos.horas_total}</b></div>
              <div><span className="text-gray-400">Fecha estimada</span> <b>{fmtDate(p.costos.fecha_estimada)}</b></div>
            </div>
          </div>
        )}
        <div className="md:col-span-2">
          <div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mb-2">Fotos de referencia</div>
          <div className="flex flex-wrap gap-2">
            {(p.imagenes || []).map(im => (
              <div key={im.id} className="relative">
                <AuthImg id={im.id} className="w-20 h-20 object-cover rounded-lg border cursor-pointer" onClick={() => setViewImg(im.id)} />
                {canEdit && <button onClick={() => act(() => api.delete(`/taller/imagenes/${im.id}`))} className="absolute -top-1.5 -right-1.5 bg-white border rounded-full p-0.5 shadow"><X size={12} /></button>}
              </div>
            ))}
            {canEdit && (
              <label className="w-20 h-20 rounded-lg border-2 border-dashed flex flex-col items-center justify-center cursor-pointer text-gray-400 hover:border-gray-400">
                <Upload size={16} /><span className="text-[10px] mt-1">Agregar</span>
                <input type="file" accept="image/*,application/pdf" multiple className="hidden" onChange={e => addFiles(e.target.files)} />
              </label>
            )}
            {!(p.imagenes || []).length && !canEdit && <span className="text-[13px] text-gray-400">Sin fotos.</span>}
          </div>
        </div>
        <div className="md:col-span-2 border-t pt-3">
          <div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mb-2">Documentos (A5)</div>
          <div className="flex flex-wrap gap-2">
            <BtnGhost onClick={() => openPdf(`/taller/pedidos/${p.id}/remito.pdf`)}><FileText size={14} /> Remito de entrega</BtnGhost>
            <BtnGhost onClick={() => openPdf(`/taller/pedidos/${p.id}/orden.pdf`)}><FileText size={14} /> Orden de producción</BtnGhost>
          </div>
        </div>
      </div>
      {canEdit && p.estado !== 'cancelado' && p.estado !== 'entregado' && (
        <div className="px-5 py-3 border-t flex flex-wrap gap-2 items-center justify-end sticky bottom-0 bg-white">
          <span className="text-[12px] text-gray-400 mr-auto">La entrega parcial se registra en cada producto ↑</span>
          <BtnGhost onClick={() => act(() => api.post(`/taller/pedidos/${p.id}/entrega`, { estado: 'cancelado' }))}>Cancelar pedido</BtnGhost>
          <BtnGhost onClick={() => setEditing(true)}><Pencil size={14} /> Editar</BtnGhost>
          <BtnPrimary disabled={busy} onClick={() => act(() => api.post(`/taller/pedidos/${p.id}/entrega`, { estado: 'entregado' }))}><PackageCheck size={14} /> Marcar entregado</BtnPrimary>
        </div>
      )}
      {canEdit && (p.estado === 'cancelado' || p.estado === 'entregado') && (
        <div className="px-5 py-3 border-t flex gap-2 justify-end sticky bottom-0 bg-white">
          <BtnGhost onClick={() => setEditing(true)}><Pencil size={14} /> Editar</BtnGhost>
          <BtnDanger onClick={() => { if (confirm('¿Borrar este pedido?')) act(() => api.delete(`/taller/pedidos/${p.id}`).then(onClose)) }}><Trash2 size={14} /> Borrar</BtnDanger>
        </div>
      )}
      {viewImg != null && (
        <div className="fixed inset-0 z-[60] bg-black/80 flex items-center justify-center p-4" onClick={() => setViewImg(null)}>
          <AuthImg id={viewImg} className="max-w-full max-h-full object-contain rounded-lg" />
        </div>
      )}
    </Overlay>
  )
}

// ════════════════ CALENDARIO ════════════════
function Calendario({ onOpen }: { onOpen: (id: number) => void }) {
  const [cursor, setCursor] = useState(() => { const d = new Date(); return { y: d.getFullYear(), m: d.getMonth() + 1 } })
  const [peds, setPeds] = useState<Ped[]>([])
  const monthStr = `${cursor.y}-${String(cursor.m).padStart(2, '0')}`
  useEffect(() => { api.get<{ pedidos: Ped[] }>(`/taller/calendario?month=${monthStr}`).then(r => setPeds(r.pedidos)).catch(() => setPeds([])) }, [monthStr])

  const byDay: Record<number, Ped[]> = {}
  peds.forEach(p => { const day = Number((p.fecha_entrega.split(' ')[0] || '').split('-')[2]); if (day) (byDay[day] ||= []).push(p) })
  const first = new Date(cursor.y, cursor.m - 1, 1)
  const startDow = (first.getDay() + 6) % 7   // lunes=0
  const days = new Date(cursor.y, cursor.m, 0).getDate()
  const cells: (number | null)[] = [...Array(startDow).fill(null), ...Array.from({ length: days }, (_, i) => i + 1)]
  const monthName = first.toLocaleDateString('es-AR', { month: 'long', year: 'numeric' })
  const move = (d: number) => setCursor(c => { let m = c.m + d, y = c.y; if (m < 1) { m = 12; y-- } if (m > 12) { m = 1; y++ } return { y, m } })

  return (
    <div>
      <div className="flex items-center justify-between mb-3">
        <button onClick={() => move(-1)} className="p-2 rounded-lg hover:bg-gray-100"><ChevronLeft size={18} /></button>
        <h3 className="font-bold capitalize">{monthName}</h3>
        <button onClick={() => move(1)} className="p-2 rounded-lg hover:bg-gray-100"><ChevronRight size={18} /></button>
      </div>
      <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-bold text-gray-400 mb-1">
        {DOW.map(d => <div key={d}>{d}</div>)}
      </div>
      <div className="grid grid-cols-7 gap-1">
        {cells.map((day, i) => (
          <div key={i} className="min-h-[76px] border rounded-lg p-1" style={{ background: day ? '#fff' : 'transparent', borderColor: day ? '#F0EEEA' : 'transparent' }}>
            {day && <div className="text-[11px] text-gray-400 font-semibold mb-0.5">{day}</div>}
            <div className="flex flex-col gap-0.5">
              {(byDay[day || -1] || []).map(p => (
                <button key={p.id} onClick={() => onOpen(p.id)} className="text-left rounded px-1 py-0.5 text-[10px] font-semibold truncate"
                  style={{ background: ALERTA[p.alerta]?.bg, color: ALERTA[p.alerta]?.c }} title={`${p.numero} · ${p.producto}`}>
                  {p.numero.replace('PED-', '#')} {p.producto || ''}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
      <div className="flex flex-wrap gap-3 mt-3 text-[11px] text-gray-500">
        <Leg c={ALERTA.rojo.bg} t="Por vencer (≤3 días háb.)" /><Leg c={ALERTA.vencido.bg} t="Vencido" />
        <Leg c={ALERTA.entregado.bg} t="Entregado" /><Leg c={ALERTA.normal.bg} t="En fecha" />
      </div>
    </div>
  )
}
const Leg = ({ c, t }: { c: string; t: string }) => <span className="flex items-center gap-1"><span className="w-3 h-3 rounded" style={{ background: c }} /> {t}</span>

// ════════════════ COMPRA DE PLACAS ════════════════
function CompraPlacas() {
  const [data, setData] = useState<{ items: any[]; total_costo: number } | null>(null)
  useEffect(() => { api.get<any>('/taller/compra-placas').then(setData).catch(() => setData({ items: [], total_costo: 0 })) }, [])
  if (!data) return <div className="text-center text-gray-400 py-10">Cargando…</div>
  return (
    <div>
      <p className="text-sm text-gray-500 mb-3">Placas a comprar según los m² de los pedidos <b>no entregados</b> ligados a un producto del catálogo.</p>
      {data.items.length === 0 ? <div className="text-center text-gray-400 py-10">No hay material pendiente de compra.</div> : (
        <div className="overflow-x-auto border rounded-xl">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-gray-500 text-[11px] uppercase"><tr>{['Material', 'm² necesarios', 'm²/placa', 'Placas a comprar', 'Costo estimado'].map(h => <th key={h} className="text-left px-3 py-2 font-semibold">{h}</th>)}</tr></thead>
            <tbody>
              {data.items.map((r, i) => (
                <tr key={i} className="border-t">
                  <td className="px-3 py-2">{r.material}</td>
                  <td className="px-3 py-2">{r.m2_necesarios}</td>
                  <td className="px-3 py-2 text-gray-500">{r.m2_placa}</td>
                  <td className="px-3 py-2 font-bold">{r.placas_a_comprar}</td>
                  <td className="px-3 py-2 font-semibold">{money(r.costo_estimado)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot><tr className="border-t bg-gray-50"><td colSpan={4} className="px-3 py-2 text-right font-semibold">Total estimado</td><td className="px-3 py-2 font-bold" style={{ color: CORAL }}>{money(data.total_costo)}</td></tr></tfoot>
          </table>
        </div>
      )}
    </div>
  )
}

// ════════════════ CONFIG ════════════════
function Config({ canEdit, onSaved }: { canEdit: boolean; onSaved: () => void }) {
  const [cfg, setCfg] = useState<any>(null)
  const [feriado, setFeriado] = useState('')
  const [saved, setSaved] = useState(false)
  useEffect(() => { api.get<any>('/taller/config').then(r => setCfg(r.data)).catch(() => {}) }, [])
  if (!cfg) return <div className="text-center text-gray-400 py-10">Cargando…</div>
  const set = (k: string, v: any) => setCfg((c: any) => ({ ...c, [k]: v }))
  const toggleDia = (d: number) => set('dias_laborales', cfg.dias_laborales.includes(d) ? cfg.dias_laborales.filter((x: number) => x !== d) : [...cfg.dias_laborales, d].sort())
  const save = async () => { try { await api.put('/taller/config', { data: cfg }); setSaved(true); onSaved(); setTimeout(() => setSaved(false), 2000) } catch (e: any) { alert(e?.message) } }
  return (
    <div className="max-w-lg flex flex-col gap-4">
      <Field label="Días hábiles de alerta (antes de la entrega)"><input type="number" min={1} max={10} value={cfg.dias_alerta} onChange={e => set('dias_alerta', Number(e.target.value))} disabled={!canEdit} className="w-24 border rounded-lg px-3 py-2 text-sm" /></Field>
      <Field label="Días laborales (para contar los días hábiles)">
        <div className="flex gap-1 flex-wrap">{DOW.map((d, i) => (
          <button key={i} disabled={!canEdit} onClick={() => toggleDia(i)} className="px-3 py-1.5 rounded-lg border text-[13px] font-semibold"
            style={cfg.dias_laborales.includes(i) ? { background: CORAL, color: '#fff', borderColor: CORAL } : { background: '#fff', borderColor: '#E5E7EB' }}>{d}</button>))}</div>
      </Field>
      <Field label="Feriados / días no laborables">
        <div className="flex gap-2 mb-2">
          <input type="date" value={feriado} onChange={e => setFeriado(e.target.value)} disabled={!canEdit} className="border rounded-lg px-3 py-2 text-sm" />
          <BtnGhost onClick={() => { if (feriado && !cfg.feriados.includes(feriado)) { set('feriados', [...cfg.feriados, feriado].sort()); setFeriado('') } }}>Agregar</BtnGhost>
        </div>
        <div className="flex flex-wrap gap-1">{(cfg.feriados || []).map((f: string) => (
          <span key={f} className="inline-flex items-center gap-1 px-2 py-1 rounded-full bg-gray-100 text-[12px]">{fmtDate(f)} {canEdit && <button onClick={() => set('feriados', cfg.feriados.filter((x: string) => x !== f))}><X size={12} /></button>}</span>))}</div>
      </Field>
      {canEdit && <div className="flex items-center gap-3"><BtnPrimary onClick={save}>Guardar</BtnPrimary>{saved && <span className="text-green-600 text-sm flex items-center gap-1"><Check size={15} /> Guardado</span>}</div>}
    </div>
  )
}

// ════════════════ UI helpers ════════════════
const INP = 'w-full border rounded-lg px-3 py-2 text-sm'
function Overlay({ children, onClose, narrow }: { children: React.ReactNode; onClose: () => void; narrow?: boolean }) {
  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-start sm:items-center justify-center p-2 sm:p-6 overflow-y-auto" onClick={onClose}>
      <div className={`bg-white rounded-2xl w-full ${narrow ? 'max-w-lg' : 'max-w-3xl'} my-4 shadow-xl`} onClick={e => e.stopPropagation()}>{children}</div>
    </div>
  )
}
function Field({ label, children, full }: { label: string; children: React.ReactNode; full?: boolean }) {
  return <div className={full ? 'col-span-2' : ''}><label className="text-[13px] font-semibold text-gray-700 block mb-1.5">{label}</label>{children}</div>
}
function Row({ k, v }: { k: string; v: string }) {
  return <div className="flex gap-2 text-[13px] py-0.5"><span className="text-gray-400 w-32 shrink-0">{k}</span><span className="font-medium break-words">{v || '—'}</span></div>
}
const BtnPrimary = ({ children, ...p }: any) => <button {...p} className="flex items-center gap-1.5 text-sm font-semibold px-4 py-2 rounded-lg text-white disabled:opacity-50" style={{ background: CORAL }}>{children}</button>
const BtnGhost = ({ children, ...p }: any) => <button {...p} className="flex items-center gap-1.5 text-sm font-semibold px-4 py-2 rounded-lg border hover:bg-gray-50">{children}</button>
const BtnDanger = ({ children, ...p }: any) => <button {...p} className="flex items-center gap-1.5 text-sm font-semibold px-4 py-2 rounded-lg text-white" style={{ background: '#DC2626' }}>{children}</button>

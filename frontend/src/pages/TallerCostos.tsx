import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { Search, X, Plus, Trash2, Upload, Check, Package, FileText } from 'lucide-react'

const CORAL = '#C8603A'
const API = ((import.meta as any).env?.VITE_API_URL ?? '') as string
const tok = () => localStorage.getItem('erp_token') || ''
const $ = (n: number | null | undefined) => n == null ? '—' : '$' + Math.round(n).toLocaleString('es-AR')
const INP = 'w-full border rounded-lg px-3 py-2 text-sm'

async function openPdf(path: string) {
  try {
    const r = await fetch(`${API}${path}`, { headers: { Authorization: `Bearer ${tok()}` } })
    if (!r.ok) throw new Error('No se pudo generar el PDF')
    const url = URL.createObjectURL(await r.blob())
    window.open(url, '_blank')
    setTimeout(() => URL.revokeObjectURL(url), 60000)
  } catch (e: any) { alert(e?.message || 'Error al generar el PDF') }
}

interface Mat { id: number; nombre: string; codigo_sistema: string; ancho_cm: number | null; alto_cm: number | null; costo_placa: number | null; m2_placa: number | null; costo_m2: number | null; actualizado: string; activo: boolean }
interface Herr { id: number; nombre: string; unidad: string; costo_unitario: number | null; actualizado: string; activo: boolean }
interface Comp { tipo: 'material' | 'herraje'; material_id: number | null; herraje_id: number | null; nombre?: string; unidad?: string; cantidad: number | null; costo_unitario?: number; costo_linea?: number }
interface Params { recargo_pct: number; desperdicio_pct: number; iva_pct: number; valor_hora: number; dias_produccion: number; margen_default: number; desperdicio: number; iva: number }
interface Prod {
  id: number; codigo: string; nombre: string; rubro: string; subrubro: string; medidas: string; descripcion?: string
  horas_mo: number | null; otros_costos: number | null; margen_propio: number | null; precio_lista1: number | null
  costeo_aprobado?: boolean; es_personalizado?: boolean; origen_id?: number | null
  componentes: Comp[]
  costo_material: number; costo_herrajes: number; costo_mano_obra: number; costo_total: number
  margen_aplicado: number; recargo_pct?: number; iva_pct?: number
  precio_sugerido: number; precio_sugerido_iva?: number; estado_costo: string; costo_completo?: boolean
}

// ════════════════ PRODUCTOS ════════════════
export function ProductosTab({ canEdit }: { canEdit: boolean }) {
  const [prods, setProds] = useState<Prod[]>([])
  const [mats, setMats] = useState<Mat[]>([])
  const [herr, setHerr] = useState<Herr[]>([])
  const [params, setParams] = useState<Params | null>(null)
  const [q, setQ] = useState('')
  const [rubro, setRubro] = useState('')
  const [edit, setEdit] = useState<Prod | null>(null)
  const [loading, setLoading] = useState(false)
  const load = () => { setLoading(true); api.get<Prod[]>('/taller/productos').then(setProds).catch(() => setProds([])).finally(() => setLoading(false)) }
  const loadCat = () => {
    api.get<Mat[]>('/taller/materiales').then(setMats).catch(() => {})
    api.get<Herr[]>('/taller/herrajes').then(setHerr).catch(() => {})
    api.get<Params>('/taller/parametros').then(setParams).catch(() => {})
  }
  useEffect(() => { load(); loadCat() }, [])
  const rubros = useMemo(() => Array.from(new Set(prods.map(p => p.rubro).filter(Boolean))).sort(), [prods])
  const filt = prods.filter(p =>
    (!rubro || p.rubro === rubro) &&
    (!q.trim() || (p.nombre + ' ' + p.codigo).toLowerCase().includes(q.toLowerCase())))

  return (
    <div>
      <div className="flex flex-wrap gap-2 mb-3 items-center">
        <div className="relative flex-1 min-w-[200px] max-w-md">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Buscar producto o código…" className="w-full pl-9 pr-3 py-2 border rounded-lg text-sm" />
        </div>
        <select value={rubro} onChange={e => setRubro(e.target.value)} className="border rounded-lg px-3 py-2 text-sm">
          <option value="">Todos los rubros</option>
          {rubros.map(r => <option key={r}>{r}</option>)}
        </select>
        <button onClick={() => openPdf(`/taller/lista-precios.pdf${rubro ? `?rubro=${encodeURIComponent(rubro)}` : ''}`)}
          className="flex items-center gap-1 text-sm font-semibold px-3 py-2 rounded-lg border hover:bg-gray-50"><FileText size={15} /> Lista de precios</button>
        {canEdit && <button onClick={() => setEdit({ id: 0, nombre: '', rubro: '', subrubro: '', codigo: '', medidas: '', componentes: [] } as any)}
          className="flex items-center gap-1 text-sm font-semibold px-3 py-2 rounded-lg text-white" style={{ background: CORAL }}><Plus size={15} /> Nuevo</button>}
      </div>
      <div className="text-[12px] text-gray-500 mb-2">{filt.length} productos</div>
      {loading ? <div className="text-center text-gray-400 py-10">Cargando…</div> : (
        <div className="overflow-x-auto border rounded-xl">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-gray-500 text-[11px] uppercase">
              <tr>{['Código', 'Producto', 'Rubro', 'Costo', 'Precio sug.', 'Lista 1', 'Estado'].map(h =>
                <th key={h} className="text-left px-3 py-2 font-semibold whitespace-nowrap">{h}</th>)}</tr>
            </thead>
            <tbody>
              {filt.map(p => (
                <tr key={p.id} onClick={() => canEdit && setEdit(p)} className={`border-t ${canEdit ? 'hover:bg-amber-50/40 cursor-pointer' : ''}`}>
                  <td className="px-3 py-2 font-mono text-[12px]">{p.codigo || '—'}</td>
                  <td className="px-3 py-2">{p.nombre}</td>
                  <td className="px-3 py-2 text-[12px] text-gray-500">{p.rubro}</td>
                  <td className="px-3 py-2 whitespace-nowrap font-semibold">{$(p.costo_total)}</td>
                  <td className="px-3 py-2 whitespace-nowrap" style={{ color: CORAL }}>{$(p.precio_sugerido)}</td>
                  <td className="px-3 py-2 whitespace-nowrap text-gray-400 text-[12px]">{$(p.precio_lista1)}</td>
                  <td className="px-3 py-2">
                    <span className="px-2 py-0.5 rounded-full text-[11px] font-bold" style={p.estado_costo === 'Con costo'
                      ? { background: '#DCFCE7', color: '#166534' } : { background: '#FEF9C3', color: '#92700A' }}>{p.estado_costo}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {edit && <ProductoForm p={edit} mats={mats} herr={herr} params={params} onClose={() => setEdit(null)}
        onMatsChanged={loadCat} onDone={() => { setEdit(null); load() }} />}
    </div>
  )
}

function ProductoForm({ p, mats, herr, params, onClose, onDone, onMatsChanged }:
  { p: Prod; mats: Mat[]; herr: Herr[]; params: Params | null; onClose: () => void; onDone: () => void; onMatsChanged: () => void }) {
  const horasIni = Math.floor(p.horas_mo ?? 0)
  const minsIni = Math.round((((p.horas_mo ?? 0) - horasIni) * 60))
  const [f, setF] = useState<any>({
    codigo: p.codigo || '', nombre: p.nombre || '', rubro: p.rubro || '', subrubro: p.subrubro || '', medidas: p.medidas || '',
    descripcion: p.descripcion || '',
    horas: p.horas_mo != null ? String(horasIni) : '', mins: p.horas_mo != null ? String(minsIni) : '',
    otros_costos: p.otros_costos ?? '',
    recargo_propio: p.margen_propio != null ? String(Math.round(p.margen_propio * 100)) : '',
  })
  const [comps, setComps] = useState<Comp[]>(() => (p.componentes || []).map(c => ({
    tipo: c.tipo, material_id: c.material_id ?? null, herraje_id: c.herraje_id ?? null, cantidad: c.cantidad,
  })))
  const [busy, setBusy] = useState(false)
  const [nuevoMat, setNuevoMat] = useState<number | null>(null)   // índice de fila agregando material
  const set = (k: string, v: any) => setF((o: any) => ({ ...o, [k]: v }))
  const nn = (v: any) => v === '' || v == null ? null : Number(v)

  const matById = useMemo(() => Object.fromEntries(mats.map(m => [m.id, m])), [mats])
  const herById = useMemo(() => Object.fromEntries(herr.map(h => [h.id, h])), [herr])
  const desp = params ? (params.desperdicio || 0) : 0
  const vh = params ? (params.valor_hora || 0) : 0
  const iva = params ? (params.iva || 0.21) : 0.21
  const recargoDef = params ? (params.margen_default || 0) : 0

  // ── cálculo en vivo (espejo del backend) ──
  const lineCost = (c: Comp): number => {
    const cant = Number(c.cantidad || 0)
    if (c.tipo === 'material') { const m = c.material_id ? matById[c.material_id] : null; return cant * (1 + desp) * (m?.costo_m2 || 0) }
    const h = c.herraje_id ? herById[c.herraje_id] : null; return cant * (h?.costo_unitario || 0)
  }
  const unitOf = (c: Comp): string => c.tipo === 'material' ? 'm²' : (c.herraje_id && herById[c.herraje_id]?.unidad) || 'Unidad'
  const unitCostOf = (c: Comp): number | null => c.tipo === 'material'
    ? (c.material_id ? matById[c.material_id]?.costo_m2 ?? null : null)
    : (c.herraje_id ? herById[c.herraje_id]?.costo_unitario ?? null : null)
  const faltaCosto = (c: Comp): boolean => Number(c.cantidad || 0) > 0 && !unitCostOf(c)

  const horasMo = (Number(f.horas || 0) + Number(f.mins || 0) / 60)
  const costoMat = comps.filter(c => c.tipo === 'material').reduce((s, c) => s + lineCost(c), 0)
  const costoHer = comps.filter(c => c.tipo === 'herraje').reduce((s, c) => s + lineCost(c), 0)
  const costoMo = horasMo * vh
  const otros = Number(f.otros_costos || 0)
  const costoTotal = costoMat + costoHer + costoMo + otros
  const recargo = f.recargo_propio !== '' ? Number(f.recargo_propio) / 100 : recargoDef
  const precio = costoTotal * (1 + recargo)
  const precioIva = precio * (1 + iva)
  const hayIncompletos = comps.some(faltaCosto) || costoTotal <= 0

  const addComp = () => setComps(cs => [...cs, { tipo: 'material', material_id: null, herraje_id: null, cantidad: null }])
  const delComp = (i: number) => setComps(cs => cs.filter((_, idx) => idx !== i))
  const updComp = (i: number, patch: Partial<Comp>) => setComps(cs => cs.map((c, idx) => idx === i ? { ...c, ...patch } : c))

  const buildBody = (aprobar: boolean) => ({
    codigo: f.codigo, nombre: f.nombre, rubro: f.rubro, subrubro: f.subrubro, medidas: f.medidas, descripcion: f.descripcion,
    horas_mo: (f.horas === '' && f.mins === '') ? null : horasMo,
    otros_costos: nn(f.otros_costos),
    margen_propio: f.recargo_propio !== '' ? Number(f.recargo_propio) / 100 : null,
    costeo_aprobado: aprobar,
    componentes: comps
      .filter(c => (c.tipo === 'material' && c.material_id) || (c.tipo === 'herraje' && c.herraje_id))
      .map(c => ({ tipo: c.tipo, material_id: c.tipo === 'material' ? c.material_id : null, herraje_id: c.tipo === 'herraje' ? c.herraje_id : null, cantidad: nn(c.cantidad) })),
  })

  const save = async (aprobar: boolean) => {
    if (!f.nombre.trim()) { alert('Falta el nombre del producto.'); return }
    if (aprobar && hayIncompletos) { alert('No se puede aprobar el costeo: faltan costos o cantidades. Guardalo como borrador.'); return }
    setBusy(true)
    try {
      const body = buildBody(aprobar)
      if (p.id) await api.put(`/taller/productos/${p.id}`, body)
      else await api.post('/taller/productos', body)
      onDone()
    } catch (e: any) { alert(e?.message); setBusy(false) }
  }
  const duplicar = async () => {
    if (!p.id) return
    if (!confirm('Duplicar este producto como personalizado? Se conserva la receta original.')) return
    setBusy(true)
    try { await api.post(`/taller/productos/${p.id}/duplicar`, {}); onDone() }
    catch (e: any) { alert(e?.message); setBusy(false) }
  }

  return (
    <Overlay onClose={onClose}>
      <div className="p-5">
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-bold text-lg">{p.id ? 'Editar producto' : 'Nuevo producto'}
            {p.es_personalizado && <span className="ml-2 text-[11px] px-2 py-0.5 rounded-full align-middle" style={{ background: '#FEF3C7', color: '#92700A' }}>personalizado</span>}
            {p.costeo_aprobado && <span className="ml-2 text-[11px] px-2 py-0.5 rounded-full align-middle" style={{ background: '#DCFCE7', color: '#166534' }}>costeo aprobado</span>}
          </h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-700"><X size={20} /></button>
        </div>

        {/* A. Información del producto */}
        <div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mb-2">A · Información del producto</div>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Nombre" full><input value={f.nombre} onChange={e => set('nombre', e.target.value)} className={INP} /></Field>
          <Field label="Código"><input value={f.codigo} onChange={e => set('codigo', e.target.value)} className={INP} /></Field>
          <Field label="Rubro"><input value={f.rubro} onChange={e => set('rubro', e.target.value)} className={INP} /></Field>
          <Field label="Subrubro"><input value={f.subrubro} onChange={e => set('subrubro', e.target.value)} className={INP} /></Field>
          <Field label="Medidas"><input value={f.medidas} onChange={e => set('medidas', e.target.value)} className={INP} /></Field>
          <Field label="Descripción (opcional)" full><input value={f.descripcion} onChange={e => set('descripcion', e.target.value)} className={INP} /></Field>
        </div>

        {/* B. Materiales e insumos — tabla dinámica */}
        <div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mt-5 mb-2">B · Materiales e insumos utilizados</div>
        <div className="overflow-x-auto border rounded-xl">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-gray-500 text-[11px] uppercase">
              <tr>
                <th className="text-left px-2 py-2 font-semibold">Tipo</th>
                <th className="text-left px-2 py-2 font-semibold">Componente</th>
                <th className="text-right px-2 py-2 font-semibold w-24">Cantidad</th>
                <th className="text-left px-2 py-2 font-semibold w-20">Unidad</th>
                <th className="text-right px-2 py-2 font-semibold w-28">Costo</th>
                <th className="w-8"></th>
              </tr>
            </thead>
            <tbody>
              {comps.length === 0 && <tr><td colSpan={6} className="text-center text-gray-400 py-4 text-[13px]">Sin componentes. Usá “+ Agregar componente”.</td></tr>}
              {comps.map((c, i) => (
                <tr key={i} className="border-t">
                  <td className="px-2 py-1.5">
                    <select value={c.tipo} onChange={e => updComp(i, { tipo: e.target.value as any, material_id: null, herraje_id: null })}
                      className="border rounded-lg px-2 py-1.5 text-[13px]">
                      <option value="material">Material</option>
                      <option value="herraje">Insumo/Herraje</option>
                    </select>
                  </td>
                  <td className="px-2 py-1.5">
                    <div className="flex items-center gap-1">
                      {c.tipo === 'material' ? (
                        <select value={c.material_id ?? ''} onChange={e => updComp(i, { material_id: e.target.value ? Number(e.target.value) : null })} className="border rounded-lg px-2 py-1.5 text-[13px] min-w-[180px]">
                          <option value="">— elegir material —</option>
                          {mats.map(m => <option key={m.id} value={m.id}>{m.nombre}{m.costo_m2 == null ? ' (sin costo)' : ''}</option>)}
                        </select>
                      ) : (
                        <select value={c.herraje_id ?? ''} onChange={e => updComp(i, { herraje_id: e.target.value ? Number(e.target.value) : null })} className="border rounded-lg px-2 py-1.5 text-[13px] min-w-[180px]">
                          <option value="">— elegir insumo —</option>
                          {herr.map(h => <option key={h.id} value={h.id}>{h.nombre}{h.costo_unitario == null ? ' (sin costo)' : ''}</option>)}
                        </select>
                      )}
                      {c.tipo === 'material' && <button type="button" title="Nuevo material" onClick={() => setNuevoMat(i)} className="text-[12px] px-1.5 py-1 border rounded-lg text-gray-500 hover:bg-gray-50 whitespace-nowrap"><Plus size={13} /></button>}
                    </div>
                  </td>
                  <td className="px-2 py-1.5 text-right">
                    <input type="number" step="0.001" value={c.cantidad ?? ''} onChange={e => updComp(i, { cantidad: e.target.value === '' ? null : Number(e.target.value) })}
                      className="w-20 border rounded-lg px-2 py-1.5 text-[13px] text-right" />
                  </td>
                  <td className="px-2 py-1.5 text-[13px] text-gray-500">{unitOf(c)}</td>
                  <td className="px-2 py-1.5 text-right text-[13px]">
                    {faltaCosto(c) ? <span className="text-amber-600" title="Falta cargar el costo de este componente">sin costo</span> : <b>{$(lineCost(c))}</b>}
                    {unitCostOf(c) != null && <div className="text-[10px] text-gray-400">{$(unitCostOf(c))}/{unitOf(c)}</div>}
                  </td>
                  <td className="px-1 py-1.5 text-center">
                    <button type="button" onClick={() => delComp(i)} className="text-gray-300 hover:text-red-500"><Trash2 size={15} /></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <button type="button" onClick={addComp} className="mt-2 flex items-center gap-1 text-[13px] font-semibold px-3 py-1.5 rounded-lg border hover:bg-amber-50/50" style={{ color: CORAL, borderColor: CORAL }}><Plus size={14} /> Agregar componente</button>

        {/* C. Mano de obra + D. Otros costos */}
        <div className="grid grid-cols-2 gap-5 mt-5">
          <div>
            <div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mb-2">C · Mano de obra</div>
            <div className="flex items-end gap-2">
              <Field label="Horas"><input type="number" min="0" value={f.horas} onChange={e => set('horas', e.target.value)} className="w-20 border rounded-lg px-2 py-2 text-sm" /></Field>
              <Field label="Minutos"><input type="number" min="0" max="59" value={f.mins} onChange={e => set('mins', e.target.value)} className="w-20 border rounded-lg px-2 py-2 text-sm" /></Field>
              <div className="pb-2 text-[13px] text-gray-500">= {$(costoMo)}<div className="text-[10px] text-gray-400">{$(vh)}/h</div></div>
            </div>
          </div>
          <div>
            <div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mb-2">D · Otros costos</div>
            <Field label="Pintura, embalaje, etc. ($)"><input type="number" value={f.otros_costos} onChange={e => set('otros_costos', e.target.value)} className={INP} /></Field>
            <Field label="Recargo propio % (vacío = por defecto)"><input type="number" step="1" placeholder={params ? String(params.recargo_pct) : ''} value={f.recargo_propio} onChange={e => set('recargo_propio', e.target.value)} className={INP} /></Field>
          </div>
        </div>

        {/* E. Resultado */}
        <div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mt-5 mb-2">E · Resultado</div>
        <div className="rounded-xl border p-4 bg-gray-50/60 grid grid-cols-2 gap-x-6 gap-y-1 text-[13px]">
          <Row k="Costo materiales" v={$(costoMat)} />
          <Row k="Costo insumos/herrajes" v={$(costoHer)} />
          <Row k="Mano de obra" v={$(costoMo)} />
          <Row k="Otros costos" v={$(otros)} />
          <Row k="Costo de fabricación" v={$(costoTotal)} bold />
          <Row k={`Recargo (${(recargo * 100).toFixed(0)}%)`} v={$(precio - costoTotal)} />
          <div className="col-span-2 border-t my-1" />
          <Row k="Precio sugerido (sin IVA)" v={$(precio)} bold coral />
          <Row k={`Precio con IVA (${(iva * 100).toFixed(0)}%)`} v={$(precioIva)} bold coral />
          {p.precio_lista1 != null && <Row k="Precio actual Lista 1 (ref.)" v={$(p.precio_lista1)} muted />}
        </div>
        {hayIncompletos && <div className="mt-2 text-[12px] text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">⚠ Costeo incompleto: hay componentes sin costo o sin cantidad. Podés guardarlo como borrador, pero no aprobarlo.</div>}

        {/* F. Acciones */}
        <div className="flex flex-wrap justify-between items-center mt-4 gap-2">
          <div className="flex gap-2">
            {p.id > 0 && <BtnGhost disabled={busy} onClick={duplicar}>Duplicar</BtnGhost>}
          </div>
          <div className="flex gap-2">
            <BtnGhost onClick={onClose}>Cancelar</BtnGhost>
            <BtnGhost disabled={busy} onClick={() => save(false)}>Guardar borrador</BtnGhost>
            <BtnPrimary disabled={busy || hayIncompletos} onClick={() => save(true)}>Aprobar costeo</BtnPrimary>
          </div>
        </div>

        {nuevoMat != null && <NuevoMaterial onClose={() => setNuevoMat(null)} onCreated={(id) => { updComp(nuevoMat, { material_id: id }); setNuevoMat(null); onMatsChanged() }} />}
      </div>
    </Overlay>
  )
}

function Row({ k, v, bold, coral, muted }: { k: string; v: any; bold?: boolean; coral?: boolean; muted?: boolean }) {
  return <div className="flex justify-between">
    <span className={muted ? 'text-gray-400' : 'text-gray-600'}>{k}</span>
    <span className={`${bold ? 'font-bold' : ''}`} style={coral ? { color: CORAL } : undefined}>{v}</span>
  </div>
}

function NuevoMaterial({ onClose, onCreated }: { onClose: () => void; onCreated: (id: number) => void }) {
  const [f, setF] = useState<any>({ nombre: '', costo_placa: '', m2_placa: '' })
  const [busy, setBusy] = useState(false)
  const set = (k: string, v: any) => setF((o: any) => ({ ...o, [k]: v }))
  const go = async () => {
    if (!f.nombre.trim()) { alert('Falta el nombre del material.'); return }
    setBusy(true)
    try {
      const m = await api.post<Mat>('/taller/materiales', {
        nombre: f.nombre.trim(),
        costo_placa: f.costo_placa === '' ? null : Number(f.costo_placa),
        m2_placa: f.m2_placa === '' ? null : Number(f.m2_placa),
      })
      onCreated(m.id)
    } catch (e: any) { alert(e?.message); setBusy(false) }
  }
  return (
    <Overlay narrow onClose={onClose}>
      <div className="p-5">
        <h3 className="font-bold text-lg mb-3">Nuevo material</h3>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Nombre" full><input value={f.nombre} onChange={e => set('nombre', e.target.value)} className={INP} /></Field>
          <Field label="Costo placa entera $"><input type="number" value={f.costo_placa} onChange={e => set('costo_placa', e.target.value)} className={INP} /></Field>
          <Field label="m² de la placa"><input type="number" step="0.001" value={f.m2_placa} onChange={e => set('m2_placa', e.target.value)} className={INP} /></Field>
        </div>
        <p className="text-[12px] text-gray-400 mt-2">El costo por m² se calcula solo (costo placa ÷ m² placa). Podés completarlo después.</p>
        <div className="flex justify-end gap-2 mt-4"><BtnGhost onClick={onClose}>Cancelar</BtnGhost><BtnPrimary disabled={busy} onClick={go}>Crear material</BtnPrimary></div>
      </div>
    </Overlay>
  )
}

// ════════════════ MATERIALES ════════════════
export function MaterialesTab({ canEdit }: { canEdit: boolean }) {
  const [rows, setRows] = useState<Mat[]>([])
  const [edit, setEdit] = useState<Mat | null>(null)
  const load = () => api.get<Mat[]>('/taller/materiales').then(setRows).catch(() => setRows([]))
  useEffect(() => { load() }, [])
  return (
    <div>
      <div className="flex items-center mb-3">
        <h3 className="font-semibold">Materiales (placas) <span className="text-gray-400 font-normal">· cambiar el costo de placa recalcula todos los productos</span></h3>
        {canEdit && <button onClick={() => setEdit({ id: 0, nombre: '' } as any)} className="ml-auto flex items-center gap-1 text-sm font-semibold px-3 py-2 rounded-lg text-white" style={{ background: CORAL }}><Plus size={15} /> Nuevo</button>}
      </div>
      <div className="overflow-x-auto border rounded-xl">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-gray-500 text-[11px] uppercase"><tr>{['Material', 'Código', 'Placa (cm)', 'Costo placa', 'm²', 'Costo m²', ''].map(h => <th key={h} className="text-left px-3 py-2 font-semibold">{h}</th>)}</tr></thead>
          <tbody>
            {rows.map(m => (
              <tr key={m.id} onClick={() => canEdit && setEdit(m)} className={`border-t ${canEdit ? 'hover:bg-amber-50/40 cursor-pointer' : ''}`}>
                <td className="px-3 py-2">{m.nombre}</td>
                <td className="px-3 py-2 font-mono text-[12px] text-gray-500">{m.codigo_sistema}</td>
                <td className="px-3 py-2 text-[12px]">{m.ancho_cm && m.alto_cm ? `${m.ancho_cm}×${m.alto_cm}` : '—'}</td>
                <td className="px-3 py-2">{$(m.costo_placa)}</td>
                <td className="px-3 py-2 text-[12px]">{m.m2_placa ?? '—'}</td>
                <td className="px-3 py-2 font-semibold">{$(m.costo_m2)}</td>
                <td className="px-3 py-2 text-gray-300 text-[11px]">{m.actualizado}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {edit && <MatForm m={edit} onClose={() => setEdit(null)} onDone={() => { setEdit(null); load() }} />}
    </div>
  )
}
function MatForm({ m, onClose, onDone }: { m: Mat; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState<any>({ nombre: m.nombre || '', codigo_sistema: m.codigo_sistema || '', ancho_cm: m.ancho_cm ?? '', alto_cm: m.alto_cm ?? '', costo_placa: m.costo_placa ?? '', m2_placa: m.m2_placa ?? '', actualizado: m.actualizado || '' })
  const [busy, setBusy] = useState(false)
  const set = (k: string, v: any) => setF((o: any) => ({ ...o, [k]: v }))
  const nn = (v: any) => v === '' ? null : Number(v)
  const go = async () => {
    setBusy(true)
    const body = { nombre: f.nombre, codigo_sistema: f.codigo_sistema, ancho_cm: nn(f.ancho_cm), alto_cm: nn(f.alto_cm), costo_placa: nn(f.costo_placa), m2_placa: nn(f.m2_placa), actualizado: f.actualizado }
    try { if (m.id) await api.put(`/taller/materiales/${m.id}`, body); else await api.post('/taller/materiales', body); onDone() }
    catch (e: any) { alert(e?.message); setBusy(false) }
  }
  return (
    <Overlay onClose={onClose} narrow>
      <div className="p-5">
        <h3 className="font-bold text-lg mb-3">{m.id ? 'Editar material' : 'Nuevo material'}</h3>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Nombre" full><input value={f.nombre} onChange={e => set('nombre', e.target.value)} className={INP} /></Field>
          <Field label="Código sistema"><input value={f.codigo_sistema} onChange={e => set('codigo_sistema', e.target.value)} className={INP} /></Field>
          <Field label="Actualizado"><input value={f.actualizado} onChange={e => set('actualizado', e.target.value)} placeholder="dd/mm/aaaa" className={INP} /></Field>
          <Field label="Ancho (cm)"><input type="number" value={f.ancho_cm} onChange={e => set('ancho_cm', e.target.value)} className={INP} /></Field>
          <Field label="Alto (cm)"><input type="number" value={f.alto_cm} onChange={e => set('alto_cm', e.target.value)} className={INP} /></Field>
          <Field label="Costo placa entera $"><input type="number" value={f.costo_placa} onChange={e => set('costo_placa', e.target.value)} className={INP} /></Field>
          <Field label="m² de la placa"><input type="number" step="0.0001" value={f.m2_placa} onChange={e => set('m2_placa', e.target.value)} className={INP} /></Field>
        </div>
        <div className="flex justify-end gap-2 mt-4"><BtnGhost onClick={onClose}>Cancelar</BtnGhost><BtnPrimary disabled={busy} onClick={go}>Guardar</BtnPrimary></div>
      </div>
    </Overlay>
  )
}

// ════════════════ HERRAJES ════════════════
export function HerrajesTab({ canEdit }: { canEdit: boolean }) {
  const [rows, setRows] = useState<Herr[]>([])
  const [edit, setEdit] = useState<Herr | null>(null)
  const load = () => api.get<Herr[]>('/taller/herrajes').then(setRows).catch(() => setRows([]))
  useEffect(() => { load() }, [])
  return (
    <div>
      <div className="flex items-center mb-3">
        <h3 className="font-semibold">Herrajes e insumos</h3>
        {canEdit && <button onClick={() => setEdit({ id: 0, nombre: '', unidad: 'Unidad' } as any)} className="ml-auto flex items-center gap-1 text-sm font-semibold px-3 py-2 rounded-lg text-white" style={{ background: CORAL }}><Plus size={15} /> Nuevo</button>}
      </div>
      <div className="overflow-x-auto border rounded-xl">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-gray-500 text-[11px] uppercase"><tr>{['Herraje / insumo', 'Unidad', 'Costo unitario', ''].map(h => <th key={h} className="text-left px-3 py-2 font-semibold">{h}</th>)}</tr></thead>
          <tbody>
            {rows.map(h => (
              <tr key={h.id} onClick={() => canEdit && setEdit(h)} className={`border-t ${canEdit ? 'hover:bg-amber-50/40 cursor-pointer' : ''}`}>
                <td className="px-3 py-2">{h.nombre}</td>
                <td className="px-3 py-2 text-[12px] text-gray-500">{h.unidad}</td>
                <td className="px-3 py-2 font-semibold">{$(h.costo_unitario)}</td>
                <td className="px-3 py-2 text-gray-300 text-[11px]">{h.actualizado}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {edit && <HerrForm h={edit} onClose={() => setEdit(null)} onDone={() => { setEdit(null); load() }} />}
    </div>
  )
}
function HerrForm({ h, onClose, onDone }: { h: Herr; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState<any>({ nombre: h.nombre || '', unidad: h.unidad || 'Unidad', costo_unitario: h.costo_unitario ?? '', actualizado: h.actualizado || '' })
  const [busy, setBusy] = useState(false)
  const set = (k: string, v: any) => setF((o: any) => ({ ...o, [k]: v }))
  const go = async () => {
    setBusy(true)
    const body = { nombre: f.nombre, unidad: f.unidad, costo_unitario: f.costo_unitario === '' ? null : Number(f.costo_unitario), actualizado: f.actualizado }
    try { if (h.id) await api.put(`/taller/herrajes/${h.id}`, body); else await api.post('/taller/herrajes', body); onDone() }
    catch (e: any) { alert(e?.message); setBusy(false) }
  }
  return (
    <Overlay onClose={onClose} narrow>
      <div className="p-5">
        <h3 className="font-bold text-lg mb-3">{h.id ? 'Editar herraje' : 'Nuevo herraje'}</h3>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Nombre" full><input value={f.nombre} onChange={e => set('nombre', e.target.value)} className={INP} /></Field>
          <Field label="Unidad"><input value={f.unidad} onChange={e => set('unidad', e.target.value)} className={INP} /></Field>
          <Field label="Costo unitario $"><input type="number" value={f.costo_unitario} onChange={e => set('costo_unitario', e.target.value)} className={INP} /></Field>
        </div>
        <div className="flex justify-end gap-2 mt-4"><BtnGhost onClick={onClose}>Cancelar</BtnGhost><BtnPrimary disabled={busy} onClick={go}>Guardar</BtnPrimary></div>
      </div>
    </Overlay>
  )
}

// ════════════════ PARÁMETROS + IMPORT + RESUMEN ════════════════
export function CostosPanel({ canEdit, onChange }: { canEdit: boolean; onChange: () => void }) {
  const [p, setP] = useState<any>(null)
  const [res, setRes] = useState<any>(null)
  const [saved, setSaved] = useState(false)
  const [importing, setImporting] = useState(false)
  const load = () => { api.get<any>('/taller/parametros').then(setP).catch(() => {}); api.get<any>('/taller/resumen').then(setRes).catch(() => {}) }
  useEffect(() => { load() }, [])
  const set = (k: string, v: any) => setP((o: any) => ({ ...o, [k]: v === '' ? '' : Number(v) }))
  const save = async () => { try { await api.put('/taller/parametros', { recargo_pct: p.recargo_pct, desperdicio_pct: p.desperdicio_pct, iva_pct: p.iva_pct, valor_hora: p.valor_hora, dias_produccion: p.dias_produccion }); setSaved(true); onChange(); setTimeout(() => setSaved(false), 2000) } catch (e: any) { alert(e?.message) } }
  const doImport = async (file: File) => {
    setImporting(true)
    try {
      const fd = new FormData(); fd.append('file', file)
      const r = await fetch(`${API}/taller/import`, { method: 'POST', headers: { Authorization: `Bearer ${tok()}` }, body: fd })
      const d = await r.json()
      if (!r.ok) throw new Error(d.detail || 'Error al importar')
      alert(`Importado: ${d.importado.productos} productos, ${d.importado.materiales} materiales, ${d.importado.herrajes} herrajes.`)
      load(); onChange()
    } catch (e: any) { alert(e?.message) } finally { setImporting(false) }
  }
  if (!p) return <div className="text-center text-gray-400 py-10">Cargando…</div>
  return (
    <div className="max-w-xl flex flex-col gap-5">
      {res && (
        <div className="grid grid-cols-3 gap-3">
          <Tile label="Productos" value={res.total} /><Tile label="Con costo" value={res.con_costo} /><Tile label="Avance" value={`${res.pct_avance}%`} />
        </div>
      )}
      <div className="border rounded-xl p-4">
        <h3 className="font-semibold mb-1">Parámetros de costo</h3>
        <p className="text-[12px] text-gray-500 mb-3">El recargo es sobre el costo: 65% ⇒ precio = costo × 1,65. El IVA se suma al precio sugerido.</p>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Recargo sobre costo (%)"><input type="number" step="1" value={p.recargo_pct} onChange={e => set('recargo_pct', e.target.value)} disabled={!canEdit} className={INP} /></Field>
          <Field label="IVA (%)"><input type="number" step="1" value={p.iva_pct} onChange={e => set('iva_pct', e.target.value)} disabled={!canEdit} className={INP} /></Field>
          <Field label="Desperdicio de placa (%)"><input type="number" step="1" value={p.desperdicio_pct} onChange={e => set('desperdicio_pct', e.target.value)} disabled={!canEdit} className={INP} /></Field>
          <Field label="Valor hora mano de obra $"><input type="number" value={p.valor_hora} onChange={e => set('valor_hora', e.target.value)} disabled={!canEdit} className={INP} /></Field>
          <Field label="Plazo estándar (días hábiles)"><input type="number" value={p.dias_produccion} onChange={e => set('dias_produccion', e.target.value)} disabled={!canEdit} className={INP} /></Field>
        </div>
        {canEdit && <div className="flex items-center gap-3 mt-3"><BtnPrimary onClick={save}>Guardar</BtnPrimary>{saved && <span className="text-green-600 text-sm flex items-center gap-1"><Check size={15} /> Guardado</span>}</div>}
      </div>
      {canEdit && (
        <div className="border rounded-xl p-4">
          <h3 className="font-semibold mb-1 flex items-center gap-2"><Package size={16} /> Importar Excel de costos</h3>
          <p className="text-[13px] text-gray-500 mb-3">Subí el archivo "Costos taller" para cargar/actualizar materiales, herrajes, productos y parámetros. Actualiza por nombre/código (no duplica).</p>
          <label className="inline-flex items-center gap-2 text-sm font-semibold px-4 py-2 rounded-lg text-white cursor-pointer" style={{ background: CORAL, opacity: importing ? 0.6 : 1 }}>
            <Upload size={15} /> {importing ? 'Importando…' : 'Elegir archivo .xlsx'}
            <input type="file" accept=".xlsx" className="hidden" disabled={importing} onChange={e => { const fl = e.target.files?.[0]; if (fl) doImport(fl); e.currentTarget.value = '' }} />
          </label>
        </div>
      )}
    </div>
  )
}

// ════════════════ helpers ════════════════
function Tile({ label, value }: { label: string; value: any }) {
  return <div className="border rounded-xl p-3 bg-white"><div className="text-[11px] uppercase tracking-wide text-gray-400 font-semibold">{label}</div><div className="text-2xl font-bold mt-0.5" style={{ color: '#070614' }}>{value}</div></div>
}
function Overlay({ children, onClose, narrow }: { children: React.ReactNode; onClose: () => void; narrow?: boolean }) {
  return <div className="fixed inset-0 z-50 bg-black/40 flex items-start sm:items-center justify-center p-2 sm:p-6 overflow-y-auto" onClick={onClose}>
    <div className={`bg-white rounded-2xl w-full ${narrow ? 'max-w-lg' : 'max-w-2xl'} my-4 shadow-xl`} onClick={e => e.stopPropagation()}>{children}</div>
  </div>
}
function Field({ label, children, full }: { label: string; children: React.ReactNode; full?: boolean }) {
  return <div className={full ? 'col-span-2' : ''}><label className="text-[12px] font-semibold text-gray-700 block mb-1">{label}</label>{children}</div>
}
const BtnPrimary = ({ children, ...p }: any) => <button {...p} className="flex items-center gap-1.5 text-sm font-semibold px-4 py-2 rounded-lg text-white disabled:opacity-50" style={{ background: CORAL }}>{children}</button>
const BtnGhost = ({ children, ...p }: any) => <button {...p} className="flex items-center gap-1.5 text-sm font-semibold px-4 py-2 rounded-lg border hover:bg-gray-50">{children}</button>

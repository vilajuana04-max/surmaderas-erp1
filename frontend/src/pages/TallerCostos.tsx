import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { Search, X, Plus, Trash2, Upload, Check, Package } from 'lucide-react'

const CORAL = '#C8603A'
const API = ((import.meta as any).env?.VITE_API_URL ?? '') as string
const tok = () => localStorage.getItem('erp_token') || ''
const $ = (n: number | null | undefined) => n == null ? '—' : '$' + Math.round(n).toLocaleString('es-AR')
const INP = 'w-full border rounded-lg px-3 py-2 text-sm'

interface Mat { id: number; nombre: string; codigo_sistema: string; ancho_cm: number | null; alto_cm: number | null; costo_placa: number | null; m2_placa: number | null; costo_m2: number | null; actualizado: string; activo: boolean }
interface Herr { id: number; nombre: string; unidad: string; costo_unitario: number | null; actualizado: string; activo: boolean }
interface Prod {
  id: number; codigo: string; nombre: string; rubro: string; subrubro: string; medidas: string
  material1_id: number | null; m2_material1: number | null; material2_id: number | null; m2_material2: number | null
  herraje1_id: number | null; cant1: number | null; herraje2_id: number | null; cant2: number | null; herraje3_id: number | null; cant3: number | null
  horas_mo: number | null; otros_costos: number | null; margen_propio: number | null; precio_lista1: number | null
  material1: string; material2: string; herraje1: string; herraje2: string; herraje3: string
  costo_material: number; costo_herrajes: number; costo_mano_obra: number; costo_total: number; margen_aplicado: number; precio_sugerido: number; estado_costo: string
}

// ════════════════ PRODUCTOS ════════════════
export function ProductosTab({ canEdit }: { canEdit: boolean }) {
  const [prods, setProds] = useState<Prod[]>([])
  const [mats, setMats] = useState<Mat[]>([])
  const [herr, setHerr] = useState<Herr[]>([])
  const [q, setQ] = useState('')
  const [rubro, setRubro] = useState('')
  const [edit, setEdit] = useState<Prod | null>(null)
  const [loading, setLoading] = useState(false)
  const load = () => { setLoading(true); api.get<Prod[]>('/taller/productos').then(setProds).catch(() => setProds([])).finally(() => setLoading(false)) }
  useEffect(() => { load(); api.get<Mat[]>('/taller/materiales').then(setMats).catch(() => {}); api.get<Herr[]>('/taller/herrajes').then(setHerr).catch(() => {}) }, [])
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
        {canEdit && <button onClick={() => setEdit({ id: 0, nombre: '', rubro: '', subrubro: '', codigo: '', medidas: '' } as any)}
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
      {edit && <ProductoForm p={edit} mats={mats} herr={herr} onClose={() => setEdit(null)} onDone={() => { setEdit(null); load() }} />}
    </div>
  )
}

function ProductoForm({ p, mats, herr, onClose, onDone }: { p: Prod; mats: Mat[]; herr: Herr[]; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState<any>({
    codigo: p.codigo || '', nombre: p.nombre || '', rubro: p.rubro || '', subrubro: p.subrubro || '', medidas: p.medidas || '',
    material1_id: p.material1_id || '', m2_material1: p.m2_material1 ?? '', material2_id: p.material2_id || '', m2_material2: p.m2_material2 ?? '',
    herraje1_id: p.herraje1_id || '', cant1: p.cant1 ?? '', herraje2_id: p.herraje2_id || '', cant2: p.cant2 ?? '', herraje3_id: p.herraje3_id || '', cant3: p.cant3 ?? '',
    horas_mo: p.horas_mo ?? '', otros_costos: p.otros_costos ?? '', margen_propio: p.margen_propio ?? '',
  })
  const [busy, setBusy] = useState(false)
  const set = (k: string, v: any) => setF((o: any) => ({ ...o, [k]: v }))
  const nn = (v: any) => v === '' || v == null ? null : Number(v)
  const go = async () => {
    if (!f.nombre.trim()) { alert('Falta el nombre.'); return }
    setBusy(true)
    const body = { ...f,
      material1_id: nn(f.material1_id), m2_material1: nn(f.m2_material1), material2_id: nn(f.material2_id), m2_material2: nn(f.m2_material2),
      herraje1_id: nn(f.herraje1_id), cant1: nn(f.cant1), herraje2_id: nn(f.herraje2_id), cant2: nn(f.cant2), herraje3_id: nn(f.herraje3_id), cant3: nn(f.cant3),
      horas_mo: nn(f.horas_mo), otros_costos: nn(f.otros_costos), margen_propio: nn(f.margen_propio) }
    try {
      if (p.id) await api.put(`/taller/productos/${p.id}`, body)
      else await api.post('/taller/productos', body)
      onDone()
    } catch (e: any) { alert(e?.message); setBusy(false) }
  }
  const matOpt = (idK: string) => (
    <select value={f[idK]} onChange={e => set(idK, e.target.value)} className={INP}>
      <option value="">— material —</option>{mats.map(m => <option key={m.id} value={m.id}>{m.nombre}</option>)}
    </select>
  )
  const herrOpt = (idK: string) => (
    <select value={f[idK]} onChange={e => set(idK, e.target.value)} className={INP}>
      <option value="">— herraje —</option>{herr.map(h => <option key={h.id} value={h.id}>{h.nombre}</option>)}
    </select>
  )
  return (
    <Overlay onClose={onClose}>
      <div className="p-5">
        <h3 className="font-bold text-lg mb-3">{p.id ? `Editar producto` : 'Nuevo producto'}</h3>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Nombre" full><input value={f.nombre} onChange={e => set('nombre', e.target.value)} className={INP} /></Field>
          <Field label="Código"><input value={f.codigo} onChange={e => set('codigo', e.target.value)} className={INP} /></Field>
          <Field label="Rubro"><input value={f.rubro} onChange={e => set('rubro', e.target.value)} className={INP} /></Field>
          <Field label="Subrubro"><input value={f.subrubro} onChange={e => set('subrubro', e.target.value)} className={INP} /></Field>
          <Field label="Medidas"><input value={f.medidas} onChange={e => set('medidas', e.target.value)} className={INP} /></Field>
          <div className="col-span-2 border-t pt-2 mt-1 text-[11px] font-bold uppercase tracking-wide text-gray-400">Receta</div>
          <Field label="Material 1">{matOpt('material1_id')}</Field>
          <Field label="m² Material 1"><input type="number" step="0.001" value={f.m2_material1} onChange={e => set('m2_material1', e.target.value)} className={INP} /></Field>
          <Field label="Material 2">{matOpt('material2_id')}</Field>
          <Field label="m² Material 2"><input type="number" step="0.001" value={f.m2_material2} onChange={e => set('m2_material2', e.target.value)} className={INP} /></Field>
          <Field label="Herraje 1">{herrOpt('herraje1_id')}</Field>
          <Field label="Cantidad"><input type="number" step="0.1" value={f.cant1} onChange={e => set('cant1', e.target.value)} className={INP} /></Field>
          <Field label="Herraje 2">{herrOpt('herraje2_id')}</Field>
          <Field label="Cantidad"><input type="number" step="0.1" value={f.cant2} onChange={e => set('cant2', e.target.value)} className={INP} /></Field>
          <Field label="Herraje 3">{herrOpt('herraje3_id')}</Field>
          <Field label="Cantidad"><input type="number" step="0.1" value={f.cant3} onChange={e => set('cant3', e.target.value)} className={INP} /></Field>
          <Field label="Horas de mano de obra"><input type="number" step="0.1" value={f.horas_mo} onChange={e => set('horas_mo', e.target.value)} className={INP} /></Field>
          <Field label="Otros costos $"><input type="number" value={f.otros_costos} onChange={e => set('otros_costos', e.target.value)} className={INP} /></Field>
          <Field label="Margen propio (vacío = por defecto)"><input type="number" step="0.1" value={f.margen_propio} onChange={e => set('margen_propio', e.target.value)} className={INP} /></Field>
        </div>
        <div className="flex justify-between items-center mt-4">
          {p.id ? <div className="text-sm"><span className="text-gray-400">Costo:</span> <b>{$(p.costo_total)}</b> · <span className="text-gray-400">Precio:</span> <b style={{ color: CORAL }}>{$(p.precio_sugerido)}</b></div> : <span />}
          <div className="flex gap-2"><BtnGhost onClick={onClose}>Cancelar</BtnGhost><BtnPrimary disabled={busy} onClick={go}>Guardar</BtnPrimary></div>
        </div>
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
  const set = (k: string, v: any) => setP((o: any) => ({ ...o, [k]: Number(v) }))
  const save = async () => { try { await api.put('/taller/parametros', { margen_default: p.margen_default, desperdicio: p.desperdicio, valor_hora: p.valor_hora, dias_produccion: p.dias_produccion }); setSaved(true); onChange(); setTimeout(() => setSaved(false), 2000) } catch (e: any) { alert(e?.message) } }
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
        <h3 className="font-semibold mb-3">Parámetros de costo</h3>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Margen por defecto (precio = costo × (1+margen))"><input type="number" step="0.1" value={p.margen_default} onChange={e => set('margen_default', e.target.value)} disabled={!canEdit} className={INP} /></Field>
          <Field label="Desperdicio (0.05 = 5%)"><input type="number" step="0.01" value={p.desperdicio} onChange={e => set('desperdicio', e.target.value)} disabled={!canEdit} className={INP} /></Field>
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

import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import {
  Presentation, RefreshCw, Search, X, Check, Ban, Clock, Truck, PackageCheck,
  CalendarDays, Boxes, Settings, BarChart3, Plus, Trash2, Pencil, AlertTriangle,
  MessageCircle, Hourglass, ChevronRight, Lock,
} from 'lucide-react'

const CORAL = '#C8603A'
const NAVY = '#070614'

// ── Estados (badges) ──────────────────────────────────────────────
const EST: Record<string, { l: string; c: string; bg: string }> = {
  pendiente:   { l: 'Pendiente',    c: '#92700A', bg: '#FEF9C3' },
  en_revision: { l: 'En revisión',  c: '#9A3412', bg: '#FFEDD5' },
  aprobada:    { l: 'Aprobada',     c: '#166534', bg: '#DCFCE7' },
  reservada:   { l: 'Reservada',    c: '#166534', bg: '#DCFCE7' },
  entregada:   { l: 'Entregada',    c: '#1E40AF', bg: '#DBEAFE' },
  devuelta:    { l: 'Devuelta',     c: '#4B5563', bg: '#F3F4F6' },
  rechazada:   { l: 'Rechazada',    c: '#B91C1C', bg: '#FEE2E2' },
  cancelada:   { l: 'Cancelada',    c: '#374151', bg: '#E5E7EB' },
  lista_espera:{ l: 'Lista espera', c: '#6D28D9', bg: '#EDE9FE' },
  vencida:     { l: 'Vencida',      c: '#B91C1C', bg: '#FEE2E2' },
}
const EST_UNIDAD: Record<string, { l: string; c: string; bg: string }> = {
  disponible:     { l: 'Disponible',    c: '#166534', bg: '#DCFCE7' },
  reservado:      { l: 'Reservado',     c: '#166534', bg: '#DCFCE7' },
  prestado:       { l: 'Prestado',      c: '#1E40AF', bg: '#DBEAFE' },
  mantenimiento:  { l: 'Mantenimiento', c: '#9A3412', bg: '#FFEDD5' },
  fuera_servicio: { l: 'Fuera servicio',c: '#B91C1C', bg: '#FEE2E2' },
}
const DISP: Record<string, { l: string; c: string }> = {
  ok:      { l: '✓ Hay disponibilidad', c: '#166534' },
  parcial: { l: '⚠ Disponibilidad parcial', c: '#9A3412' },
  sin:     { l: '✕ Sin disponibilidad', c: '#B91C1C' },
}
const MOTIVOS_RECHAZO = ['Sin disponibilidad', 'Tipo de solicitud no aplicable', 'Fechas incompatibles', 'Información insuficiente', 'Otro']
const MOTIVOS_BLOQUEO = ['mantenimiento', 'reparacion', 'limpieza', 'uso_interno', 'fuera_servicio']
const DEV_ESTADOS = [
  { v: 'buen_estado', l: '✓ Buen estado' }, { v: 'limpieza', l: '⚠ Requiere limpieza' },
  { v: 'reparacion', l: '⚠ Requiere reparación' }, { v: 'fuera_servicio', l: '✕ Fuera de servicio' },
]
const DOW = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']

interface Sol { id: number; numero: string; estado: string; nombre: string; first_name: string; last_name: string
  phone: string; email: string; institution_name: string; institution_role: string; activity_type: string
  event_location: string; event_description: string; event_date: string; pickup_date: string; return_date: string
  quantity: number; observaciones: string; additional_interest: string; source: string; created_at: string
  atriles: string[]; asignaciones: { id: number; unidad_id: number; codigo: string; devuelto: boolean; estado_devolucion: string }[] }
interface Unidad { id: number; codigo: string; estado: string; observaciones: string; activo: boolean; orden: number }
interface Dash { pendientes: number; activos: number; disponibles_hoy: number; prestados: number
  total_unidades: number; reservas_prox7: number; devoluciones_hoy: number; devoluciones_vencidas: number; alertas: string[] }

const badge = (m: { l: string; c: string; bg: string } | undefined) => m
  ? <span className="inline-block px-2 py-0.5 rounded-full text-[11px] font-bold" style={{ color: m.c, background: m.bg }}>{m.l}</span>
  : null

const FILTERS: [string, string][] = [
  ['todas', 'Todas'], ['pendiente', 'Pendientes'], ['en_revision', 'En revisión'], ['reservada', 'Aprobadas'],
  ['entregada', 'Entregadas'], ['devuelta', 'Devueltas'], ['vencida', 'Vencidas'], ['lista_espera', 'Lista espera'], ['rechazada', 'Rechazadas'],
]

export default function AtrilesPrestamos() {
  const [tab, setTab] = useState<'solicitudes' | 'calendario' | 'inventario' | 'config' | 'stats'>('solicitudes')
  const [dash, setDash] = useState<Dash | null>(null)
  const [sols, setSols] = useState<Sol[]>([])
  const [filter, setFilter] = useState('todas')
  const [q, setQ] = useState('')
  const [loading, setLoading] = useState(false)
  const [sel, setSel] = useState<number | null>(null)
  const [canEdit, setCanEdit] = useState(true)

  const loadDash = () => api.get<Dash>('/atriles/dashboard').then(setDash).catch(() => {})
  const loadSols = () => {
    setLoading(true)
    const params = new URLSearchParams()
    if (filter !== 'todas') params.set('estado', filter)
    if (q.trim()) params.set('q', q.trim())
    api.get<Sol[]>(`/atriles/solicitudes?${params}`).then(setSols).catch(() => setSols([])).finally(() => setLoading(false))
  }
  useEffect(() => { loadDash() }, [])
  useEffect(() => { if (tab === 'solicitudes') loadSols() }, [tab, filter])
  useEffect(() => { api.get<{ can_edit: boolean }>('/atriles/config').then(r => setCanEdit(r.can_edit)).catch(() => {}) }, [])

  const refreshAll = () => { loadDash(); if (tab === 'solicitudes') loadSols() }

  return (
    <div className="p-4 sm:p-6 max-w-[1200px] mx-auto">
      <div className="flex items-center gap-3 mb-1">
        <Presentation size={24} style={{ color: CORAL }} />
        <h1 className="text-xl sm:text-2xl font-bold" style={{ color: NAVY }}>Préstamos de Atriles</h1>
        <button onClick={refreshAll} className="ml-auto p-2 rounded-lg hover:bg-gray-100" title="Actualizar"><RefreshCw size={16} /></button>
      </div>
      <p className="text-sm text-gray-500 mb-4">Préstamo institucional de atriles — solicitudes, aprobación, calendario y devoluciones.</p>

      {/* Dashboard tiles */}
      {dash && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 mb-4">
          <Tile label="Pendientes" value={dash.pendientes} accent={dash.pendientes ? '#92700A' : undefined} />
          <Tile label="Préstamos activos" value={dash.activos} />
          <Tile label="Atriles disponibles" value={`${dash.disponibles_hoy}/${dash.total_unidades}`} />
          <Tile label="Prestados" value={dash.prestados} />
          <Tile label="Reservas 7 días" value={dash.reservas_prox7} />
          <Tile label="Dev. vencidas" value={dash.devoluciones_vencidas} accent={dash.devoluciones_vencidas ? '#B91C1C' : undefined} />
        </div>
      )}
      {dash?.alertas?.length ? (
        <div className="mb-4 rounded-lg border p-3 flex flex-col gap-1" style={{ background: '#FFFBEB', borderColor: '#FDE68A' }}>
          {dash.alertas.map((a, i) => (
            <div key={i} className="flex items-center gap-2 text-[13px] text-amber-800"><AlertTriangle size={14} /> {a}</div>
          ))}
        </div>
      ) : null}

      {/* Tabs */}
      <div className="flex gap-1 border-b mb-4 overflow-x-auto">
        {([['solicitudes', 'Solicitudes', ClipboardIcon], ['calendario', 'Calendario', CalendarDays],
           ['inventario', 'Inventario', Boxes], ['config', 'Configuración', Settings], ['stats', 'Estadísticas', BarChart3]] as const).map(([k, l, Icon]) => (
          <button key={k} onClick={() => setTab(k as any)}
            className="px-3 py-2 text-sm font-semibold flex items-center gap-1.5 whitespace-nowrap border-b-2 -mb-px"
            style={{ borderColor: tab === k ? CORAL : 'transparent', color: tab === k ? CORAL : '#6B7280' }}>
            <Icon size={15} /> {l}
          </button>
        ))}
      </div>

      {tab === 'solicitudes' && (
        <>
          <div className="flex flex-wrap gap-2 mb-3">
            {FILTERS.map(([k, l]) => (
              <button key={k} onClick={() => setFilter(k)}
                className="px-3 py-1.5 rounded-full text-[12px] font-semibold border"
                style={filter === k ? { background: CORAL, color: '#fff', borderColor: CORAL } : { background: '#fff', color: '#4B5563', borderColor: '#E5E7EB' }}>
                {l}
              </button>
            ))}
          </div>
          <div className="relative mb-3 max-w-md">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input value={q} onChange={e => setQ(e.target.value)} onKeyDown={e => e.key === 'Enter' && loadSols()}
              placeholder="Buscar por nombre, institución, teléfono o N° de solicitud…"
              className="w-full pl-9 pr-3 py-2 border rounded-lg text-sm" />
          </div>

          {loading ? <div className="text-center text-gray-400 py-10">Cargando…</div> : (
            sols.length === 0 ? <div className="text-center text-gray-400 py-10">No hay solicitudes.</div> : (
              <>
                {/* Tabla desktop */}
                <div className="hidden lg:block overflow-x-auto border rounded-xl">
                  <table className="w-full text-sm">
                    <thead className="bg-gray-50 text-gray-500 text-[11px] uppercase">
                      <tr>
                        {['N°', 'Cliente', 'Institución', 'Actividad', 'Evento', 'Retiro', 'Devol.', 'Cant.', 'Estado', ''].map(h =>
                          <th key={h} className="text-left px-3 py-2 font-semibold whitespace-nowrap">{h}</th>)}
                      </tr>
                    </thead>
                    <tbody>
                      {sols.map(s => (
                        <tr key={s.id} onClick={() => setSel(s.id)} className="border-t hover:bg-amber-50/40 cursor-pointer">
                          <td className="px-3 py-2 font-mono text-[12px] font-bold whitespace-nowrap">{s.numero}</td>
                          <td className="px-3 py-2 whitespace-nowrap">{s.nombre || '—'}</td>
                          <td className="px-3 py-2">{s.institution_name || '—'}</td>
                          <td className="px-3 py-2 text-[12px] text-gray-500">{s.activity_type || '—'}</td>
                          <td className="px-3 py-2 whitespace-nowrap text-[12px]">{ddmm(s.event_date)}</td>
                          <td className="px-3 py-2 whitespace-nowrap text-[12px]">{ddmm(s.pickup_date)}</td>
                          <td className="px-3 py-2 whitespace-nowrap text-[12px]">{ddmm(s.return_date)}</td>
                          <td className="px-3 py-2 text-center">{s.quantity}</td>
                          <td className="px-3 py-2">{badge(EST[s.estado])}</td>
                          <td className="px-3 py-2 text-gray-400"><ChevronRight size={16} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {/* Cards mobile */}
                <div className="lg:hidden flex flex-col gap-2">
                  {sols.map(s => (
                    <button key={s.id} onClick={() => setSel(s.id)} className="text-left border rounded-xl p-3 bg-white">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[12px] font-bold">{s.numero}</span>
                        {badge(EST[s.estado])}
                      </div>
                      <div className="font-semibold mt-1">{s.nombre}</div>
                      <div className="text-[13px] text-gray-500">{s.institution_name}</div>
                      <div className="text-[12px] text-gray-400 mt-1">{s.activity_type} · {s.quantity} atril(es) · Retiro {ddmm(s.pickup_date)}</div>
                    </button>
                  ))}
                </div>
              </>
            )
          )}
        </>
      )}

      {tab === 'calendario' && <Calendario />}
      {tab === 'inventario' && <Inventario canEdit={canEdit} onChange={loadDash} />}
      {tab === 'config' && <Config canEdit={canEdit} />}
      {tab === 'stats' && <Estadisticas />}

      {sel != null && <DetalleModal id={sel} onClose={() => setSel(null)} onChanged={() => { refreshAll() }} canEdit={canEdit} />}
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
function ClipboardIcon(props: any) { return <PackageCheck {...props} /> }

const ddmm = (f: string) => !f ? '—' : f.split(' ')[0].split('-').reverse().slice(0, 2).join('/')
const fmtDate = (f: string) => !f ? '—' : f.split(' ')[0].split('-').reverse().join('/')

// ════════════════════ DETALLE / ACCIONES ════════════════════
function DetalleModal({ id, onClose, onChanged, canEdit }: { id: number; onClose: () => void; onChanged: () => void; canEdit: boolean }) {
  const [s, setS] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  const [sub, setSub] = useState<'none' | 'aprobar' | 'rechazar' | 'devolver'>('none')
  const load = () => api.get<any>(`/atriles/solicitudes/${id}`).then(setS).catch(() => {})
  useEffect(() => { load() }, [id])
  if (!s) return <Overlay onClose={onClose}><div className="p-10 text-center text-gray-400">Cargando…</div></Overlay>

  const disp = s.disponibilidad
  const act = async (fn: () => Promise<any>) => {
    setBusy(true)
    try { await fn(); await load(); onChanged() }
    catch (e: any) { alert(e?.message || 'Error') }
    finally { setBusy(false) }
  }
  const st = s.estado

  return (
    <Overlay onClose={onClose}>
      <div className="flex items-center justify-between px-5 py-3 border-b sticky top-0 bg-white z-10">
        <div className="flex items-center gap-3">
          <span className="font-mono font-bold">{s.numero}</span>{badge(EST[st])}
        </div>
        <button onClick={onClose} className="p-1.5 rounded hover:bg-gray-100"><X size={18} /></button>
      </div>

      <div className="p-5 grid md:grid-cols-2 gap-5">
        <Block title="Datos del solicitante">
          <Row k="Nombre" v={s.nombre} />
          <Row k="WhatsApp" v={s.phone} />
          <Row k="Email" v={s.email} />
          <Row k="Institución" v={s.institution_name} />
          <Row k="Cargo / vínculo" v={s.institution_role} />
        </Block>
        <Block title="Actividad">
          <Row k="Tipo" v={s.activity_type} />
          <Row k="Lugar" v={s.event_location} />
          <Row k="Fecha del evento" v={fmtDate(s.event_date)} />
          <Row k="Descripción" v={s.event_description} />
        </Block>
        <Block title="Préstamo solicitado">
          <Row k="Cantidad" v={`${s.quantity} atril(es)`} />
          <Row k="Retiro" v={fmtDate(s.pickup_date)} />
          <Row k="Devolución" v={fmtDate(s.return_date)} />
          <Row k="Observaciones" v={s.observaciones} />
          {s.atriles?.length ? <Row k="Atriles asignados" v={s.atriles.join(', ')} /> : null}
        </Block>
        <Block title="Disponibilidad">
          {disp && (
            <div>
              <div className="font-bold text-[15px]" style={{ color: DISP[disp.estado]?.c }}>
                {disp.estado === 'ok' ? `✓ Hay ${disp.disponibles} atriles disponibles para estas fechas.`
                  : disp.estado === 'parcial' ? `⚠ Solo hay ${disp.disponibles} de ${disp.solicitados} atriles solicitados.`
                  : '✕ No hay disponibilidad para este período.'}
              </div>
              {disp.unidades_libres?.length ? (
                <div className="text-[12px] text-gray-500 mt-1">Libres: {disp.unidades_libres.map((u: any) => u.codigo).join(', ')}</div>
              ) : null}
            </div>
          )}
          {s.override_buffer ? <div className="text-[12px] text-amber-700 mt-2 flex items-center gap-1"><AlertTriangle size={13} /> Aprobada con override de buffer. {s.override_note}</div> : null}
        </Block>

        {s.additional_interest ? (
          <div className="md:col-span-2 rounded-lg border p-3" style={{ background: '#FBEEE8', borderColor: '#F1D9CD' }}>
            <div className="text-[11px] font-bold uppercase tracking-wide" style={{ color: CORAL }}>Posible consulta complementaria</div>
            <div className="text-[13px] mt-1">{s.additional_interest}</div>
            <div className="text-[11px] text-gray-500 mt-1">Estos productos no forman parte del préstamo y deberán presupuestarse por separado.</div>
          </div>
        ) : null}

        {s.historial_solicitante?.length ? (
          <div className="md:col-span-2">
            <div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mb-1">Historial del solicitante</div>
            <div className="flex flex-col gap-1">
              {s.historial_solicitante.map((h: any, i: number) => (
                <div key={i} className="flex items-center gap-2 text-[12px] text-gray-600">
                  <span className="font-mono">{h.numero}</span> · {h.institution_name} · {h.quantity} atril(es) {badge(EST[h.estado])}
                </div>
              ))}
            </div>
          </div>
        ) : null}

        {s.auditoria?.length ? (
          <details className="md:col-span-2 text-[12px]">
            <summary className="cursor-pointer text-gray-400 font-semibold uppercase tracking-wide text-[11px]">Historial de auditoría ({s.auditoria.length})</summary>
            <div className="flex flex-col gap-1 mt-2">
              {s.auditoria.map((l: any, i: number) => (
                <div key={i} className="text-gray-600"><span className="text-gray-400">{l.fecha}</span> — {l.detalle || l.accion}{l.usuario ? ` · ${l.usuario}` : ''}</div>
              ))}
            </div>
          </details>
        ) : null}
      </div>

      {/* Acciones */}
      {canEdit && (
        <div className="px-5 py-3 border-t sticky bottom-0 bg-white flex flex-wrap gap-2 justify-end">
          {['pendiente', 'en_revision', 'lista_espera'].includes(st) && (
            <>
              <BtnGhost onClick={() => act(() => api.post(`/atriles/solicitudes/${id}/lista-espera`, {}))}><Hourglass size={14} /> Lista de espera</BtnGhost>
              <BtnDanger onClick={() => setSub('rechazar')}><Ban size={14} /> Rechazar</BtnDanger>
              <BtnPrimary disabled={busy} onClick={() => setSub('aprobar')}><Check size={14} /> Aprobar</BtnPrimary>
            </>
          )}
          {['reservada', 'aprobada'].includes(st) && (
            <>
              <BtnGhost onClick={() => act(() => api.post(`/atriles/solicitudes/${id}/cancelar`, {}))}>Cancelar</BtnGhost>
              <BtnPrimary disabled={busy} onClick={() => act(() => api.post(`/atriles/solicitudes/${id}/entregar`, {}))}><Truck size={14} /> Marcar entregado</BtnPrimary>
            </>
          )}
          {['entregada', 'vencida'].includes(st) && (
            <BtnPrimary disabled={busy} onClick={() => setSub('devolver')}><PackageCheck size={14} /> Registrar devolución</BtnPrimary>
          )}
          {['reservada', 'aprobada', 'entregada'].includes(st) && (
            <BtnGhost onClick={() => act(async () => { const m = await api.get<any>(`/atriles/solicitudes/${id}/mensaje`); const t = encodeURIComponent(m.texto); window.open(`https://wa.me/${m.whatsapp}?text=${t}`, '_blank') })}>
              <MessageCircle size={14} /> Mensaje WhatsApp
            </BtnGhost>
          )}
        </div>
      )}

      {sub === 'aprobar' && <AprobarModal s={s} onClose={() => setSub('none')} onDone={() => { setSub('none'); load(); onChanged() }} />}
      {sub === 'rechazar' && <RechazarModal id={id} onClose={() => setSub('none')} onDone={() => { setSub('none'); load(); onChanged() }} />}
      {sub === 'devolver' && <DevolverModal s={s} onClose={() => setSub('none')} onDone={() => { setSub('none'); load(); onChanged() }} />}
    </Overlay>
  )
}

function AprobarModal({ s, onClose, onDone }: { s: any; onClose: () => void; onDone: () => void }) {
  const libres: any[] = s.disponibilidad?.unidades_libres || []
  const [chosen, setChosen] = useState<number[]>(libres.slice(0, s.quantity).map(u => u.id))
  const [override, setOverride] = useState(false)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const faltan = s.quantity > libres.length
  const toggle = (id: number) => setChosen(c => c.includes(id) ? c.filter(x => x !== id) : [...c, id])
  const go = async () => {
    setBusy(true)
    try { await api.post(`/atriles/solicitudes/${s.id}/aprobar`, { unidad_ids: chosen, override, override_note: note }); onDone() }
    catch (e: any) { alert(e?.message || 'Error'); setBusy(false) }
  }
  return (
    <Overlay onClose={onClose} narrow>
      <div className="p-5">
        <h3 className="font-bold text-lg mb-1">Aprobar préstamo</h3>
        <div className="text-sm text-gray-500 mb-3">{s.nombre} · {s.institution_name} · {s.quantity} atril(es)<br />
          Retiro {fmtDate(s.pickup_date)} → Devolución {fmtDate(s.return_date)}</div>
        <div className="text-[12px] font-semibold text-gray-500 mb-1">Atriles a asignar</div>
        {libres.length === 0 && <div className="text-[13px] text-red-600 mb-2">No hay unidades libres para estas fechas.</div>}
        <div className="flex flex-wrap gap-2 mb-3">
          {libres.map(u => (
            <button key={u.id} onClick={() => toggle(u.id)}
              className="px-3 py-1.5 rounded-lg border text-[13px] font-mono font-semibold"
              style={chosen.includes(u.id) ? { background: CORAL, color: '#fff', borderColor: CORAL } : { background: '#fff', borderColor: '#E5E7EB' }}>
              {u.codigo}
            </button>
          ))}
        </div>
        {faltan && (
          <label className="flex items-start gap-2 text-[13px] rounded-lg p-2 mb-2" style={{ background: '#FFFBEB', border: '1px solid #FDE68A' }}>
            <input type="checkbox" checked={override} onChange={e => setOverride(e.target.checked)} className="mt-0.5" />
            <span className="text-amber-800">Esta reserva no cumple con la disponibilidad / buffer. Aprobar de todas formas (override).</span>
          </label>
        )}
        {override && <input value={note} onChange={e => setNote(e.target.value)} placeholder="Motivo del override (opcional)" className="w-full border rounded-lg px-3 py-2 text-sm mb-3" />}
        <div className="flex justify-end gap-2">
          <BtnGhost onClick={onClose}>Cancelar</BtnGhost>
          <BtnPrimary disabled={busy || chosen.length === 0} onClick={go}>Confirmar préstamo</BtnPrimary>
        </div>
      </div>
    </Overlay>
  )
}

function RechazarModal({ id, onClose, onDone }: { id: number; onClose: () => void; onDone: () => void }) {
  const [motivo, setMotivo] = useState(MOTIVOS_RECHAZO[0])
  const [nota, setNota] = useState('')
  const [busy, setBusy] = useState(false)
  const go = async () => { setBusy(true); try { await api.post(`/atriles/solicitudes/${id}/rechazar`, { motivo, nota }); onDone() } catch (e: any) { alert(e?.message); setBusy(false) } }
  return (
    <Overlay onClose={onClose} narrow>
      <div className="p-5">
        <h3 className="font-bold text-lg mb-3">Rechazar solicitud</h3>
        <label className="text-[12px] font-semibold text-gray-500">Motivo</label>
        <select value={motivo} onChange={e => setMotivo(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm mb-3 mt-1">
          {MOTIVOS_RECHAZO.map(m => <option key={m}>{m}</option>)}
        </select>
        <textarea value={nota} onChange={e => setNota(e.target.value)} placeholder="Observación interna (opcional)" className="w-full border rounded-lg px-3 py-2 text-sm mb-3" rows={2} />
        <div className="flex justify-end gap-2"><BtnGhost onClick={onClose}>Cancelar</BtnGhost><BtnDanger disabled={busy} onClick={go}>Rechazar</BtnDanger></div>
      </div>
    </Overlay>
  )
}

function DevolverModal({ s, onClose, onDone }: { s: any; onClose: () => void; onDone: () => void }) {
  const [items, setItems] = useState<Record<number, string>>(
    Object.fromEntries((s.asignaciones || []).map((a: any) => [a.id, 'buen_estado'])))
  const [nota, setNota] = useState('')
  const [busy, setBusy] = useState(false)
  const go = async () => {
    setBusy(true)
    try {
      await api.post(`/atriles/solicitudes/${s.id}/devolver`, { items: Object.entries(items).map(([k, v]) => ({ asignacion_id: Number(k), estado: v })), nota })
      onDone()
    } catch (e: any) { alert(e?.message); setBusy(false) }
  }
  return (
    <Overlay onClose={onClose} narrow>
      <div className="p-5">
        <h3 className="font-bold text-lg mb-3">Registrar devolución</h3>
        <div className="flex flex-col gap-2 mb-3">
          {(s.asignaciones || []).map((a: any) => (
            <div key={a.id} className="flex items-center gap-2">
              <span className="font-mono text-[13px] font-semibold w-24">{a.codigo}</span>
              <select value={items[a.id]} onChange={e => setItems(p => ({ ...p, [a.id]: e.target.value }))} className="flex-1 border rounded-lg px-2 py-1.5 text-sm">
                {DEV_ESTADOS.map(d => <option key={d.v} value={d.v}>{d.l}</option>)}
              </select>
            </div>
          ))}
        </div>
        <textarea value={nota} onChange={e => setNota(e.target.value)} placeholder="Observaciones (opcional)" className="w-full border rounded-lg px-3 py-2 text-sm mb-3" rows={2} />
        <div className="text-[11px] text-gray-500 mb-3">Los atriles que requieran reparación quedan en mantenimiento y no vuelven a ofrecerse automáticamente.</div>
        <div className="flex justify-end gap-2"><BtnGhost onClick={onClose}>Cancelar</BtnGhost><BtnPrimary disabled={busy} onClick={go}>Confirmar devolución</BtnPrimary></div>
      </div>
    </Overlay>
  )
}

// ════════════════════ CALENDARIO ════════════════════
function Calendario() {
  const [data, setData] = useState<any>(null)
  const [unidad, setUnidad] = useState(0)
  const [unidades, setUnidades] = useState<Unidad[]>([])
  useEffect(() => { api.get<Unidad[]>('/atriles/inventario').then(setUnidades).catch(() => {}) }, [])
  useEffect(() => {
    const p = new URLSearchParams(); if (unidad) p.set('unidad_id', String(unidad))
    api.get<any>(`/atriles/calendario?${p}`).then(setData).catch(() => {})
  }, [unidad])
  if (!data) return <div className="text-center text-gray-400 py-10">Cargando…</div>
  const evs = [...data.eventos].sort((a, b) => a.pickup_date.localeCompare(b.pickup_date))
  return (
    <div>
      <div className="flex items-center gap-2 mb-3">
        <span className="text-[12px] text-gray-500">Filtrar por atril:</span>
        <select value={unidad} onChange={e => setUnidad(Number(e.target.value))} className="border rounded-lg px-2 py-1.5 text-sm">
          <option value={0}>Ver todos</option>
          {unidades.map(u => <option key={u.id} value={u.id}>{u.codigo}</option>)}
        </select>
        <span className="ml-auto text-[12px] text-gray-400">{fmtDate(data.desde)} → {fmtDate(data.hasta)}</span>
      </div>
      {evs.length === 0 ? <div className="text-center text-gray-400 py-10">No hay préstamos ni bloqueos en el período.</div> : (
        <div className="flex flex-col gap-2">
          {evs.map((e: any) => (
            <div key={e.id} className="border rounded-xl p-3 flex flex-wrap items-center gap-x-4 gap-y-1">
              <span className="font-mono text-[12px] font-bold">{e.numero}</span>
              {e.estado === 'bloqueo' ? badge({ l: `Bloqueo · ${e.institution_name}`, c: '#9A3412', bg: '#FFEDD5' }) : badge(EST[e.estado])}
              <span className="font-semibold text-sm">{e.institution_name}</span>
              {e.nombre && e.estado !== 'bloqueo' ? <span className="text-[13px] text-gray-500">{e.nombre}</span> : null}
              <span className="text-[13px] text-gray-500">{e.atriles?.join(', ') || `${e.quantity} atril(es)`}</span>
              <span className="ml-auto text-[12px] whitespace-nowrap">
                <b style={{ color: '#1E40AF' }}>{fmtDate(e.pickup_date)} → {fmtDate(e.return_date)}</b>
                {e.buffer_hasta ? <span className="text-amber-600"> · prep. hasta {fmtDate(e.buffer_hasta)}</span> : null}
              </span>
            </div>
          ))}
        </div>
      )}
      <div className="flex gap-4 mt-3 text-[11px] text-gray-500">
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded" style={{ background: '#DBEAFE' }} /> Préstamo</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded" style={{ background: '#FEF3C7' }} /> Preparación (buffer)</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded" style={{ background: '#FFEDD5' }} /> Bloqueo</span>
      </div>
    </div>
  )
}

// ════════════════════ INVENTARIO ════════════════════
function Inventario({ canEdit, onChange }: { canEdit: boolean; onChange: () => void }) {
  const [units, setUnits] = useState<Unidad[]>([])
  const [bloqueos, setBloqueos] = useState<any[]>([])
  const [edit, setEdit] = useState<Unidad | null>(null)
  const [adding, setAdding] = useState(false)
  const [block, setBlock] = useState<Unidad | null>(null)
  const load = () => { api.get<Unidad[]>('/atriles/inventario').then(setUnits).catch(() => {}); api.get<any[]>('/atriles/bloqueos').then(setBloqueos).catch(() => {}) }
  useEffect(() => { load() }, [])
  const del = async (u: Unidad) => { if (!confirm(`¿Borrar ${u.codigo}?`)) return; try { await api.delete(`/atriles/inventario/${u.id}`); load(); onChange() } catch (e: any) { alert(e?.message) } }
  return (
    <div>
      <div className="flex items-center mb-3">
        <h3 className="font-semibold">Inventario de atriles <span className="text-gray-400 font-normal">({units.length})</span></h3>
        {canEdit && <button onClick={() => setAdding(true)} className="ml-auto flex items-center gap-1 text-sm font-semibold px-3 py-1.5 rounded-lg text-white" style={{ background: CORAL }}><Plus size={15} /> Agregar atril</button>}
      </div>
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2">
        {units.map(u => (
          <div key={u.id} className="border rounded-xl p-3 flex items-center gap-3">
            <div className="flex-1">
              <div className="font-mono font-bold">{u.codigo}</div>
              <div className="mt-1">{badge(EST_UNIDAD[u.estado])}</div>
              {u.observaciones ? <div className="text-[11px] text-gray-400 mt-1">{u.observaciones}</div> : null}
            </div>
            {canEdit && (
              <div className="flex flex-col gap-1">
                <button onClick={() => setBlock(u)} className="p-1.5 rounded hover:bg-gray-100" title="Bloquear"><Lock size={14} /></button>
                <button onClick={() => setEdit(u)} className="p-1.5 rounded hover:bg-gray-100" title="Editar"><Pencil size={14} /></button>
                <button onClick={() => del(u)} className="p-1.5 rounded hover:bg-gray-100 text-red-500" title="Borrar"><Trash2 size={14} /></button>
              </div>
            )}
          </div>
        ))}
      </div>

      {bloqueos.length > 0 && (
        <div className="mt-5">
          <h3 className="font-semibold mb-2">Bloqueos activos</h3>
          <div className="flex flex-col gap-1">
            {bloqueos.map(b => (
              <div key={b.id} className="flex items-center gap-2 text-[13px] border rounded-lg px-3 py-2">
                <span className="font-mono font-semibold">{b.codigo}</span>
                <span className="text-gray-500">{b.motivo}</span>
                <span className="text-gray-400">{fmtDate(b.desde)} → {fmtDate(b.hasta)}</span>
                {b.nota ? <span className="text-gray-400">· {b.nota}</span> : null}
                {canEdit && <button onClick={async () => { await api.delete(`/atriles/bloqueos/${b.id}`); load(); onChange() }} className="ml-auto text-red-500"><Trash2 size={14} /></button>}
              </div>
            ))}
          </div>
        </div>
      )}

      {(adding || edit) && <UnidadModal u={edit} onClose={() => { setAdding(false); setEdit(null) }} onDone={() => { setAdding(false); setEdit(null); load(); onChange() }} />}
      {block && <BloqueoModal u={block} onClose={() => setBlock(null)} onDone={() => { setBlock(null); load(); onChange() }} />}
    </div>
  )
}

function UnidadModal({ u, onClose, onDone }: { u: Unidad | null; onClose: () => void; onDone: () => void }) {
  const [codigo, setCodigo] = useState(u?.codigo || '')
  const [estado, setEstado] = useState(u?.estado || 'disponible')
  const [obs, setObs] = useState(u?.observaciones || '')
  const [busy, setBusy] = useState(false)
  const go = async () => {
    setBusy(true)
    try {
      if (u) await api.put(`/atriles/inventario/${u.id}`, { codigo, estado, observaciones: obs })
      else await api.post('/atriles/inventario', { codigo, estado, observaciones: obs })
      onDone()
    } catch (e: any) { alert(e?.message); setBusy(false) }
  }
  return (
    <Overlay onClose={onClose} narrow>
      <div className="p-5">
        <h3 className="font-bold text-lg mb-3">{u ? 'Editar atril' : 'Nuevo atril'}</h3>
        <label className="text-[12px] font-semibold text-gray-500">Código (vacío = automático)</label>
        <input value={codigo} onChange={e => setCodigo(e.target.value)} placeholder="ATRIL-009" className="w-full border rounded-lg px-3 py-2 text-sm mb-3 mt-1" />
        <label className="text-[12px] font-semibold text-gray-500">Estado</label>
        <select value={estado} onChange={e => setEstado(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm mb-3 mt-1">
          {Object.keys(EST_UNIDAD).map(k => <option key={k} value={k}>{EST_UNIDAD[k].l}</option>)}
        </select>
        <input value={obs} onChange={e => setObs(e.target.value)} placeholder="Observaciones" className="w-full border rounded-lg px-3 py-2 text-sm mb-3" />
        <div className="flex justify-end gap-2"><BtnGhost onClick={onClose}>Cancelar</BtnGhost><BtnPrimary disabled={busy} onClick={go}>Guardar</BtnPrimary></div>
      </div>
    </Overlay>
  )
}

function BloqueoModal({ u, onClose, onDone }: { u: Unidad; onClose: () => void; onDone: () => void }) {
  const [motivo, setMotivo] = useState('mantenimiento')
  const [desde, setDesde] = useState('')
  const [hasta, setHasta] = useState('')
  const [nota, setNota] = useState('')
  const [busy, setBusy] = useState(false)
  const go = async () => {
    if (!desde || !hasta) { alert('Indicá las fechas.'); return }
    setBusy(true)
    try { await api.post('/atriles/bloqueos', { unidad_id: u.id, motivo, desde, hasta, nota }); onDone() }
    catch (e: any) { alert(e?.message); setBusy(false) }
  }
  return (
    <Overlay onClose={onClose} narrow>
      <div className="p-5">
        <h3 className="font-bold text-lg mb-1">Bloquear {u.codigo}</h3>
        <p className="text-[12px] text-gray-500 mb-3">El atril no estará disponible en ese período.</p>
        <label className="text-[12px] font-semibold text-gray-500">Motivo</label>
        <select value={motivo} onChange={e => setMotivo(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm mb-3 mt-1">
          {MOTIVOS_BLOQUEO.map(m => <option key={m} value={m}>{m}</option>)}
        </select>
        <div className="grid grid-cols-2 gap-2 mb-3">
          <div><label className="text-[12px] font-semibold text-gray-500">Desde</label><input type="date" value={desde} onChange={e => setDesde(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm mt-1" /></div>
          <div><label className="text-[12px] font-semibold text-gray-500">Hasta</label><input type="date" value={hasta} onChange={e => setHasta(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm mt-1" /></div>
        </div>
        <input value={nota} onChange={e => setNota(e.target.value)} placeholder="Nota (opcional)" className="w-full border rounded-lg px-3 py-2 text-sm mb-3" />
        <div className="flex justify-end gap-2"><BtnGhost onClick={onClose}>Cancelar</BtnGhost><BtnPrimary disabled={busy} onClick={go}>Bloquear</BtnPrimary></div>
      </div>
    </Overlay>
  )
}

// ════════════════════ CONFIG ════════════════════
function Config({ canEdit }: { canEdit: boolean }) {
  const [cfg, setCfg] = useState<any>(null)
  const [feriado, setFeriado] = useState('')
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState(false)
  useEffect(() => { api.get<any>('/atriles/config').then(r => setCfg(r.data)).catch(() => {}) }, [])
  if (!cfg) return <div className="text-center text-gray-400 py-10">Cargando…</div>
  const set = (k: string, v: any) => setCfg((c: any) => ({ ...c, [k]: v }))
  const toggleDia = (d: number) => set('dias_laborales', cfg.dias_laborales.includes(d) ? cfg.dias_laborales.filter((x: number) => x !== d) : [...cfg.dias_laborales, d].sort())
  const addFeriado = () => { if (feriado && !cfg.feriados.includes(feriado)) { set('feriados', [...cfg.feriados, feriado].sort()); setFeriado('') } }
  const save = async () => { setBusy(true); try { await api.put('/atriles/config', { data: cfg }); setSaved(true); setTimeout(() => setSaved(false), 2000) } catch (e: any) { alert(e?.message) } finally { setBusy(false) } }
  return (
    <div className="max-w-xl flex flex-col gap-4">
      <Field label="Días hábiles entre préstamos (buffer de preparación)">
        <input type="number" min={0} max={10} value={cfg.buffer_dias} onChange={e => set('buffer_dias', Number(e.target.value))} disabled={!canEdit} className="w-24 border rounded-lg px-3 py-2 text-sm" />
      </Field>
      <Field label="Días laborales (para el cálculo del buffer)">
        <div className="flex gap-1 flex-wrap">
          {DOW.map((d, i) => (
            <button key={i} disabled={!canEdit} onClick={() => toggleDia(i)} className="px-3 py-1.5 rounded-lg border text-[13px] font-semibold"
              style={cfg.dias_laborales.includes(i) ? { background: CORAL, color: '#fff', borderColor: CORAL } : { background: '#fff', borderColor: '#E5E7EB' }}>{d}</button>
          ))}
        </div>
      </Field>
      <Field label="Feriados / días no laborables">
        <div className="flex gap-2 mb-2">
          <input type="date" value={feriado} onChange={e => setFeriado(e.target.value)} disabled={!canEdit} className="border rounded-lg px-3 py-2 text-sm" />
          <BtnGhost onClick={addFeriado}>Agregar</BtnGhost>
        </div>
        <div className="flex flex-wrap gap-1">
          {(cfg.feriados || []).map((f: string) => (
            <span key={f} className="inline-flex items-center gap-1 px-2 py-1 rounded-full bg-gray-100 text-[12px]">
              {fmtDate(f)} {canEdit && <button onClick={() => set('feriados', cfg.feriados.filter((x: string) => x !== f))}><X size={12} /></button>}
            </span>
          ))}
        </div>
      </Field>
      <Field label="Cantidad máxima por solicitud">
        <input type="number" min={1} value={cfg.max_por_solicitud} onChange={e => set('max_por_solicitud', Number(e.target.value))} disabled={!canEdit} className="w-24 border rounded-lg px-3 py-2 text-sm" />
      </Field>
      <Field label="Sucursal de retiro"><input value={cfg.sucursal_retiro} onChange={e => set('sucursal_retiro', e.target.value)} disabled={!canEdit} className="w-full border rounded-lg px-3 py-2 text-sm" /></Field>
      <Field label="Horario de retiro"><input value={cfg.horario_retiro} onChange={e => set('horario_retiro', e.target.value)} disabled={!canEdit} className="w-full border rounded-lg px-3 py-2 text-sm" /></Field>
      <Field label="Horario de devolución"><input value={cfg.horario_devolucion} onChange={e => set('horario_devolucion', e.target.value)} disabled={!canEdit} className="w-full border rounded-lg px-3 py-2 text-sm" /></Field>
      <Field label="Texto de condiciones"><textarea value={cfg.texto_condiciones} onChange={e => set('texto_condiciones', e.target.value)} disabled={!canEdit} rows={3} className="w-full border rounded-lg px-3 py-2 text-sm" /></Field>
      {canEdit && (
        <div className="flex items-center gap-3">
          <BtnPrimary disabled={busy} onClick={save}>Guardar configuración</BtnPrimary>
          {saved && <span className="text-green-600 text-sm flex items-center gap-1"><Check size={15} /> Guardado</span>}
        </div>
      )}
    </div>
  )
}

// ════════════════════ ESTADÍSTICAS ════════════════════
function Estadisticas() {
  const [st, setSt] = useState<any>(null)
  useEffect(() => { api.get<any>('/atriles/estadisticas').then(setSt).catch(() => {}) }, [])
  if (!st) return <div className="text-center text-gray-400 py-10">Cargando…</div>
  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <Tile label="Solicitudes" value={st.total} />
        <Tile label="Atriles prestados" value={st.atriles_prestados} />
        <Tile label="Instituciones" value={st.instituciones} />
        <Tile label="% Aprobadas" value={`${st.pct_aprobadas}%`} />
        <Tile label="Aprobadas" value={st.aprobadas} />
        <Tile label="Rechazadas" value={st.rechazadas} />
        <Tile label="Recurrentes" value={st.recurrentes} />
      </div>
      <StatList title="Préstamos por mes" data={st.por_mes} />
      <StatList title="Tipos de actividad" data={st.por_tipo} />
      {Object.keys(st.intereses || {}).length > 0 && <StatList title="Intereses adicionales detectados" data={st.intereses} />}
    </div>
  )
}
function StatList({ title, data }: { title: string; data: Record<string, number> }) {
  const entries = Object.entries(data || {}).sort((a, b) => b[1] - a[1])
  const max = Math.max(1, ...entries.map(e => e[1]))
  if (entries.length === 0) return null
  return (
    <div>
      <h3 className="font-semibold mb-2">{title}</h3>
      <div className="flex flex-col gap-1.5">
        {entries.map(([k, v]) => (
          <div key={k} className="flex items-center gap-2 text-[13px]">
            <span className="w-40 shrink-0 text-gray-600 truncate">{k}</span>
            <div className="flex-1 h-4 rounded bg-gray-100 overflow-hidden"><div className="h-full rounded" style={{ width: `${100 * v / max}%`, background: CORAL }} /></div>
            <span className="w-8 text-right font-semibold">{v}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

// ════════════════════ UI helpers ════════════════════
function Overlay({ children, onClose, narrow }: { children: React.ReactNode; onClose: () => void; narrow?: boolean }) {
  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-start sm:items-center justify-center p-2 sm:p-6 overflow-y-auto" onClick={onClose}>
      <div className={`bg-white rounded-2xl w-full ${narrow ? 'max-w-md' : 'max-w-3xl'} my-4 shadow-xl`} onClick={e => e.stopPropagation()}>
        {children}
      </div>
    </div>
  )
}
function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return <div><div className="text-[11px] font-bold uppercase tracking-wide text-gray-400 mb-2">{title}</div><div className="flex flex-col gap-1.5">{children}</div></div>
}
function Row({ k, v }: { k: string; v: string }) {
  return <div className="flex gap-2 text-[13px]"><span className="text-gray-400 w-32 shrink-0">{k}</span><span className="font-medium break-words">{v || '—'}</span></div>
}
function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <div><label className="text-[13px] font-semibold text-gray-700 block mb-1.5">{label}</label>{children}</div>
}
const BtnPrimary = ({ children, ...p }: any) => <button {...p} className="flex items-center gap-1.5 text-sm font-semibold px-4 py-2 rounded-lg text-white disabled:opacity-50" style={{ background: CORAL }}>{children}</button>
const BtnGhost = ({ children, ...p }: any) => <button {...p} className="flex items-center gap-1.5 text-sm font-semibold px-4 py-2 rounded-lg border hover:bg-gray-50">{children}</button>
const BtnDanger = ({ children, ...p }: any) => <button {...p} className="flex items-center gap-1.5 text-sm font-semibold px-4 py-2 rounded-lg text-white disabled:opacity-50" style={{ background: '#DC2626' }}>{children}</button>

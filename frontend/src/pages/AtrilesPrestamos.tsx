import { useEffect, useState } from 'react'
import { api } from '../api'
import {
  Presentation, RefreshCw, Search, X, Check, Ban, Truck, PackageCheck,
  CalendarDays, Settings, BarChart3, Plus, Trash2, AlertTriangle,
  MessageCircle, Hourglass, ChevronRight, Lock,
} from 'lucide-react'

const CORAL = '#C8603A'
const NAVY = '#070614'

const EST: Record<string, { l: string; c: string; bg: string }> = {
  pendiente:   { l: 'Pendiente',    c: '#92700A', bg: '#FEF9C3' },
  en_revision: { l: 'En revisión',  c: '#9A3412', bg: '#FFEDD5' },
  aprobada:    { l: 'Aprobada',     c: '#166534', bg: '#DCFCE7' },
  reservada:   { l: 'Aprobada',     c: '#166534', bg: '#DCFCE7' },
  entregada:   { l: 'Entregada',    c: '#1E40AF', bg: '#DBEAFE' },
  devuelta:    { l: 'Devuelta',     c: '#4B5563', bg: '#F3F4F6' },
  rechazada:   { l: 'Rechazada',    c: '#B91C1C', bg: '#FEE2E2' },
  cancelada:   { l: 'Cancelada',    c: '#374151', bg: '#E5E7EB' },
  lista_espera:{ l: 'Lista espera', c: '#6D28D9', bg: '#EDE9FE' },
  vencida:     { l: 'Vencida',      c: '#B91C1C', bg: '#FEE2E2' },
}
const MOTIVOS_RECHAZO = ['Sin disponibilidad', 'Tipo de solicitud no aplicable', 'Fechas incompatibles', 'Información insuficiente', 'Otro']
const MOTIVOS_BLOQUEO = ['mantenimiento', 'reparacion', 'limpieza', 'uso_interno', 'fuera_servicio']
const DOW = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']

interface Sol { id: number; numero: string; estado: string; nombre: string; phone: string; email: string
  institution_name: string; institution_role: string; activity_type: string; event_location: string
  event_description: string; event_date: string; pickup_date: string; return_date: string
  quantity: number; observaciones: string; additional_interest: string; source: string; created_at: string }
interface Dash { pendientes: number; activos: number; disponibles_hoy: number; prestados: number
  total_unidades: number; reservas_prox7: number; devoluciones_hoy: number; devoluciones_vencidas: number; alertas: string[] }

const badge = (m?: { l: string; c: string; bg: string }) => m
  ? <span className="inline-block px-2 py-0.5 rounded-full text-[11px] font-bold" style={{ color: m.c, background: m.bg }}>{m.l}</span> : null
const ddmm = (f: string) => !f ? '—' : f.split(' ')[0].split('-').reverse().slice(0, 2).join('/')
const fmtDate = (f: string) => !f ? '—' : f.split(' ')[0].split('-').reverse().join('/')

const FILTERS: [string, string][] = [
  ['todas', 'Todas'], ['pendiente', 'Pendientes'], ['en_revision', 'En revisión'], ['reservada', 'Aprobadas'],
  ['entregada', 'Entregadas'], ['devuelta', 'Devueltas'], ['vencida', 'Vencidas'], ['lista_espera', 'Lista espera'], ['rechazada', 'Rechazadas'],
]

export default function AtrilesPrestamos() {
  const [tab, setTab] = useState<'solicitudes' | 'calendario' | 'bloqueos' | 'config' | 'stats'>('solicitudes')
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

      {dash && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 mb-4">
          <Tile label="Pendientes" value={dash.pendientes} accent={dash.pendientes ? '#92700A' : undefined} />
          <Tile label="Préstamos activos" value={dash.activos} />
          <Tile label="Disponibles hoy" value={`${dash.disponibles_hoy}/${dash.total_unidades}`} />
          <Tile label="Prestados" value={dash.prestados} />
          <Tile label="Reservas 7 días" value={dash.reservas_prox7} />
          <Tile label="Dev. vencidas" value={dash.devoluciones_vencidas} accent={dash.devoluciones_vencidas ? '#B91C1C' : undefined} />
        </div>
      )}
      {dash?.alertas?.length ? (
        <div className="mb-4 rounded-lg border p-3 flex flex-col gap-1" style={{ background: '#FFFBEB', borderColor: '#FDE68A' }}>
          {dash.alertas.map((a, i) => <div key={i} className="flex items-center gap-2 text-[13px] text-amber-800"><AlertTriangle size={14} /> {a}</div>)}
        </div>
      ) : null}

      <div className="flex gap-1 border-b mb-4 overflow-x-auto">
        {([['solicitudes', 'Solicitudes', PackageCheck], ['calendario', 'Calendario', CalendarDays],
           ['bloqueos', 'Bloqueos', Lock], ['config', 'Configuración', Settings], ['stats', 'Estadísticas', BarChart3]] as const).map(([k, l, Icon]) => (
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
              <button key={k} onClick={() => setFilter(k)} className="px-3 py-1.5 rounded-full text-[12px] font-semibold border"
                style={filter === k ? { background: CORAL, color: '#fff', borderColor: CORAL } : { background: '#fff', color: '#4B5563', borderColor: '#E5E7EB' }}>{l}</button>
            ))}
          </div>
          <div className="relative mb-3 max-w-md">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input value={q} onChange={e => setQ(e.target.value)} onKeyDown={e => e.key === 'Enter' && loadSols()}
              placeholder="Buscar por nombre, institución, teléfono o N° de solicitud…" className="w-full pl-9 pr-3 py-2 border rounded-lg text-sm" />
          </div>
          {loading ? <div className="text-center text-gray-400 py-10">Cargando…</div> : (
            sols.length === 0 ? <div className="text-center text-gray-400 py-10">No hay solicitudes.</div> : (
              <>
                <div className="hidden lg:block overflow-x-auto border rounded-xl">
                  <table className="w-full text-sm">
                    <thead className="bg-gray-50 text-gray-500 text-[11px] uppercase">
                      <tr>{['N°', 'Cliente', 'Institución', 'Actividad', 'Evento', 'Retiro', 'Devol.', 'Cant.', 'Estado', ''].map(h =>
                        <th key={h} className="text-left px-3 py-2 font-semibold whitespace-nowrap">{h}</th>)}</tr>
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
                          <td className="px-3 py-2 text-center font-semibold">{s.quantity}</td>
                          <td className="px-3 py-2">{badge(EST[s.estado])}</td>
                          <td className="px-3 py-2 text-gray-400"><ChevronRight size={16} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="lg:hidden flex flex-col gap-2">
                  {sols.map(s => (
                    <button key={s.id} onClick={() => setSel(s.id)} className="text-left border rounded-xl p-3 bg-white">
                      <div className="flex items-center justify-between gap-2"><span className="font-mono text-[12px] font-bold">{s.numero}</span>{badge(EST[s.estado])}</div>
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
      {tab === 'bloqueos' && <Bloqueos canEdit={canEdit} onChange={loadDash} dash={dash} />}
      {tab === 'config' && <Config canEdit={canEdit} onSaved={loadDash} />}
      {tab === 'stats' && <Estadisticas />}

      {sel != null && <DetalleModal id={sel} onClose={() => setSel(null)} onChanged={refreshAll} canEdit={canEdit} />}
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

// ════════════════════ DETALLE / ACCIONES ════════════════════
function DetalleModal({ id, onClose, onChanged, canEdit }: { id: number; onClose: () => void; onChanged: () => void; canEdit: boolean }) {
  const [s, setS] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  const [sub, setSub] = useState<'none' | 'aprobar' | 'rechazar' | 'devolver'>('none')
  const load = () => api.get<any>(`/atriles/solicitudes/${id}`).then(setS).catch(() => {})
  useEffect(() => { load() }, [id])
  if (!s) return <Overlay onClose={onClose}><div className="p-10 text-center text-gray-400">Cargando…</div></Overlay>
  const disp = s.disponibilidad
  const act = async (fn: () => Promise<any>) => { setBusy(true); try { await fn(); await load(); onChanged() } catch (e: any) { alert(e?.message || 'Error') } finally { setBusy(false) } }
  const st = s.estado
  return (
    <Overlay onClose={onClose}>
      <div className="flex items-center justify-between px-5 py-3 border-b sticky top-0 bg-white z-10">
        <div className="flex items-center gap-3"><span className="font-mono font-bold">{s.numero}</span>{badge(EST[st])}</div>
        <button onClick={onClose} className="p-1.5 rounded hover:bg-gray-100"><X size={18} /></button>
      </div>
      <div className="p-5 grid md:grid-cols-2 gap-5">
        <Block title="Datos del solicitante">
          <Row k="Nombre" v={s.nombre} /><Row k="WhatsApp" v={s.phone} /><Row k="Email" v={s.email} />
          <Row k="Institución" v={s.institution_name} /><Row k="Cargo / vínculo" v={s.institution_role} />
        </Block>
        <Block title="Actividad">
          <Row k="Tipo" v={s.activity_type} /><Row k="Lugar" v={s.event_location} />
          <Row k="Fecha del evento" v={fmtDate(s.event_date)} /><Row k="Descripción" v={s.event_description} />
        </Block>
        <Block title="Préstamo solicitado">
          <Row k="Cantidad" v={`${s.quantity} atril(es)`} />
          <Row k="Retiro" v={`${fmtDate(s.pickup_date)}${s.pickup_time ? ' · ' + s.pickup_time : ''}`} />
          <Row k="Devolución" v={`${fmtDate(s.return_date)}${s.return_time ? ' · ' + s.return_time : ''}`} />
          <Row k="Observaciones" v={s.observaciones} />
          {s.terms_accepted ? <div className="text-[12px] text-green-700 flex items-center gap-1 mt-1"><Check size={13} /> Aceptó las condiciones{s.terms_version ? ` (${s.terms_version})` : ''}</div> : null}
        </Block>
        <Block title="Disponibilidad">
          {disp && (
            <div className="font-bold text-[15px]" style={{ color: disp.estado === 'ok' ? '#166534' : disp.estado === 'parcial' ? '#9A3412' : '#B91C1C' }}>
              {disp.estado === 'ok' ? `✓ Hay ${disp.disponibles} atriles disponibles para estas fechas.`
                : disp.estado === 'parcial' ? `⚠ Solo hay ${disp.disponibles} de ${disp.solicitados} atriles solicitados.`
                : '✕ No hay disponibilidad para este período.'}
            </div>
          )}
          {s.override_buffer ? <div className="text-[12px] text-amber-700 mt-2 flex items-center gap-1"><AlertTriangle size={13} /> Aprobada con override. {s.override_note}</div> : null}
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

      {canEdit && (
        <div className="px-5 py-3 border-t sticky bottom-0 bg-white flex flex-wrap gap-2 justify-end">
          {['pendiente', 'en_revision', 'lista_espera'].includes(st) && (<>
            <BtnGhost onClick={() => act(() => api.post(`/atriles/solicitudes/${id}/lista-espera`, {}))}><Hourglass size={14} /> Lista de espera</BtnGhost>
            <BtnDanger onClick={() => setSub('rechazar')}><Ban size={14} /> Rechazar</BtnDanger>
            <BtnPrimary disabled={busy} onClick={() => setSub('aprobar')}><Check size={14} /> Aprobar</BtnPrimary>
          </>)}
          {['reservada', 'aprobada'].includes(st) && (<>
            <BtnGhost onClick={() => act(() => api.post(`/atriles/solicitudes/${id}/cancelar`, {}))}>Cancelar</BtnGhost>
            <BtnPrimary disabled={busy} onClick={() => act(() => api.post(`/atriles/solicitudes/${id}/entregar`, {}))}><Truck size={14} /> Marcar entregado</BtnPrimary>
          </>)}
          {['entregada', 'vencida'].includes(st) && <BtnPrimary disabled={busy} onClick={() => setSub('devolver')}><PackageCheck size={14} /> Registrar devolución</BtnPrimary>}
          {['reservada', 'aprobada', 'entregada'].includes(st) && (
            <BtnGhost onClick={() => act(async () => { const m = await api.get<any>(`/atriles/solicitudes/${id}/mensaje`); window.open(`https://wa.me/${m.whatsapp}?text=${encodeURIComponent(m.texto)}`, '_blank') })}>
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
  const disp = s.disponibilidad
  const faltan = disp && disp.disponibles < s.quantity
  const [override, setOverride] = useState(false)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const go = async () => {
    setBusy(true)
    try { await api.post(`/atriles/solicitudes/${s.id}/aprobar`, { override, override_note: note }); onDone() }
    catch (e: any) { alert(e?.message || 'Error'); setBusy(false) }
  }
  return (
    <Overlay onClose={onClose} narrow>
      <div className="p-5">
        <h3 className="font-bold text-lg mb-1">Aprobar préstamo</h3>
        <div className="text-sm text-gray-500 mb-3">{s.nombre} · {s.institution_name} · <b>{s.quantity} atril(es)</b><br />
          Retiro {fmtDate(s.pickup_date)} → Devolución {fmtDate(s.return_date)}</div>
        {disp && (
          <div className="rounded-lg p-3 mb-3 text-[13px] font-semibold" style={{ background: faltan ? '#FFFBEB' : '#ECFDF5', color: faltan ? '#9A3412' : '#166534' }}>
            {faltan ? `⚠ Solo hay ${disp.disponibles} disponibles de ${s.quantity} solicitados para estas fechas.`
              : `✓ Hay ${disp.disponibles} atriles disponibles. Alcanza para los ${s.quantity} pedidos.`}
          </div>
        )}
        {faltan && (
          <label className="flex items-start gap-2 text-[13px] rounded-lg p-2 mb-2" style={{ background: '#FFFBEB', border: '1px solid #FDE68A' }}>
            <input type="checkbox" checked={override} onChange={e => setOverride(e.target.checked)} className="mt-0.5" />
            <span className="text-amber-800">Aprobar de todas formas (override): no hay disponibilidad suficiente.</span>
          </label>
        )}
        {override && <input value={note} onChange={e => setNote(e.target.value)} placeholder="Motivo del override (opcional)" className="w-full border rounded-lg px-3 py-2 text-sm mb-3" />}
        <div className="flex justify-end gap-2">
          <BtnGhost onClick={onClose}>Cancelar</BtnGhost>
          <BtnPrimary disabled={busy || (faltan && !override)} onClick={go}>Confirmar préstamo</BtnPrimary>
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
  const [nota, setNota] = useState('')
  const [rep, setRep] = useState(0)
  const [dias, setDias] = useState(7)
  const [busy, setBusy] = useState(false)
  const go = async () => {
    setBusy(true)
    try { await api.post(`/atriles/solicitudes/${s.id}/devolver`, { nota, reparacion_cantidad: rep, reparacion_dias: dias }); onDone() }
    catch (e: any) { alert(e?.message); setBusy(false) }
  }
  return (
    <Overlay onClose={onClose} narrow>
      <div className="p-5">
        <h3 className="font-bold text-lg mb-1">Registrar devolución</h3>
        <p className="text-[13px] text-gray-500 mb-3">{s.quantity} atril(es) de {s.nombre}.</p>
        <label className="text-[12px] font-semibold text-gray-500">¿Cuántos volvieron para reparación?</label>
        <div className="flex items-center gap-2 mb-1 mt-1">
          <input type="number" min={0} max={s.quantity} value={rep} onChange={e => setRep(Math.max(0, Math.min(s.quantity, Number(e.target.value))))} className="w-20 border rounded-lg px-3 py-2 text-sm" />
          {rep > 0 && <span className="text-[13px] text-gray-500">por</span>}
          {rep > 0 && <input type="number" min={1} value={dias} onChange={e => setDias(Number(e.target.value))} className="w-20 border rounded-lg px-3 py-2 text-sm" />}
          {rep > 0 && <span className="text-[13px] text-gray-500">días</span>}
        </div>
        <p className="text-[11px] text-gray-400 mb-3">Los que van a reparación quedan fuera del stock disponible por ese período (no se ofrecen automáticamente).</p>
        <textarea value={nota} onChange={e => setNota(e.target.value)} placeholder="Observaciones (opcional)" className="w-full border rounded-lg px-3 py-2 text-sm mb-3" rows={2} />
        <div className="flex justify-end gap-2"><BtnGhost onClick={onClose}>Cancelar</BtnGhost><BtnPrimary disabled={busy} onClick={go}>Confirmar devolución</BtnPrimary></div>
      </div>
    </Overlay>
  )
}

// ════════════════════ CALENDARIO ════════════════════
function Calendario() {
  const [data, setData] = useState<any>(null)
  useEffect(() => { api.get<any>('/atriles/calendario').then(setData).catch(() => {}) }, [])
  if (!data) return <div className="text-center text-gray-400 py-10">Cargando…</div>
  const evs = [...data.eventos].sort((a, b) => a.pickup_date.localeCompare(b.pickup_date))
  return (
    <div>
      <div className="flex items-center mb-3"><span className="ml-auto text-[12px] text-gray-400">{fmtDate(data.desde)} → {fmtDate(data.hasta)}</span></div>
      {evs.length === 0 ? <div className="text-center text-gray-400 py-10">No hay préstamos ni bloqueos en el período.</div> : (
        <div className="flex flex-col gap-2">
          {evs.map((e: any) => (
            <div key={e.id} className="border rounded-xl p-3 flex flex-wrap items-center gap-x-4 gap-y-1">
              <span className="font-mono text-[12px] font-bold">{e.numero}</span>
              {e.estado === 'bloqueo' ? badge({ l: `Bloqueo · ${e.institution_name}`, c: '#9A3412', bg: '#FFEDD5' }) : badge(EST[e.estado])}
              <span className="font-semibold text-sm">{e.institution_name}</span>
              {e.nombre && e.estado !== 'bloqueo' ? <span className="text-[13px] text-gray-500">{e.nombre}</span> : null}
              <span className="text-[13px] text-gray-500">{e.quantity} atril(es)</span>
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

// ════════════════════ BLOQUEOS ════════════════════
function Bloqueos({ canEdit, onChange, dash }: { canEdit: boolean; onChange: () => void; dash: Dash | null }) {
  const [bloqueos, setBloqueos] = useState<any[]>([])
  const [adding, setAdding] = useState(false)
  const load = () => api.get<any[]>('/atriles/bloqueos').then(setBloqueos).catch(() => {})
  useEffect(() => { load() }, [])
  return (
    <div>
      {dash && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
          <Tile label="Stock total" value={dash.total_unidades} />
          <Tile label="Disponibles hoy" value={dash.disponibles_hoy} />
          <Tile label="Prestados hoy" value={dash.prestados} />
        </div>
      )}
      <div className="flex items-center mb-3">
        <h3 className="font-semibold">Bloqueos de stock <span className="text-gray-400 font-normal">(mantenimiento, reparación, uso interno…)</span></h3>
        {canEdit && <button onClick={() => setAdding(true)} className="ml-auto flex items-center gap-1 text-sm font-semibold px-3 py-1.5 rounded-lg text-white" style={{ background: CORAL }}><Plus size={15} /> Nuevo bloqueo</button>}
      </div>
      {bloqueos.length === 0 ? <div className="text-gray-400 text-sm">No hay bloqueos cargados. El stock total se edita en Configuración.</div> : (
        <div className="flex flex-col gap-1">
          {bloqueos.map(b => (
            <div key={b.id} className="flex items-center gap-2 text-[13px] border rounded-lg px-3 py-2">
              <span className="font-bold">{b.cantidad} atril(es)</span>
              <span className="text-gray-500">{b.motivo}</span>
              <span className="text-gray-400">{fmtDate(b.desde)} → {fmtDate(b.hasta)}</span>
              {b.nota ? <span className="text-gray-400">· {b.nota}</span> : null}
              {canEdit && <button onClick={async () => { await api.delete(`/atriles/bloqueos/${b.id}`); load(); onChange() }} className="ml-auto text-red-500"><Trash2 size={14} /></button>}
            </div>
          ))}
        </div>
      )}
      {adding && <BloqueoModal onClose={() => setAdding(false)} onDone={() => { setAdding(false); load(); onChange() }} />}
    </div>
  )
}

function BloqueoModal({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [cantidad, setCantidad] = useState(1)
  const [motivo, setMotivo] = useState('mantenimiento')
  const [desde, setDesde] = useState('')
  const [hasta, setHasta] = useState('')
  const [nota, setNota] = useState('')
  const [busy, setBusy] = useState(false)
  const go = async () => {
    if (!desde || !hasta) { alert('Indicá las fechas.'); return }
    setBusy(true)
    try { await api.post('/atriles/bloqueos', { cantidad, motivo, desde, hasta, nota }); onDone() }
    catch (e: any) { alert(e?.message); setBusy(false) }
  }
  return (
    <Overlay onClose={onClose} narrow>
      <div className="p-5">
        <h3 className="font-bold text-lg mb-1">Nuevo bloqueo de stock</h3>
        <p className="text-[12px] text-gray-500 mb-3">Esos atriles no estarán disponibles en el período.</p>
        <div className="grid grid-cols-2 gap-2 mb-3">
          <div><label className="text-[12px] font-semibold text-gray-500">Cantidad</label><input type="number" min={1} value={cantidad} onChange={e => setCantidad(Number(e.target.value))} className="w-full border rounded-lg px-3 py-2 text-sm mt-1" /></div>
          <div><label className="text-[12px] font-semibold text-gray-500">Motivo</label>
            <select value={motivo} onChange={e => setMotivo(e.target.value)} className="w-full border rounded-lg px-3 py-2 text-sm mt-1">{MOTIVOS_BLOQUEO.map(m => <option key={m} value={m}>{m}</option>)}</select></div>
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
function Config({ canEdit, onSaved }: { canEdit: boolean; onSaved: () => void }) {
  const [cfg, setCfg] = useState<any>(null)
  const [feriado, setFeriado] = useState('')
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState(false)
  useEffect(() => { api.get<any>('/atriles/config').then(r => setCfg(r.data)).catch(() => {}) }, [])
  if (!cfg) return <div className="text-center text-gray-400 py-10">Cargando…</div>
  const set = (k: string, v: any) => setCfg((c: any) => ({ ...c, [k]: v }))
  const toggleDia = (d: number) => set('dias_laborales', cfg.dias_laborales.includes(d) ? cfg.dias_laborales.filter((x: number) => x !== d) : [...cfg.dias_laborales, d].sort())
  const addFeriado = () => { if (feriado && !cfg.feriados.includes(feriado)) { set('feriados', [...cfg.feriados, feriado].sort()); setFeriado('') } }
  const save = async () => { setBusy(true); try { await api.put('/atriles/config', { data: cfg }); setSaved(true); onSaved(); setTimeout(() => setSaved(false), 2000) } catch (e: any) { alert(e?.message) } finally { setBusy(false) } }
  return (
    <div className="max-w-xl flex flex-col gap-4">
      <Field label="Cantidad total de atriles (stock)">
        <input type="number" min={0} value={cfg.stock_total} onChange={e => set('stock_total', Number(e.target.value))} disabled={!canEdit} className="w-28 border rounded-lg px-3 py-2 text-sm" />
      </Field>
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
      <Field label="Cantidad máxima por solicitud"><input type="number" min={1} value={cfg.max_por_solicitud} onChange={e => set('max_por_solicitud', Number(e.target.value))} disabled={!canEdit} className="w-24 border rounded-lg px-3 py-2 text-sm" /></Field>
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
        <Tile label="Solicitudes" value={st.total} /><Tile label="Atriles prestados" value={st.atriles_prestados} />
        <Tile label="Instituciones" value={st.instituciones} /><Tile label="% Aprobadas" value={`${st.pct_aprobadas}%`} />
        <Tile label="Aprobadas" value={st.aprobadas} /><Tile label="Rechazadas" value={st.rechazadas} /><Tile label="Recurrentes" value={st.recurrentes} />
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
      <div className={`bg-white rounded-2xl w-full ${narrow ? 'max-w-md' : 'max-w-3xl'} my-4 shadow-xl`} onClick={e => e.stopPropagation()}>{children}</div>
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

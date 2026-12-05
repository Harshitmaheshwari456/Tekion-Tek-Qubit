import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { Bell, BellOff, Bus, CheckCircle2, ChevronDown, CreditCard, Lock, MessageCircle, Play, Send, ShieldCheck, Sparkles, UserRound, WifiOff, Info } from 'lucide-react'
import { useLive, useRO } from '../lib/store'
import { api, fmtTime, money } from '../lib/api'
import type { Alert, MpiCard, RO } from '../lib/types'
import { EtdWindow, Notice, RiskBadge, SpecGauge, StageRail } from '../components/ui'

const T = {
  en: {
    live: 'Live', stale: 'Last confirmed update', eta: 'Estimated ready window', promised: 'Promised', why: 'Why', approve: 'Approve repair', ask: 'Ask my advisor',
    decline: 'Not today', estimate: 'DMS-locked estimate', pulled: 'Pulled directly from dealership quote', verified: 'Checked against OEM specs', reviewed: 'Advisor reviewed',
    clip: 'Technician inspection clip', timeline: 'Service timeline', chat: 'Ask about your service', placeholder: 'e.g. Will it be ready before 5?', send: 'Send',
    confirm: 'Works for me', shuttle: 'Request shuttle', talk: 'Talk to advisor', pay: 'Pay with Tekion Pay', approved: 'Approved by you', declined: 'Declined',
    alerts: 'Updates', noalerts: 'No updates yet. We will text you as soon as something changes.', quiet: 'Queued for morning (quiet hours)', noconsent: 'Shown here only (SMS off)',
    sms: 'SMS updates', advisor: 'Advisor', techNote: 'Original technician note', handoff: 'Handed to advisor', suggestions: ['Will it be ready before 5?', 'Is this urgent for safety today?', 'What does R&R mean?', 'Can I get a discount?'],
    safety: 'Safety item', recommended: 'Recommended', info: 'For your information', partsWait: 'Waiting on part', shuttleOk: 'Shuttle requested. Your advisor will confirm shortly.',
  },
  es: {
    live: 'En vivo', stale: 'Última actualización confirmada', eta: 'Ventana estimada de entrega', promised: 'Prometido', why: 'Por qué', approve: 'Aprobar reparación', ask: 'Preguntar a mi asesor',
    decline: 'Hoy no', estimate: 'Presupuesto bloqueado del DMS', pulled: 'Tomado directamente de la cotización del concesionario', verified: 'Verificado con especificaciones OEM', reviewed: 'Revisado por asesor',
    clip: 'Video del técnico', timeline: 'Cronología del servicio', chat: 'Pregunte sobre su servicio', placeholder: 'ej. ¿Estará listo antes de las 5?', send: 'Enviar',
    confirm: 'Me funciona', shuttle: 'Solicitar transporte', talk: 'Hablar con asesor', pay: 'Pagar con Tekion Pay', approved: 'Aprobado por usted', declined: 'Rechazado',
    alerts: 'Novedades', noalerts: 'Sin novedades aún. Le avisaremos en cuanto algo cambie.', quiet: 'En cola para la mañana (horas de silencio)', noconsent: 'Solo aquí (SMS desactivado)',
    sms: 'Avisos SMS', advisor: 'Asesor', techNote: 'Nota original del técnico', handoff: 'Enviado al asesor', suggestions: ['¿Estará listo antes de las 5?', '¿Es urgente por seguridad hoy?', '¿Qué significa R&R?', '¿Hay descuento?'],
    safety: 'Seguridad', recommended: 'Recomendado', info: 'Para su información', partsWait: 'Esperando pieza', shuttleOk: 'Transporte solicitado. Su asesor confirmará en breve.',
  },
}

export default function CustomerView() {
  const { token } = useParams()
  const ro = useRO(token)
  const { shop, connected } = useLive()
  if (!ro) return <div className="min-h-full grid place-items-center text-ink-500">Loading your service link…</div>
  const lang = ro.customer.language
  const t = T[lang]
  const stale = !shop?.dms_online || !connected

  return (
    <div className="min-h-full bg-gradient-to-b from-brand-900 via-ink-900 to-ink-900 py-6 px-3">
      <div className="mx-auto max-w-[430px]">
        {/* phone frame */}
        <div className="rounded-[2.2rem] bg-white shadow-2xl overflow-hidden border-[6px] border-ink-900">
          <Header ro={ro} lang={lang} />
          <div className="px-4 pb-6 space-y-4">
            <div className="pt-4"><StageRail stage={ro.stage} lang={lang} /></div>

            {stale ? (
              <Notice tone="warn"><div className="flex items-center gap-1 font-semibold"><WifiOff size={14} /> {t.stale}: {fmtTime(ro.last_dms_sync)}</div>
                <div className="text-xs mt-0.5">{lang === 'es' ? 'Mostramos el último paso confirmado en lugar de adivinar.' : 'We show the last confirmed step instead of guessing progress.'}</div></Notice>
            ) : <EtdCard ro={ro} lang={lang} />}

            <AlertsList ro={ro} lang={lang} />
            {ro.mpi_cards.filter(c => c.status !== 'PENDING_ADVISOR' && c.status !== 'BLOCKED_MISMATCH').map(c => <DecisionCard key={c.id} ro={ro} card={c} lang={lang} />)}
            <Chat ro={ro} lang={lang} />
            <Timeline ro={ro} lang={lang} />
            <p className="text-center text-[10px] text-ink-300 pt-2">ServicePulse · {lang === 'es' ? 'Sin necesidad de app' : 'No app login needed'} · RO {ro.id}</p>
          </div>
        </div>
      </div>
    </div>
  )
}

function Header({ ro, lang }: { ro: RO; lang: 'en' | 'es' }) {
  const t = T[lang]
  return (
    <div className="bg-ink-900 text-white px-5 pt-5 pb-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-xs text-ink-300"><span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" /> {t.live} · {ro.vehicle.color}</div>
        <div className="flex items-center gap-1 bg-white/10 rounded-full p-0.5">
          {(['en', 'es'] as const).map(l => (
            <button key={l} onClick={() => api.language(ro.token, l)} className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold ${lang === l ? 'bg-white text-ink-900' : 'text-white/70'}`}>{l.toUpperCase()}</button>
          ))}
        </div>
      </div>
      <h1 className="text-xl font-extrabold mt-2">{ro.vehicle.display} <span className="text-ink-300 font-medium text-sm">· {ro.vehicle.year}</span></h1>
      <div className="text-sm text-ink-300">{ro.concern}</div>
      <div className="flex items-center justify-between mt-3 text-xs">
        <span className="flex items-center gap-1.5 text-ink-100"><UserRound size={13} /> {t.advisor}: <b>{ro.advisor}</b></span>
        <button onClick={() => api.consent(ro.token, !ro.customer.consent_sms)} className="flex items-center gap-1 text-ink-300 hover:text-white">
          {ro.customer.consent_sms ? <Bell size={13} className="text-emerald-400" /> : <BellOff size={13} />} {t.sms} {ro.customer.consent_sms ? 'on' : 'off'}
        </button>
      </div>
    </div>
  )
}

function EtdCard({ ro, lang }: { ro: RO; lang: 'en' | 'es' }) {
  const t = T[lang]
  const [open, setOpen] = useState(false)
  if (ro.stage === 'READY' || ro.stage === 'PICKED_UP') {
    return <div className="card p-4 bg-emerald-50 border-emerald-200">
      <div className="flex items-center gap-2 text-emerald-800 font-extrabold text-lg"><CheckCircle2 /> {lang === 'es' ? '¡Su vehículo está listo!' : 'Your vehicle is ready!'}</div>
      {ro.pay_link && <a className="btn-primary mt-3 w-full justify-center bg-emerald-600 hover:bg-emerald-700" href={ro.pay_link} target="_blank" rel="noreferrer"><CreditCard size={16} /> {t.pay}</a>}
    </div>
  }
  if (!ro.etd) return null
  return (
    <div className="card p-4 animate-slideIn">
      <div className="flex items-center justify-between"><span className="text-[11px] font-bold uppercase tracking-wider text-ink-500">{t.eta}</span><RiskBadge risk={ro.etd.risk} lang={lang} /></div>
      <div className="mt-1"><EtdWindow etd={ro.etd} lang={lang} /></div>
      {ro.parts_hold && <div className="mt-2 text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-2 py-1 inline-flex items-center gap-1"><Info size={12} /> {t.partsWait}: {ro.parts_hold.part} · ~{ro.parts_hold.eta_minutes} min</div>}
      <button onClick={() => setOpen(o => !o)} className="mt-2 text-xs text-brand-700 font-semibold flex items-center gap-1">{t.why} <ChevronDown size={12} className={`transition ${open ? 'rotate-180' : ''}`} /></button>
      {open && <ul className="mt-1 text-xs text-ink-700 space-y-1">{ro.etd.drivers.map((d, i) => <li key={i} className="flex gap-1.5"><span className="text-ink-300">•</span>{d}</li>)}
        <li className="text-[10px] text-ink-300 pt-1">{lang === 'es' ? 'Evaluado' : 'Evaluated'} {fmtTime(ro.etd.evaluated_at)} · {ro.etd.source}</li></ul>}
    </div>
  )
}

function AlertsList({ ro, lang }: { ro: RO; lang: 'en' | 'es' }) {
  const t = T[lang]
  const alerts = ro.alerts.filter(a => a.kind !== 'APPROVAL_NEEDED' || !ro.mpi_cards.some(c => c.status !== 'PENDING_ADVISOR'))
  if (!alerts.length) return null
  return <div className="space-y-2">{alerts.slice(0, 3).map(a => <AlertCard key={a.id} ro={ro} a={a} lang={lang} t={t} />)}</div>
}

function AlertCard({ ro, a, lang, t }: { ro: RO; a: Alert; lang: 'en' | 'es'; t: typeof T.en }) {
  const tone = a.kind === 'DELAY' ? 'border-orange-200 bg-orange-50' : a.kind === 'READY' ? 'border-emerald-200 bg-emerald-50' : 'border-brand-100 bg-brand-50'
  return (
    <div className={`rounded-2xl border p-3.5 animate-slideIn ${tone}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="font-bold text-sm">{lang === 'es' ? a.title_es : a.title_en}</div>
        <span className="text-[10px] text-ink-500 whitespace-nowrap">{fmtTime(a.created_at)}</span>
      </div>
      <p className="text-sm text-ink-700 mt-1">{lang === 'es' ? a.body_es : a.body_en}</p>
      {a.delivery !== 'SENT' && <div className="text-[10px] mt-1 text-ink-500 italic">{a.delivery === 'QUEUED_QUIET_HOURS' ? t.quiet : t.noconsent}</div>}
      {a.kind === 'DELAY' && !a.acknowledged && (
        <div className="flex gap-2 mt-3">
          <button className="btn-primary btn-sm flex-1 justify-center" onClick={() => api.alertAct(ro.token, a.id, 'CONFIRM')}><CheckCircle2 size={14} /> {t.confirm}</button>
          <button className="btn-ghost btn-sm flex-1 justify-center" onClick={() => api.alertAct(ro.token, a.id, 'SHUTTLE')}><Bus size={14} /> {t.shuttle}</button>
          <button className="btn-ghost btn-sm" onClick={() => api.alertAct(ro.token, a.id, 'ASK_ADVISOR')}><MessageCircle size={14} /></button>
        </div>
      )}
      {a.kind === 'DELAY' && a.acknowledged && <div className="text-xs mt-2 text-emerald-700 font-semibold flex items-center gap-1"><CheckCircle2 size={13} /> {a.customer_choice === 'SHUTTLE' ? t.shuttleOk : a.customer_choice === 'CONFIRM' ? (lang === 'es' ? 'Confirmado' : 'Confirmed') : t.handoff}</div>}
    </div>
  )
}

function DecisionCard({ ro, card, lang }: { ro: RO; card: MpiCard; lang: 'en' | 'es' }) {
  const t = T[lang]
  const [showNote, setShowNote] = useState(false)
  const [busy, setBusy] = useState(false)
  const sev = { CRITICAL: ['bg-rose-600', t.safety], RECOMMENDED: ['bg-amber-500', t.recommended], INFO: ['bg-ink-500', t.info] }[card.severity]
  const decided = card.status === 'APPROVED' || card.status === 'DECLINED'
  const decide = async (d: 'approve' | 'decline') => { setBusy(true); try { await api.decide(ro.token, card.id, d) } finally { setBusy(false) } }
  return (
    <div className="card overflow-hidden animate-slideIn">
      {/* clip */}
      <div className="relative bg-ink-900 aspect-[16/8] grid place-items-center text-white/80">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,rgba(47,91,234,.35),transparent_60%)]" />
        <div className="relative flex flex-col items-center gap-1"><div className="w-11 h-11 rounded-full bg-white/15 grid place-items-center backdrop-blur"><Play size={18} /></div><span className="text-[11px]">{t.clip} · 0:14</span></div>
        <span className={`absolute top-3 left-3 chip text-white ${sev[0]}`}>{sev[1]}</span>
        <span className="absolute bottom-3 right-3 mono text-[10px] text-white/60">{card.media_url}</span>
      </div>
      <div className="p-4">
        <div className="flex flex-wrap gap-1.5 text-[10px]">
          <span className="chip bg-emerald-50 text-emerald-700 border border-emerald-200"><ShieldCheck size={11} /> {t.verified}</span>
          {card.advisor_name && <span className="chip bg-brand-50 text-brand-700 border border-brand-100"><UserRound size={11} /> {t.reviewed}: {card.advisor_name}</span>}
        </div>
        <h3 className="font-extrabold text-lg mt-2">{card.title}</h3>
        <p className="text-sm text-ink-700 mt-1 leading-relaxed">{lang === 'es' ? card.explanation_es : card.explanation_en}</p>

        <div className="mt-3 divide-y divide-ink-100">{card.spec_checks.filter(c => c.verdict !== 'OK').map(c => <SpecGauge key={c.component} c={c} />)}</div>
        {card.spec_checks.some(c => c.verdict === 'OK') && <div className="text-xs text-emerald-700 mt-2 flex items-center gap-1"><CheckCircle2 size={13} /> {card.spec_checks.filter(c => c.verdict === 'OK').map(c => c.label).join(', ')} — {lang === 'es' ? 'dentro de especificación' : 'within spec'}</div>}

        <button onClick={() => setShowNote(s => !s)} className="mt-3 text-[11px] text-ink-500 flex items-center gap-1">{t.techNote} <ChevronDown size={11} className={showNote ? 'rotate-180' : ''} /></button>
        {showNote && <div className="mt-1 text-xs mono bg-ink-50 rounded-lg p-2 text-ink-700">“{card.raw_tech_note}”<div className="text-ink-500 mt-1">op-code: {card.raw_op_code}</div></div>}

        {card.quote && (
          <div className="mt-4 rounded-xl border border-ink-100 overflow-hidden">
            <div className="flex items-center justify-between px-3 py-2 bg-ink-50 text-[11px]"><span className="font-bold uppercase tracking-wider text-ink-500 flex items-center gap-1"><Lock size={11} /> {t.estimate}</span><span className="mono text-ink-500">{card.quote.dms_quote_id} · #{card.quote.locked_hash.slice(0, 6)}</span></div>
            <div className="px-3 py-2 text-xs space-y-1">
              {card.quote.lines.map((l, i) => <div key={i} className="flex justify-between text-ink-700"><span>{l.description}{l.kind === 'part' && l.qty > 1 ? ` ×${l.qty}` : ''}</span><span className="mono">{money(l.total)}</span></div>)}
            </div>
            <div className="flex items-center justify-between px-3 py-2.5 border-t border-ink-100"><span className="text-xs text-ink-500">{t.pulled}</span><span className="text-xl font-extrabold">{money(card.quote.total)}</span></div>
          </div>
        )}

        {!decided ? (
          <div className="grid grid-cols-[1fr_auto_auto] gap-2 mt-4">
            <button className="btn-primary justify-center" disabled={busy} onClick={() => decide('approve')}><CheckCircle2 size={16} /> {t.approve}</button>
            <button className="btn-ghost" disabled={busy} onClick={() => api.chat(ro.token, lang === 'es' ? '¿Puedo hablar con mi asesor sobre el precio?' : 'Can I talk to my advisor about the price?')}><UserRound size={16} /> {t.ask}</button>
            <button className="btn-ghost text-ink-500" disabled={busy} onClick={() => decide('decline')}>{t.decline}</button>
          </div>
        ) : (
          <div className={`mt-4 rounded-xl px-3 py-2 text-sm font-semibold flex items-center gap-2 ${card.status === 'APPROVED' ? 'bg-emerald-50 text-emerald-800' : 'bg-ink-50 text-ink-500'}`}>
            <CheckCircle2 size={16} /> {card.status === 'APPROVED' ? t.approved : t.declined} · {fmtTime(card.decided_at)} {card.advisor_name && <span className="text-ink-500 font-normal">· {t.advisor}: {card.advisor_name}</span>}
          </div>
        )}
      </div>
    </div>
  )
}

function Chat({ ro, lang }: { ro: RO; lang: 'en' | 'es' }) {
  const t = T[lang]
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const listRef = useRef<HTMLDivElement>(null)
  useEffect(() => { const el = listRef.current; if (el) el.scrollTop = el.scrollHeight }, [ro.chat.length])
  const send = async (q: string) => { if (!q.trim()) return; setBusy(true); setText(''); try { await api.chat(ro.token, q) } finally { setBusy(false) } }
  return (
    <div className="card p-4">
      <div className="flex items-center gap-2 text-sm font-bold"><Sparkles size={15} className="text-brand-600" /> {t.chat}</div>
      <div ref={listRef} className="mt-3 space-y-2 max-h-64 overflow-y-auto pr-1">
        {ro.chat.length === 0 && <div className="flex flex-wrap gap-1.5">{t.suggestions.map(s => <button key={s} onClick={() => send(s)} className="text-xs rounded-full border border-brand-100 bg-brand-50 text-brand-700 px-3 py-1 hover:bg-brand-100">{s}</button>)}</div>}
        {ro.chat.map(m => (
          <div key={m.id} className={`flex ${m.role === 'customer' ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm ${m.role === 'customer' ? 'bg-brand-600 text-white rounded-br-sm' : m.role === 'advisor' ? 'bg-emerald-50 border border-emerald-200 text-emerald-900 rounded-bl-sm' : 'bg-ink-50 text-ink-900 rounded-bl-sm'}`}>
              {m.role === 'advisor' && <div className="text-[10px] font-bold text-emerald-700 mb-0.5 flex items-center gap-1"><UserRound size={10} /> {ro.advisor}</div>}
              {m.text}
              {m.handoff && <div className="text-[10px] mt-1 text-amber-700 font-semibold">→ {t.handoff}</div>}
            </div>
          </div>
        ))}
      </div>
      <form className="flex gap-2 mt-3" onSubmit={e => { e.preventDefault(); send(text) }}>
        <input value={text} onChange={e => setText(e.target.value)} placeholder={t.placeholder} className="flex-1 rounded-xl border border-ink-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-100" />
        <button className="btn-primary px-3" disabled={busy || !text.trim()}><Send size={15} /></button>
      </form>
    </div>
  )
}

function Timeline({ ro, lang }: { ro: RO; lang: 'en' | 'es' }) {
  const t = T[lang]
  return (
    <div className="card p-4">
      <div className="text-sm font-bold">{t.timeline}</div>
      <ol className="mt-3 space-y-3">
        {[...ro.timeline].reverse().map((e, i) => (
          <li key={i} className="flex gap-3 text-sm">
            <div className="flex flex-col items-center"><span className={`w-2.5 h-2.5 rounded-full mt-1.5 ${i === 0 ? 'bg-brand-600 ring-4 ring-brand-100' : 'bg-emerald-500'}`} />{i < ro.timeline.length - 1 && <span className="flex-1 w-px bg-ink-100 mt-1" />}</div>
            <div className="flex-1 pb-1"><div className="flex justify-between"><span className="font-semibold">{lang === 'es' ? e.label_es : e.label_en}</span><span className="text-xs text-ink-500">{fmtTime(e.at)}</span></div><div className="text-xs text-ink-500">{lang === 'es' ? e.detail_es : e.detail_en}</div></div>
          </li>
        ))}
      </ol>
    </div>
  )
}

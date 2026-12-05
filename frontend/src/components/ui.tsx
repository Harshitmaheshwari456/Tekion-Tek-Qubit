import { AlertTriangle, CheckCircle2, Clock, ShieldCheck, Wrench, Sparkles, Car, ClipboardCheck, Package, Flag } from 'lucide-react'
import type { Etd, Stage, SpecCheck } from '../lib/types'
import { STAGES } from '../lib/types'
import { fmtTime } from '../lib/api'
import type { ReactNode } from 'react'

const STAGE_META: Record<Stage, { en: string; es: string; icon: ReactNode }> = {
  CHECK_IN: { en: 'Check-in', es: 'Registro', icon: <Car size={14} /> },
  BAY: { en: 'Bay', es: 'Bahía', icon: <Wrench size={14} /> },
  INSPECTION: { en: 'Inspection', es: 'Inspección', icon: <ClipboardCheck size={14} /> },
  AWAITING_APPROVAL: { en: 'Your review', es: 'Su revisión', icon: <Sparkles size={14} /> },
  PARTS_REPAIR: { en: 'Repair', es: 'Reparación', icon: <Package size={14} /> },
  QC: { en: 'QC & wash', es: 'Calidad', icon: <ShieldCheck size={14} /> },
  READY: { en: 'Ready', es: 'Listo', icon: <Flag size={14} /> },
  PICKED_UP: { en: 'Picked up', es: 'Recogido', icon: <CheckCircle2 size={14} /> },
}

export function StageRail({ stage, lang = 'en', compact = false }: { stage: Stage; lang?: 'en' | 'es'; compact?: boolean }) {
  const idx = Math.min(STAGES.indexOf(stage), STAGES.length - 1)
  return (
    <div className="flex items-center w-full">
      {STAGES.map((s, i) => {
        const done = i < idx, cur = i === idx
        return (
          <div key={s} className="flex items-center flex-1 last:flex-none">
            <div className="flex flex-col items-center relative">
              {cur && stage !== 'READY' && <span className="absolute w-7 h-7 rounded-full bg-brand-500/40 animate-pulseRing" />}
              <div className={`relative z-10 w-7 h-7 rounded-full grid place-items-center text-white transition
                ${done ? 'bg-emerald-500' : cur ? 'bg-brand-600 ring-4 ring-brand-100' : 'bg-ink-100 text-ink-300'}`}>
                {done ? <CheckCircle2 size={14} /> : STAGE_META[s].icon}
              </div>
              {!compact && <span className={`mt-1.5 text-[10px] font-semibold whitespace-nowrap ${cur ? 'text-brand-700' : done ? 'text-emerald-700' : 'text-ink-300'}`}>
                {STAGE_META[s][lang]}</span>}
            </div>
            {i < STAGES.length - 1 && <div className={`h-[3px] flex-1 mx-1 rounded ${i < idx ? 'bg-emerald-500' : 'bg-ink-100'} ${!compact ? '-mt-5' : ''}`} />}
          </div>
        )
      })}
    </div>
  )
}

const RISK_STYLE: Record<Etd['risk'], { label: string; es: string; cls: string; dot: string }> = {
  ON_TRACK: { label: 'On track', es: 'En horario', cls: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  WATCH: { label: 'Watching', es: 'Vigilando', cls: 'bg-amber-50 text-amber-700 border-amber-200', dot: 'bg-amber-400' },
  DELAY_RISK: { label: 'Delay risk', es: 'Riesgo de retraso', cls: 'bg-orange-50 text-orange-700 border-orange-200', dot: 'bg-orange-500' },
  DELAYED: { label: 'Running late', es: 'Retrasado', cls: 'bg-rose-50 text-rose-700 border-rose-200', dot: 'bg-rose-500' },
}

export function RiskBadge({ risk, lang = 'en' }: { risk: Etd['risk']; lang?: 'en' | 'es' }) {
  const s = RISK_STYLE[risk]
  return <span className={`chip border ${s.cls}`}><span className={`w-1.5 h-1.5 rounded-full ${s.dot} ${risk !== 'ON_TRACK' ? 'animate-pulse' : ''}`} />{lang === 'es' ? s.es : s.label}</span>
}

export function EtdWindow({ etd, lang = 'en' }: { etd: Etd; lang?: 'en' | 'es' }) {
  return (
    <div className="flex items-baseline gap-2">
      <Clock size={16} className="text-ink-500 translate-y-0.5" />
      <span className="text-2xl font-extrabold tracking-tight">{fmtTime(etd.window_start)}<span className="text-ink-300 mx-1">–</span>{fmtTime(etd.window_end)}</span>
      {etd.expected_slip_minutes > 0 && <span className="text-xs text-ink-500">({lang === 'es' ? 'prometido' : 'promised'} {fmtTime(etd.promise_time)})</span>}
    </div>
  )
}

const VERDICT: Record<SpecCheck['verdict'], { label: string; cls: string; bar: string }> = {
  BELOW_MINIMUM: { label: 'Below minimum', cls: 'text-rose-700 bg-rose-50 border-rose-200', bar: 'bg-rose-500' },
  NEAR_LIMIT: { label: 'Near limit', cls: 'text-amber-700 bg-amber-50 border-amber-200', bar: 'bg-amber-400' },
  OK: { label: 'Within spec', cls: 'text-emerald-700 bg-emerald-50 border-emerald-200', bar: 'bg-emerald-500' },
  MISMATCH: { label: 'Mismatch', cls: 'text-violet-700 bg-violet-50 border-violet-200', bar: 'bg-violet-500' },
}

export function SpecGauge({ c, showSpec = true }: { c: SpecCheck; showSpec?: boolean }) {
  const v = VERDICT[c.verdict]
  const minPct = Math.max(2, Math.min(100, ((c.monitor_spec - c.min_spec) / (c.new_spec - c.min_spec)) * 100))
  return (
    <div className="py-2">
      <div className="flex items-center justify-between text-sm">
        <span className="font-semibold flex items-center gap-1.5">{c.safety && <ShieldCheck size={13} className="text-ink-500" />}{c.label}</span>
        <span className="flex items-center gap-2"><span className="mono text-ink-700">{c.value}{c.unit}</span><span className={`chip border ${v.cls}`}>{v.label}</span></span>
      </div>
      <div className="relative h-2 mt-1.5 rounded-full bg-ink-100 overflow-hidden">
        <div className="absolute inset-y-0 left-0 bg-amber-100" style={{ width: `${minPct}%` }} />
        <div className={`absolute inset-y-0 left-0 rounded-full ${v.bar}`} style={{ width: `${c.verdict === 'MISMATCH' ? 100 : c.pct_life}%` }} />
      </div>
      {showSpec && <div className="flex justify-between text-[10px] text-ink-500 mt-1">
        <span>OEM min {c.min_spec}{c.unit}</span><span>replace-soon ≤ {c.monitor_spec}{c.unit}</span><span>new {c.new_spec}{c.unit}</span></div>}
    </div>
  )
}

export function Panel({ title, right, children, className = '' }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`card p-4 ${className}`}>
      {(title || right) && <header className="flex items-center justify-between mb-3"><h3 className="text-sm font-bold text-ink-700 uppercase tracking-wider">{title}</h3>{right}</header>}
      {children}
    </section>
  )
}

export function Notice({ tone, children }: { tone: 'warn' | 'ok' | 'info'; children: ReactNode }) {
  const cls = { warn: 'bg-amber-50 border-amber-200 text-amber-800', ok: 'bg-emerald-50 border-emerald-200 text-emerald-800', info: 'bg-brand-50 border-brand-100 text-brand-900' }[tone]
  return <div className={`rounded-xl border px-3 py-2 text-sm flex gap-2 items-start ${cls}`}>{tone === 'warn' ? <AlertTriangle size={16} className="mt-0.5 shrink-0" /> : <CheckCircle2 size={16} className="mt-0.5 shrink-0" />}<div>{children}</div></div>
}

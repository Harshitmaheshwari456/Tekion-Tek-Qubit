import { useEffect, useRef, useState } from 'react'
import { Activity, Car, CheckCircle2, FastForward, Mic, MicOff, Play, RotateCcw, Upload, Wifi, WifiOff, Zap } from 'lucide-react'
import { useLive } from '../lib/store'
import { api, fmtTime } from '../lib/api'
import type { RO } from '../lib/types'
import { EtdWindow, Panel, RiskBadge, StageRail } from '../components/ui'

// Rotor thickness specs differ per OEM, so presets use per-vehicle rotor readings (ok / near-new).
const ROTOR: Record<string, [string, string]> = { 'TOYOTA RAV4 2022': ['26.8', '27.5'], 'HONDA CR-V 2021': ['23.8', '24.6'], 'FORD F-150 2020': ['32.8', '33.6'] }
const presetsFor = (vehicleKey: string): Record<string, string> => {
  const [ok, nearNew] = ROTOR[vehicleKey] ?? ROTOR['TOYOTA RAV4 2022']
  return {
    'Brakes near limit (gated: > $500)': `Okay, front pads are at 2 millimeters, rotors measure ${ok} millimeters, tires at 6 thirty-seconds all around, battery tested 82 percent. Recommend front pads and rotors.`,
    'Safety critical (gated: below minimum)': `Front pads are down to 0.8 millimeters, metal on metal. Rotors ${ok} millimeters. Tires 5 thirty-seconds. Needs pads and rotors today.`,
    'Small item (auto-sends, under limit)': 'Cabin filter at 15 percent life, pretty dirty. Everything else looks good, pads 8 millimeters, tires 7 thirty-seconds.',
    'Transcription error (blocked: mismatch)': `Front pads at 24 millimeters, rotors ${ok} millimeters, tires 6 thirty-seconds.`,
    'All clear (info only)': `Pads 9 millimeters front and rear, rotors ${nearNew} millimeters, tires 8 thirty-seconds, battery 95 percent. Clean inspection.`,
  }
}

const EVENTS: { type: string; label: string; payload?: Record<string, unknown>; hint: string }[] = [
  { type: 'KEY_TAGGED', label: 'Key tagged', hint: 'Intake complete' },
  { type: 'BAY_DISPATCH', label: 'Bay dispatch', payload: { bay: 4, tech: 'J. Alvarez' }, hint: 'Assigned to tech bay' },
  { type: 'TECH_CLOCK_IN', label: 'Tech clock-in', hint: 'Noisy: debounced within 90s' },
  { type: 'TECH_CLOCK_OUT', label: 'Tech clock-out', hint: 'Noisy: debounced within 90s' },
  { type: 'PARTS_HOLD', label: 'Parts hold', payload: { part: 'Front rotor (OEM)', eta_minutes: 95, supplier: 'Regional PDC' }, hint: 'Triggers delay model' },
  { type: 'PARTS_ARRIVED', label: 'Parts arrived', hint: 'Clears hold' },
  { type: 'REPAIR_COMPLETE', label: 'Repair complete', hint: 'Moves to QC' },
  { type: 'QC_PASS', label: 'QC pass', hint: 'Wash & checkout' },
  { type: 'VEHICLE_READY', label: 'Vehicle ready', hint: 'Ready SMS + Tekion Pay link' },
]

export default function DealerView() {
  const { ros, shop } = useLive()
  const list = Object.values(ros)
  const [sel, setSel] = useState<string>('RO-48213')
  const ro = ros[sel]
  const fire = async (type: string, payload?: Record<string, unknown>) => { await api.event(sel, type, payload) }
  const running = shop?.scenarios_running.includes(sel) ?? false
  const script = ro ? scriptButton(ro, running) : null

  if (!shop) return <div className="p-8 text-ink-500">Connecting to ServicePulse…</div>
  return (
    <div className="p-6 grid grid-cols-12 gap-5 max-w-[1500px] mx-auto">
      {/* RO list */}
      <div className="col-span-3 space-y-3">
        <Panel title="Open repair orders" right={<span className="text-xs text-ink-500">{list.length} ROs</span>}>
          <div className="space-y-2">
            {list.map(r => (
              <button key={r.id} onClick={() => setSel(r.id)} className={`w-full text-left rounded-xl border p-3 transition ${sel === r.id ? 'border-brand-500 bg-brand-50' : 'border-ink-100 hover:bg-ink-50'}`}>
                <div className="flex justify-between items-center"><span className="font-bold text-sm flex items-center gap-1.5"><Car size={14} /> {r.vehicle.display}</span>{r.etd && <RiskBadge risk={r.etd.risk} />}</div>
                <div className="text-xs text-ink-500 mt-0.5">{r.id} · {r.customer.name} · {r.advisor}</div>
                <div className="mt-2"><StageRail stage={r.stage} compact /></div>
              </button>
            ))}
          </div>
        </Panel>
        <Panel title="Shop floor">
          <Slider label="Bays occupied" value={shop.bays_occupied} max={shop.bays_total} onChange={v => api.shopLoad({ bays_occupied: v })} />
          <Slider label="Techs available" value={shop.techs_available} max={shop.techs_on_shift} onChange={v => api.shopLoad({ techs_available: v })} />
          <div className="flex items-center justify-between mt-3 text-sm">
            <span className="flex items-center gap-1.5 font-semibold">{shop.dms_online ? <Wifi size={15} className="text-emerald-600" /> : <WifiOff size={15} className="text-rose-600" />} DMS link</span>
            <button className={`btn btn-sm ${shop.dms_online ? 'btn-danger' : 'btn-primary'}`} onClick={() => api.dms(shop.dms_online ? 'offline' : 'online')}>{shop.dms_online ? 'Simulate outage' : `Reconnect (${shop.queued_events} queued)`}</button>
          </div>
          <div className="flex items-center justify-between mt-3 text-sm">
            <span className="flex items-center gap-1.5 font-semibold"><FastForward size={15} /> Demo clock <span className="mono text-xs text-ink-500">{fmtTime(shop.now)}{shop.clock_offset_minutes ? ` (+${shop.clock_offset_minutes}m)` : ''}</span></span>
            <div className="flex gap-1">{[30, 60, 120].map(m => <button key={m} className="btn-ghost btn-sm" onClick={() => api.advance(m)}>+{m}m</button>)}</div>
          </div>
        </Panel>
        <Panel title="ETD model card">
          <div className="text-xs text-ink-700 space-y-1">
            <div>{shop.model_card.algorithm}</div>
            <div className="flex gap-3"><Stat k="rows" v={shop.model_card.training_rows} /><Stat k="acc" v={`${Math.round(shop.model_card.holdout_accuracy * 100)}%`} /><Stat k="MAE" v={`${shop.model_card.holdout_mae_minutes}m`} /></div>
            <div className="mt-2 space-y-1">{Object.entries(shop.model_card.feature_importance).sort((a, b) => b[1] - a[1]).slice(0, 5).map(([k, v]) => (
              <div key={k} className="flex items-center gap-2"><span className="w-36 truncate mono text-[10px]">{k}</span><div className="flex-1 h-1.5 bg-ink-100 rounded"><div className="h-full bg-brand-500 rounded" style={{ width: `${v * 100}%` }} /></div><span className="w-8 text-right text-[10px]">{Math.round(v * 100)}%</span></div>))}</div>
            <div className="text-[10px] text-ink-500 pt-1">{shop.model_card.blend}</div>
          </div>
        </Panel>
      </div>

      {/* Event controls */}
      <div className="col-span-5 space-y-3">
        {ro && <Panel title={`${ro.id} · ${ro.vehicle.display}`} right={<div className="flex gap-2">
          {script && <button className="btn-primary btn-sm" disabled={script.disabled} title={script.hint} onClick={() => api.scenario(ro.id)}>
            {running ? <span className="w-3 h-3 rounded-full border-2 border-white/40 border-t-white animate-spin" /> : <Play size={13} />} {script.label}</button>}
          <button className="btn-ghost btn-sm" onClick={() => api.reset()}><RotateCcw size={13} /> Reset</button></div>}>
          <StageRail stage={ro.stage} />
          <div className="grid grid-cols-3 gap-3 mt-5 text-xs">
            <Kpi label="Raw DMS events" v={ro.raw_event_count} />
            <Kpi label="Debounced (not sent)" v={ro.debounced_event_count} tone="amber" />
            <Kpi label="Customer updates" v={ro.timeline.length + ro.alerts.length} tone="green" />
          </div>
          {ro.etd && <div className="mt-4 rounded-xl bg-ink-50 p-3">
            <div className="flex items-center justify-between"><span className="text-[11px] font-bold uppercase text-ink-500">ETD risk model</span><RiskBadge risk={ro.etd.risk} /></div>
            <EtdWindow etd={ro.etd} />
            <div className="grid grid-cols-3 gap-2 mt-2 text-[11px]">
              <Stat k="P(delay)" v={ro.etd.delay_probability} /><Stat k="rules" v={ro.etd._rule_score ?? '-'} /><Stat k="ML" v={ro.etd._ml_prob ?? '-'} />
            </div>
            <ul className="mt-2 text-xs text-ink-700">{ro.etd.drivers.map((d, i) => <li key={i}>• {d}</li>)}</ul>
          </div>}
        </Panel>}

        <Panel title="Simulate Tekion ARC / DMS events" right={<span className="text-[10px] text-ink-500">POST /api/dealer/ros/{'{id}'}/events</span>}>
          <div className="grid grid-cols-3 gap-2">
            {EVENTS.map(e => <button key={e.type} onClick={() => fire(e.type, e.payload)} className="rounded-xl border border-ink-100 hover:border-brand-500 hover:bg-brand-50 p-2.5 text-left transition">
              <div className="text-sm font-semibold flex items-center gap-1"><Zap size={12} className="text-brand-600" /> {e.label}</div>
              <div className="text-[10px] text-ink-500 mt-0.5">{e.hint}</div>
            </button>)}
          </div>
        </Panel>

        {ro && <MpiUpload ro={ro} onFire={fire} />}
      </div>

      {/* Event log, fed by the server over the websocket */}
      <div className="col-span-4">
        <GatewayLog />
      </div>
    </div>
  )
}

// what the scripted-visit button should say for the RO's current point in the visit
function scriptButton(ro: RO, running: boolean) {
  if (running) return { label: 'Running…', disabled: true, hint: '' }
  const card = ro.mpi_cards[ro.mpi_cards.length - 1]
  switch (ro.stage) {
    case 'CHECK_IN': return { label: 'Run scripted visit', disabled: false, hint: 'Check-in → bay → inspection' }
    case 'BAY': case 'INSPECTION': case 'AWAITING_APPROVAL':
      if (card?.status === 'SENT_TO_CUSTOMER') return { label: 'Waiting for customer', disabled: true, hint: 'Approve or decline on the phone view' }
      return { label: 'Waiting for advisor', disabled: true, hint: 'Decide on the card in /advisor' }
    case 'PARTS_REPAIR': case 'QC': return { label: 'Continue scripted visit', disabled: false, hint: 'Parts → repair → QC → ready' }
    default: return { label: 'Visit complete', disabled: true, hint: 'Press Reset to run again' }
  }
}

function GatewayLog() {
  const { gateway } = useLive()
  const topRef = useRef<HTMLDivElement>(null)
  useEffect(() => { topRef.current?.scrollTo({ top: 0 }) }, [gateway.length])
  const color: Record<string, string> = { ok: 'text-ink-700', debounced: 'text-amber-700', queued: 'text-rose-700', info: 'text-brand-700', done: 'text-emerald-700 font-bold' }
  return (
    <Panel title="Gateway log" right={<span className="flex items-center gap-1 text-[10px] text-ink-500"><Activity size={12} /> {gateway.length} lines</span>} className="h-full">
      <div ref={topRef} className="mono text-[11px] space-y-1.5 max-h-[82vh] overflow-y-auto">
        {gateway.length === 0 && <div className="text-ink-300">Fire an event or run the scripted visit…</div>}
        {gateway.map((g, i) => (
          <div key={`${g.at}-${i}`} className={`flex gap-2 ${color[g.level] ?? ''} ${i === 0 ? 'animate-slideIn' : ''}`}>
            <span className="text-ink-300 shrink-0">{fmtTime(g.at)}</span>
            <span className="text-ink-500 shrink-0 w-16 truncate">{g.ro_id}</span>
            <span className="break-words">{g.level === 'done' && <CheckCircle2 size={11} className="inline mr-1 -mt-0.5" />}{g.text}</span>
          </div>
        ))}
      </div>
    </Panel>
  )
}

function MpiUpload({ ro, onFire }: { ro: RO; onFire: (t: string, p?: Record<string, unknown>) => Promise<void> }) {
  const PRESETS = presetsFor(ro.vehicle.key)
  const [text, setText] = useState(PRESETS[Object.keys(PRESETS)[0]])
  useEffect(() => { setText(presetsFor(ro.vehicle.key)[Object.keys(PRESETS)[0]]) }, [ro.vehicle.key])  // eslint-disable-line react-hooks/exhaustive-deps
  const [listening, setListening] = useState(false)
  const [preview, setPreview] = useState<{ checks: { label: string; value: number; unit: string; verdict: string }[]; severity: string } | null>(null)
  const supported = typeof window !== 'undefined' && ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window)

  useEffect(() => {
    const t = setTimeout(async () => { if (text.trim()) setPreview(await api.analyze(ro.vehicle.key, text) as typeof preview) }, 350)
    return () => clearTimeout(t)
  }, [text, ro.vehicle.key])

  const listen = () => {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const SR = (window as any).webkitSpeechRecognition || (window as any).SpeechRecognition
    const rec = new SR(); rec.lang = 'en-US'; rec.interimResults = true; rec.continuous = false
    let final = ''
    rec.onresult = (e: { resultIndex: number; results: { isFinal: boolean; 0: { transcript: string } }[] }) => {
      let interim = ''
      for (let i = e.resultIndex; i < e.results.length; i++) { if (e.results[i].isFinal) final += e.results[i][0].transcript; else interim += e.results[i][0].transcript }
      setText(final + interim)
    }
    rec.onend = () => setListening(false)
    rec.start(); setListening(true)
  }

  return (
    <Panel title="Technician MPI upload (voice note → spec check)" right={<span className="text-[10px] text-ink-500">{ro.vehicle.key}</span>}>
      <div className="flex flex-wrap gap-1.5 mb-2">{Object.entries(PRESETS).map(([k, v]) => <button key={k} onClick={() => setText(v)} className={`text-[11px] rounded-full border px-2.5 py-1 ${text === v ? 'bg-brand-600 text-white border-brand-600' : 'border-ink-100 hover:bg-ink-50'}`}>{k}</button>)}</div>
      <div className="relative">
        <textarea value={text} onChange={e => setText(e.target.value)} rows={3} className="w-full rounded-xl border border-ink-100 p-3 text-sm mono focus:outline-none focus:ring-2 focus:ring-brand-100" />
        {supported && <button onClick={listen} title="Dictate with your microphone (Chrome)" className={`absolute right-2 bottom-2 w-9 h-9 rounded-full grid place-items-center ${listening ? 'bg-rose-600 text-white animate-pulse' : 'bg-ink-900 text-white'}`}>{listening ? <MicOff size={15} /> : <Mic size={15} />}</button>}
      </div>
      {preview && <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
        {preview.checks.map((c, i) => <span key={i} className={`chip border ${{ BELOW_MINIMUM: 'bg-rose-50 text-rose-700 border-rose-200', NEAR_LIMIT: 'bg-amber-50 text-amber-700 border-amber-200', OK: 'bg-emerald-50 text-emerald-700 border-emerald-200', MISMATCH: 'bg-violet-50 text-violet-700 border-violet-200' }[c.verdict]}`}>{c.label} {c.value}{c.unit} · {c.verdict.replace('_', ' ')}</span>)}
        {preview.checks.length === 0 && <span className="text-ink-500">No measurements detected yet…</span>}
      </div>}
      <button className="btn-primary mt-3 w-full justify-center" onClick={() => onFire('MPI_MEDIA_UPLOAD', { transcript: text, media_url: 'tech-clip-front-brakes.mp4' })}><Upload size={15} /> Upload MPI clip + transcript</button>
      <p className="text-[11px] text-ink-500 mt-2 text-center">Creates the inspection card. Over $500, safety items and mismatches go to the Advisor queue; small items go straight to the customer. Works at any stage, no scripted visit needed.</p>
    </Panel>
  )
}

function Slider({ label, value, max, onChange }: { label: string; value: number; max: number; onChange: (v: number) => void }) {
  return <div className="mt-2"><div className="flex justify-between text-xs"><span className="font-semibold">{label}</span><span className="mono">{value}/{max}</span></div>
    <input type="range" min={0} max={max} value={value} onChange={e => onChange(+e.target.value)} className="w-full accent-brand-600" /></div>
}
function Kpi({ label, v, tone }: { label: string; v: number; tone?: 'amber' | 'green' }) {
  const c = tone === 'amber' ? 'text-amber-700 bg-amber-50' : tone === 'green' ? 'text-emerald-700 bg-emerald-50' : 'text-ink-900 bg-ink-50'
  return <div className={`rounded-xl p-3 ${c}`}><div className="text-2xl font-extrabold">{v}</div><div className="text-[10px] uppercase font-bold tracking-wider opacity-70">{label}</div></div>
}
function Stat({ k, v }: { k: string; v: string | number }) {
  return <div className="rounded-lg bg-white border border-ink-100 px-2 py-1"><div className="text-[9px] uppercase text-ink-500 font-bold">{k}</div><div className="mono text-xs font-semibold">{v}</div></div>
}

import { useEffect, useState } from 'react'
import { AlertTriangle, Ban, Bus, Inbox, Lock, MessageSquareReply, ScrollText, Send, ShieldAlert, ShieldCheck } from 'lucide-react'
import { useLive } from '../lib/store'
import { api, fmtTime, money } from '../lib/api'
import type { AuditEntry, InboxItem, MpiCard, RO } from '../lib/types'
import { Panel, RiskBadge, SpecGauge, StageRail } from '../components/ui'

const ADVISOR = 'Elena M.'

export default function AdvisorView() {
  const { ros, inbox, lastEvent } = useLive()
  const list = Object.values(ros)
  const pending = list.flatMap(r => r.mpi_cards.filter(c => c.status === 'PENDING_ADVISOR' || c.status === 'BLOCKED_MISMATCH').map(c => ({ ro: r, card: c })))
  const sent = list.flatMap(r => r.mpi_cards.filter(c => c.status !== 'PENDING_ADVISOR' && c.status !== 'BLOCKED_MISMATCH').map(c => ({ ro: r, card: c })))
  const [audit, setAudit] = useState<AuditEntry[]>([])
  const [auditRo, setAuditRo] = useState<string>('')
  useEffect(() => { api.audit(auditRo || undefined).then(a => setAudit(a as AuditEntry[])) }, [lastEvent, auditRo])

  return (
    <div className="p-6 grid grid-cols-12 gap-5 max-w-[1500px] mx-auto">
      <div className="col-span-5 space-y-3">
        <Panel title="Guardrail queue — needs your sign-off" right={<span className={`chip ${pending.length ? 'bg-rose-50 text-rose-700 border border-rose-200' : 'bg-emerald-50 text-emerald-700'}`}>{pending.length} waiting</span>}>
          {pending.length === 0 && <div className="text-sm text-ink-500 py-6 text-center">Nothing waiting. Estimates under the auto-send limit go straight to customers.</div>}
          <div className="space-y-3">{pending.map(({ ro, card }) => <ReviewCard key={card.id} ro={ro} card={card} />)}</div>
        </Panel>
        {sent.length > 0 && <Panel title="Sent / decided">
          <div className="space-y-2">{sent.map(({ ro, card }) => (
            <div key={card.id} className="flex items-center justify-between rounded-xl border border-ink-100 p-3 text-sm">
              <div><div className="font-semibold">{card.title} <span className="text-ink-500 font-normal">· {ro.vehicle.display}</span></div>
                <div className="text-xs text-ink-500">{card.quote ? money(card.quote.total) : '—'} · {card.advisor_name ? `released by ${card.advisor_name}` : 'auto-sent (under limit)'}</div></div>
              <span className={`chip border ${{ SENT_TO_CUSTOMER: 'bg-brand-50 text-brand-700 border-brand-100', APPROVED: 'bg-emerald-50 text-emerald-700 border-emerald-200', DECLINED: 'bg-ink-50 text-ink-500 border-ink-100' }[card.status as 'SENT_TO_CUSTOMER' | 'APPROVED' | 'DECLINED']}`}>{card.status.replace(/_/g, ' ')}</span>
            </div>))}</div>
        </Panel>}
      </div>

      <div className="col-span-3 space-y-3">
        <Panel title="Lane overview">
          <div className="space-y-2">{list.map(r => (
            <div key={r.id} className="rounded-xl border border-ink-100 p-3">
              <div className="flex justify-between items-center text-sm"><span className="font-bold">{r.vehicle.display}</span>{r.etd && <RiskBadge risk={r.etd.risk} />}</div>
              <div className="text-xs text-ink-500">{r.customer.name} · {r.customer.language.toUpperCase()} · SMS {r.customer.consent_sms ? 'on' : 'off'}{r.shuttle_requested && <span className="ml-1 text-amber-700 font-semibold">· shuttle</span>}</div>
              <div className="mt-2"><StageRail stage={r.stage} compact /></div>
            </div>))}</div>
        </Panel>
        <Panel title="Advisor inbox" right={<Inbox size={14} className="text-ink-500" />}>
          {inbox.filter(i => !i.resolved).length === 0 && <div className="text-sm text-ink-500 py-4 text-center">No handoffs. Routine questions are being answered automatically.</div>}
          <div className="space-y-2">{inbox.filter(i => !i.resolved).map(i => <InboxCard key={i.id} item={i} ro={ros[i.ro_id]} />)}</div>
        </Panel>
      </div>

      <div className="col-span-4">
        <Panel title="Audit trail" right={<div className="flex items-center gap-2"><select value={auditRo} onChange={e => setAuditRo(e.target.value)} className="text-xs border border-ink-100 rounded-lg px-2 py-1"><option value="">All ROs</option>{list.map(r => <option key={r.id} value={r.id}>{r.id}</option>)}</select><ScrollText size={14} className="text-ink-500" /></div>} className="h-full">
          <div className="max-h-[82vh] overflow-y-auto">
            <table className="w-full text-[11px]">
              <tbody>{audit.map(a => (
                <tr key={a.id} className="border-b border-ink-50 align-top">
                  <td className="py-1.5 pr-2 mono text-ink-500 whitespace-nowrap">{fmtTime(a.at)}</td>
                  <td className="py-1.5 pr-2 font-semibold whitespace-nowrap">{a.actor}</td>
                  <td className="py-1.5 pr-2"><span className={`mono ${a.action.includes('TAMPER') || a.action.includes('BLOCKED') ? 'text-rose-700' : a.action.startsWith('CUSTOMER') ? 'text-emerald-700' : a.action.includes('GROUPED') || a.action.includes('QUEUED') ? 'text-amber-700' : 'text-brand-700'}`}>{a.action}</span><div className="text-ink-500 break-words">{a.detail}</div></td>
                </tr>))}</tbody>
            </table>
          </div>
        </Panel>
      </div>
    </div>
  )
}

function ReviewCard({ ro, card }: { ro: RO; card: MpiCard }) {
  const [text, setText] = useState(card.explanation_en)
  const [busy, setBusy] = useState(false)
  const blocked = card.status === 'BLOCKED_MISMATCH'
  const edited = text !== card.explanation_en
  return (
    <div className={`rounded-2xl border p-4 ${blocked ? 'border-violet-300 bg-violet-50/40' : 'border-amber-200 bg-amber-50/40'}`}>
      <div className="flex items-start justify-between gap-2">
        <div><div className="font-extrabold">{card.title}</div><div className="text-xs text-ink-500">{ro.id} · {ro.vehicle.display} · {ro.customer.name} · op {card.raw_op_code}</div></div>
        <span className={`chip border ${card.severity === 'CRITICAL' ? 'bg-rose-50 text-rose-700 border-rose-200' : 'bg-amber-50 text-amber-700 border-amber-200'}`}>{card.severity}</span>
      </div>
      <ul className="mt-2 space-y-1">{card.advisor_hold_reasons.map((h, i) => <li key={i} className="text-xs flex items-center gap-1.5 font-semibold text-ink-700">{blocked ? <ShieldAlert size={13} className="text-violet-600" /> : <AlertTriangle size={13} className="text-amber-600" />} {h}</li>)}</ul>

      <div className="mt-3 grid grid-cols-2 gap-3">
        <div>
          <div className="text-[10px] font-bold uppercase text-ink-500 mb-1">Technician said</div>
          <div className="mono text-xs bg-white rounded-lg border border-ink-100 p-2 text-ink-700">“{card.raw_tech_note}”</div>
          <div className="text-[10px] font-bold uppercase text-ink-500 mt-2 mb-1">Extracted → OEM spec check</div>
          <div className="bg-white rounded-lg border border-ink-100 px-2 divide-y divide-ink-50">{card.spec_checks.map(c => <SpecGauge key={c.component} c={c} showSpec={false} />)}</div>
        </div>
        <div>
          <div className="text-[10px] font-bold uppercase text-ink-500 mb-1">Customer will read {edited && <span className="text-brand-700">(edited)</span>}</div>
          <textarea value={text} onChange={e => setText(e.target.value)} rows={7} className="w-full text-xs rounded-lg border border-ink-100 p-2 focus:outline-none focus:ring-2 focus:ring-brand-100" />
          {card.quote && <div className="mt-2 rounded-lg border border-ink-100 bg-white p-2 text-xs">
            <div className="flex items-center justify-between font-bold text-ink-500 uppercase text-[10px]"><span className="flex items-center gap-1"><Lock size={10} /> DMS price lock</span><span className="mono">{card.quote.dms_quote_id}</span></div>
            <div className="flex justify-between mt-1"><span>{card.quote.lines.length} lines · {card.quote.labor_hours}h labor</span><b>{money(card.quote.total)}</b></div>
            <div className="text-[10px] text-ink-500 mt-0.5">sha256 {card.quote.locked_hash} · explainer has no price access</div></div>}
        </div>
      </div>

      <div className="flex gap-2 mt-3">
        {!blocked && <button className="btn-primary flex-1 justify-center" disabled={busy} onClick={async () => { setBusy(true); try { await api.release(card.id, ADVISOR, edited ? text : undefined) } finally { setBusy(false) } }}><ShieldCheck size={15} /> Approve & send to customer</button>}
        {blocked && <div className="flex-1 text-xs text-violet-800 bg-violet-100 rounded-xl px-3 py-2 flex items-center gap-2"><Ban size={14} /> Auto-send blocked. Ask the tech to re-measure, then re-upload.</div>}
        <button className="btn-danger" disabled={busy} onClick={() => api.reject(card.id, ADVISOR, blocked ? 'Measurement mismatch; tech to re-measure' : 'Advisor declined to send')}>Reject</button>
      </div>
    </div>
  )
}

function InboxCard({ item, ro }: { item: InboxItem; ro?: RO }) {
  const [reply, setReply] = useState(item.kind === 'SHUTTLE' ? 'Shuttle is booked for you — it will leave from the service lane in about 15 minutes.' : item.kind === 'HANDOFF' ? "Hi, this is Elena. I can take $40 off the rotors today with our brake-service special, bringing it to $756.07. Want me to apply it?" : '')
  const icon = item.kind === 'SHUTTLE' ? <Bus size={14} className="text-amber-600" /> : <MessageSquareReply size={14} className="text-brand-600" />
  return (
    <div className="rounded-xl border border-ink-100 p-3">
      <div className="flex items-center justify-between text-xs"><span className="font-bold flex items-center gap-1.5">{icon} {item.kind} · {item.ro_id}</span><span className="text-ink-500">{fmtTime(item.at)}</span></div>
      <p className="text-xs text-ink-700 mt-1">{item.text}</p>
      {ro && <form className="flex gap-1.5 mt-2" onSubmit={async e => { e.preventDefault(); if (reply.trim()) { await api.reply(ro.id, ADVISOR, reply, item.id); setReply('') } }}>
        <input value={reply} onChange={e => setReply(e.target.value)} placeholder="Reply to customer…" className="flex-1 text-xs rounded-lg border border-ink-100 px-2 py-1.5 focus:outline-none focus:ring-2 focus:ring-brand-100" />
        <button className="btn-primary btn-sm"><Send size={12} /></button>
      </form>}
    </div>
  )
}

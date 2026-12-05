export type Stage = 'CHECK_IN' | 'BAY' | 'INSPECTION' | 'AWAITING_APPROVAL' | 'PARTS_REPAIR' | 'QC' | 'READY' | 'PICKED_UP'
export const STAGES: Stage[] = ['CHECK_IN', 'BAY', 'INSPECTION', 'AWAITING_APPROVAL', 'PARTS_REPAIR', 'QC', 'READY']

export interface SpecCheck {
  component: string; label: string; value: number; unit: string
  min_spec: number; monitor_spec: number; new_spec: number
  verdict: 'BELOW_MINIMUM' | 'NEAR_LIMIT' | 'OK' | 'MISMATCH'
  safety: boolean; pct_life: number; note: string; op_code: string
}
export interface PriceLine { kind: 'part' | 'labor' | 'tax' | 'fee'; description: string; qty: number; unit_price: number; total: number; source: string }
export interface Quote { op_code: string; lines: PriceLine[]; total: number; dms_quote_id: string; locked_hash: string; labor_hours: number }
export interface MpiCard {
  id: string; ro_id: string; op_code: string; title: string
  severity: 'CRITICAL' | 'RECOMMENDED' | 'INFO'
  spec_checks: SpecCheck[]; explanation_en: string; explanation_es: string
  raw_tech_note: string; raw_op_code: string; quote: Quote | null; media_url: string | null
  status: 'PENDING_ADVISOR' | 'SENT_TO_CUSTOMER' | 'APPROVED' | 'DECLINED' | 'BLOCKED_MISMATCH'
  advisor_hold_reasons: string[]; advisor_name: string | null; created_at: string; decided_at: string | null
  measurements_extracted: { component: string; value: number; unit: string | null; clause: string }[]
}
export interface Etd {
  promise_time: string; predicted_ready: string; window_start: string; window_end: string
  risk: 'ON_TRACK' | 'WATCH' | 'DELAY_RISK' | 'DELAYED'
  delay_probability: number; expected_slip_minutes: number; drivers: string[]; source: string; evaluated_at: string
  _ml_prob?: number; _rule_score?: number
}
export interface TimelineEntry { stage: Stage; at: string; label_en: string; label_es: string; detail_en: string; detail_es: string }
export interface Alert {
  id: string; kind: 'DELAY' | 'READY' | 'APPROVAL_NEEDED' | 'INFO'
  title_en: string; title_es: string; body_en: string; body_es: string
  actions: string[]; created_at: string; acknowledged: boolean; customer_choice: string | null
  delivery: 'SENT' | 'QUEUED_QUIET_HOURS' | 'SUPPRESSED_NO_CONSENT' | 'DEBOUNCED'
}
export interface ChatMessage { id: string; role: 'customer' | 'assistant' | 'advisor'; text: string; at: string; handoff: boolean; grounding: string[] }
export interface RO {
  id: string; token: string
  customer: { name: string; phone: string; language: 'en' | 'es'; consent_sms: boolean; quiet_hours: [number, number] }
  vehicle: { key: string; display: string; year: number; vin_last6: string; color: string }
  concern: string; advisor: string; opened_at: string; promise_time: string
  labor_hours_total: number; labor_hours_done: number; stage: Stage
  timeline: TimelineEntry[]; mpi_cards: MpiCard[]; alerts: Alert[]; chat: ChatMessage[]; etd: Etd | null
  parts_hold: { part: string; eta_minutes: number; supplier: string; since: string } | null
  last_dms_sync: string; raw_event_count: number; debounced_event_count: number; shuttle_requested: boolean; pay_link: string | null
}
export interface Shop {
  bays_total: number; bays_occupied: number; techs_on_shift: number; techs_available: number
  dms_online: boolean; queued_events: number; now: string; clock_offset_minutes: number; scenarios_running: string[]
  model_card: { algorithm: string; training_rows: number; holdout_accuracy: number; holdout_mae_minutes: number; features: string[]; feature_importance: Record<string, number>; blend: string; note: string }
}
export interface InboxItem { id: string; ro_id: string; at: string; kind: 'HANDOFF' | 'SHUTTLE' | 'QUESTION'; text: string; resolved: boolean }
export interface AuditEntry { id: number; ro_id: string; at: string; actor: string; action: string; detail: string }
export interface GatewayEntry { at: string; ro_id: string; text: string; level: 'ok' | 'debounced' | 'queued' | 'info' | 'done' }

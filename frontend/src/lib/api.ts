const BASE = import.meta.env.VITE_API_BASE ?? ''

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await fetch(BASE + path, {
    method, headers: { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`)
  return r.json()
}

export const api = {
  // customer
  decide: (token: string, cardId: string, decision: 'approve' | 'decline') => req('POST', `/api/c/${token}/cards/${cardId}/decide`, { decision }),
  alertAct: (token: string, alertId: string, action: string) => req('POST', `/api/c/${token}/alerts/${alertId}/act`, { action }),
  chat: (token: string, text: string) => req('POST', `/api/c/${token}/chat`, { text }),
  language: (token: string, language: 'en' | 'es') => req('POST', `/api/c/${token}/language`, { language }),
  consent: (token: string, consent_sms: boolean) => req('POST', `/api/c/${token}/consent`, { consent_sms }),
  // dealer
  event: (roId: string, type: string, payload?: Record<string, unknown>) => req('POST', `/api/dealer/ros/${roId}/events`, { type, payload }),
  shopLoad: (b: { bays_occupied?: number; techs_available?: number }) => req('POST', `/api/dealer/shop-load`, b),
  dms: (state: 'online' | 'offline') => req('POST', `/api/dealer/dms/${state}`),
  advance: (minutes: number) => req('POST', `/api/dealer/clock/advance/${minutes}`),
  scenario: (roId: string) => req('POST', `/api/dealer/scenario/${roId}`),
  reset: () => req('POST', `/api/dealer/reset`),
  analyze: (vehicle_key: string, transcript: string) => req('POST', `/api/dealer/analyze`, { vehicle_key, transcript }),
  // advisor
  release: (cardId: string, advisor: string, edited_en?: string) => req('POST', `/api/advisor/cards/${cardId}/release`, { advisor, edited_en }),
  reject: (cardId: string, advisor: string, reason: string) => req('POST', `/api/advisor/cards/${cardId}/reject`, { advisor, reason }),
  reply: (roId: string, advisor: string, text: string, inbox_id?: string) => req('POST', `/api/advisor/ros/${roId}/reply`, { advisor, text, inbox_id }),
  audit: (roId?: string) => req('GET', `/api/advisor/audit${roId ? `?ro_id=${roId}` : ''}`),
}

export const fmtTime = (iso?: string | null) => {
  if (!iso) return '—'
  const d = new Date(iso)
  return d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
}
export const money = (n: number) => n.toLocaleString('en-US', { style: 'currency', currency: 'USD' })

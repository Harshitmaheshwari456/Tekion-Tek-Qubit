import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import type { GatewayEntry, InboxItem, RO, Shop } from './types'

interface Live { ros: Record<string, RO>; shop: Shop | null; inbox: InboxItem[]; gateway: GatewayEntry[]; connected: boolean; lastEvent: number }
const Ctx = createContext<Live>({ ros: {}, shop: null, inbox: [], gateway: [], connected: false, lastEvent: 0 })

function wsUrl() {
  const base = import.meta.env.VITE_API_BASE as string | undefined
  if (base) return base.replace(/^http/, 'ws') + '/ws'
  const proto = location.protocol === 'https:' ? 'wss' : 'ws'
  return `${proto}://${location.host}/ws`
}

export function LiveProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<Live>({ ros: {}, shop: null, inbox: [], gateway: [], connected: false, lastEvent: 0 })
  const retry = useRef(0)

  useEffect(() => {
    let ws: WebSocket | null = null
    let closed = false
    const connect = () => {
      ws = new WebSocket(wsUrl())
      ws.onopen = () => { retry.current = 0; setState(s => ({ ...s, connected: true })) }
      ws.onmessage = (e) => {
        const m = JSON.parse(e.data)
        setState(s => {
          if (m.type === 'snapshot') {
            const ros: Record<string, RO> = {}
            for (const r of m.ros) ros[r.id] = r
            return { ...s, ros, shop: m.shop, inbox: m.inbox, gateway: m.gateway ?? [], lastEvent: Date.now() }
          }
          if (m.type === 'ro') return { ...s, ros: { ...s.ros, [m.ro.id]: m.ro }, lastEvent: Date.now() }
          if (m.type === 'shop') return { ...s, shop: m.shop, lastEvent: Date.now() }
          if (m.type === 'inbox') return { ...s, inbox: m.inbox, lastEvent: Date.now() }
          if (m.type === 'gateway') return { ...s, gateway: [m.entry, ...s.gateway].slice(0, 60), lastEvent: Date.now() }
          if (m.type === 'gateway_reset') return { ...s, gateway: [] }
          return s
        })
      }
      ws.onclose = () => {
        setState(s => ({ ...s, connected: false }))
        if (!closed) setTimeout(connect, Math.min(5000, 500 * 2 ** retry.current++))
      }
      ws.onerror = () => ws?.close()
    }
    connect()
    return () => { closed = true; ws?.close() }
  }, [])

  return <Ctx.Provider value={state}>{children}</Ctx.Provider>
}

export const useLive = () => useContext(Ctx)
export const useRO = (idOrToken: string | undefined): RO | undefined => {
  const { ros } = useLive()
  if (!idOrToken) return undefined
  return ros[idOrToken] ?? Object.values(ros).find(r => r.token === idOrToken)
}

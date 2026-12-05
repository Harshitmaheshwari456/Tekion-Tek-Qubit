import { BrowserRouter, Link, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { Activity, ExternalLink, Gauge, Smartphone, UserCog } from 'lucide-react'
import { LiveProvider, useLive } from './lib/store'
import CustomerView from './views/CustomerView'
import DealerView from './views/DealerView'
import AdvisorView from './views/AdvisorView'

function Nav() {
  const { connected, ros } = useLive()
  const loc = useLocation()
  if (loc.pathname.startsWith('/c/')) return null
  const link = 'flex items-center gap-2 px-4 py-2.5 rounded-lg text-[15px] font-semibold transition'
  return (
    <header className="sticky top-0 z-20 bg-white/80 backdrop-blur border-b border-ink-100">
      <div className="max-w-[1500px] mx-auto px-6 h-[72px] flex items-center justify-between">
        <Link to="/" className="flex items-center gap-2">
          <span className="w-10 h-10 rounded-xl bg-brand-600 grid place-items-center text-white"><Activity size={22} /></span>
          <span className="font-extrabold text-2xl tracking-tight">ServicePulse</span>
        </Link>
        <nav className="flex items-center gap-1">
          <NavLink to="/dealer" className={({ isActive }) => `${link} ${isActive ? 'bg-brand-50 text-brand-700' : 'text-ink-700 hover:bg-ink-50'}`}><Gauge size={18} /> Dealer simulator</NavLink>
          <NavLink to="/advisor" className={({ isActive }) => `${link} ${isActive ? 'bg-brand-50 text-brand-700' : 'text-ink-700 hover:bg-ink-50'}`}><UserCog size={18} /> Advisor</NavLink>
          {Object.values(ros)[0] && <a href={`/c/${Object.values(ros)[0].token}`} target="_blank" rel="noreferrer" className={`${link} text-ink-700 hover:bg-ink-50`}><Smartphone size={18} /> Customer view <ExternalLink size={13} /></a>}
          {!connected && <span className="ml-3 chip bg-rose-50 text-rose-700"><span className="w-1.5 h-1.5 rounded-full bg-rose-500" /> reconnecting</span>}
        </nav>
      </div>
    </header>
  )
}

function Home() {
  const { ros } = useLive()
  const list = Object.values(ros)
  return (
    <div className="max-w-5xl mx-auto px-6 py-14">
      <h1 className="text-5xl font-extrabold tracking-tight leading-[1.05]">Customers stop calling.<br /><span className="text-brand-600">Advisors stop typing.</span></h1>
      <p className="mt-5 text-lg text-ink-700 max-w-2xl">ServicePulse listens to live repair-order events, warns customers early when pickup is at risk, and turns technician findings into plain-language, OEM-spec-checked decisions with prices locked to the DMS.</p>
      <div className="grid md:grid-cols-3 gap-4 mt-10">
        <Tile to="/dealer" icon={<Gauge />} title="1 · Dealer simulator" body="Fire Tekion ARC / DMS events, upload a technician voice note, stress the shop floor, break the DMS link." />
        <Tile to="/advisor" icon={<UserCog />} title="2 · Advisor guardrails" body="Sign off safety-critical or high-value estimates, catch spec mismatches, answer handoffs, read the audit trail." />
        <Tile to={list[0] ? `/c/${list[0].token}` : '/'} icon={<Smartphone />} title="3 · Customer companion" body="No-app magic link. Live timeline, ETD window, decision card with Approve / Ask advisor, EN / ES, repair-aware Q&A." external />
      </div>
      <div className="mt-10 card p-5">
        <div className="text-xs font-bold uppercase tracking-wider text-ink-500 mb-3">Customer magic links (what the SMS contains)</div>
        <div className="grid md:grid-cols-3 gap-3">{list.map(r => (
          <a key={r.id} href={`/c/${r.token}`} target="_blank" rel="noreferrer" className="rounded-xl border border-ink-100 hover:border-brand-500 p-3 text-sm transition">
            <div className="font-bold">{r.vehicle.display}</div><div className="text-xs text-ink-500">{r.customer.name} · {r.id} · {r.customer.language.toUpperCase()}</div>
            <div className="mono text-[11px] text-brand-700 mt-1">/c/{r.token}</div>
          </a>))}</div>
      </div>
    </div>
  )
}

function Tile({ to, icon, title, body, external }: { to: string; icon: React.ReactNode; title: string; body: string; external?: boolean }) {
  const cls = 'card p-5 hover:border-brand-500 transition block'
  const inner = <><div className="w-10 h-10 rounded-xl bg-brand-50 text-brand-700 grid place-items-center">{icon}</div><div className="font-bold mt-3">{title}</div><p className="text-sm text-ink-500 mt-1">{body}</p></>
  return external ? <a href={to} target="_blank" rel="noreferrer" className={cls}>{inner}</a> : <Link to={to} className={cls}>{inner}</Link>
}

export default function App() {
  return (
    <LiveProvider>
      <BrowserRouter>
        <Nav />
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/dealer" element={<DealerView />} />
          <Route path="/advisor" element={<AdvisorView />} />
          <Route path="/c/:token" element={<CustomerView />} />
        </Routes>
      </BrowserRouter>
    </LiveProvider>
  )
}

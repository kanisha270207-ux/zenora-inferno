import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Bot,
  BrainCircuit,
  ChevronsLeft,
  Database,
  Flame,
  FlaskConical,
  History,
  LayoutDashboard,
  Lock,
  LogOut,
  Map,
  Menu,
  Route,
  Settings,
  ShieldCheck,
  Radar,
  ShieldHalf,
  Target,
  Users,
  X,
  BookOpenText,
  type LucideIcon,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { Avatar, Note, useToast } from '../components/ui'
import { useMe } from '../hooks'
import { message } from '../services/api'
import { signOutEverywhereHere } from '../services/firebase'
import type { Capability } from '../types'

/** Shown only while the app is putting its starter data back. Every page refreshes itself when that is done. */
function Preparing() {
  const qc = useQueryClient()
  const { data } = useQuery({
    queryKey: ['health'],
    queryFn: () => fetch('/api/health').then((r) => r.json() as Promise<{ data?: string }>),
    refetchInterval: (q) => (q.state.data?.data === 'preparing' ? 3000 : false),
  })
  const state = data?.data,
    before = useRef(state)
  useEffect(() => {
    if (before.current === 'preparing' && state === 'ready') qc.invalidateQueries()
    before.current = state
  }, [state, qc])
  if (state !== 'preparing' && state !== 'failed') return null
  return (
    <div className="mb-6">
      <Note tone={state === 'failed' ? 'error' : 'info'}>
        {state === 'failed'
          ? 'The starter data could not be loaded. Close the app and start it again.'
          : 'Loading datasets and training the models. This takes about two minutes and happens once.'}
      </Note>
    </div>
  )
}

type Item = [to: string, label: string, icon: LucideIcon, need?: Capability]
const NAV: [string, Item[]][] = [
  [
    'Situation',
    [
      ['/', 'Overview', LayoutDashboard],
      ['/blazewatch', 'BLAZEWATCH', Radar],
      ['/map', 'Fire map', Map],
      ['/predictions', 'AI Prediction Centre', BrainCircuit],
    ],
  ],
  [
    'Simulate',
    [
      ['/engine', 'INFERNO ENGINE', Flame],
      ['/lab', 'INFERNO LAB', FlaskConical, 'experiment'],
    ],
  ],
  [
    'Contain',
    [
      ['/containment', 'Containment Intelligence', ShieldHalf],
      ['/strategies', 'Strategy Optimisation', Route],
    ],
  ],
  [
    'Evidence',
    [
      ['/datasets', 'Dataset Explorer', Database],
      ['/models', 'Model Evaluation', Target],
      ['/research', 'Research Centre', BookOpenText, 'analytics'],
      ['/history', 'Experiment History', History],
    ],
  ],
  ['Assist', [['/copilot', 'ZENORA AI COPILOT', Bot]]],
]

export default function AppLayout() {
  const me = useMe().data!
  const [open, setOpen] = useState(false)
  const [slim, setSlim] = useState(() => {
    try {
      return localStorage.getItem('zenora-slim') === '1'
    } catch {
      return false
    }
  })
  const loc = useLocation(),
    nav = useNavigate(),
    qc = useQueryClient(),
    toast = useToast()
  useEffect(() => {
    setOpen(false)
    window.scrollTo(0, 0)
  }, [loc.pathname])
  useEffect(() => {
    const f = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    window.addEventListener('keydown', f)
    return () => window.removeEventListener('keydown', f)
  }, [])
  const toggle = () => {
    setSlim(!slim)
    try {
      localStorage.setItem('zenora-slim', slim ? '0' : '1')
    } catch {
      /* private mode */
    }
  }
  const out = async () => {
    try {
      await signOutEverywhereHere()
      qc.clear()
      nav('/login', { replace: true })
    } catch (e) {
      toast(message(e), 'error')
    }
  }
  const account: Item[] = [
    ...(me.capabilities.includes('team') && me.organisation ? [['/team', 'Team', Users] as Item] : []),
    ...(me.capabilities.includes('admin') ? [['/admin', 'Administration', ShieldCheck] as Item] : []),
    ['/settings', 'Settings', Settings],
  ]
  const hide = slim ? 'lg:hidden' : ''
  const link = ([to, label, I, need]: Item) => (
    <NavLink
      key={to}
      to={to}
      end={to === '/'}
      title={slim ? label : undefined}
      className={({ isActive }) =>
        `relative flex min-h-9 items-center gap-3 rounded-lg px-3 transition-colors ${slim ? 'lg:justify-center lg:px-0' : ''} ${isActive ? 'bg-forest font-semibold text-cream before:absolute before:inset-y-2 before:left-0 before:w-1 before:rounded-r before:bg-peach' : 'text-cream/75 hover:bg-forest/60 hover:text-cream'}`
      }
    >
      <I className="size-[19px] shrink-0" aria-hidden />
      <span className={`flex-1 ${hide}`}>{label}</span>
      {need && !me.capabilities.includes(need) && (
        <Lock className={`size-3.5 opacity-60 ${hide}`} aria-label="Not in your account type" />
      )}
    </NavLink>
  )
  const org = me.organisation?.name
  return (
    <div
      className={`min-h-dvh lg:grid ${slim ? 'lg:grid-cols-[76px_minmax(0,1fr)]' : 'lg:grid-cols-[268px_minmax(0,1fr)]'}`}
    >
      <a
        href="#main"
        className="sr-only z-[3000] rounded-lg bg-forest px-4 py-2 text-cream focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Skip to content
      </a>
      <header className="sticky top-0 z-[1100] flex items-center justify-between bg-pine px-4 py-2.5 text-cream lg:hidden">
        <Link to="/" className="flex items-center gap-2.5">
          <img src="/icon-64.png" alt="" className="size-9 rounded-lg" />
          <span className="font-display text-lg">Zenora Inferno</span>
        </Link>
        <button aria-label="Open menu" aria-expanded={open} onClick={() => setOpen(true)} className="p-2">
          <Menu />
        </button>
      </header>
      {open && (
        <button
          aria-label="Close menu"
          className="fixed inset-0 z-[1150] bg-pine/60 lg:hidden"
          onClick={() => setOpen(false)}
        />
      )}
      <aside
        className={`fixed inset-y-0 left-0 z-[1200] flex w-[284px] flex-col bg-pine px-3 py-4 text-cream transition-transform duration-200 lg:sticky lg:top-0 lg:h-dvh lg:w-auto lg:translate-x-0 ${open ? '' : 'invisible -translate-x-full lg:visible'}`}
      >
        <div className="mb-3 flex shrink-0 items-center gap-3 px-1">
          <Link to="/" className="flex min-w-0 items-center gap-3">
            <img src="/icon-192.png" alt="" className={`shrink-0 rounded-xl ${slim ? 'size-11' : 'size-14'}`} />
            <span className={`leading-tight ${hide}`}>
              <span className="block font-display text-[1.3rem]">Zenora Inferno</span>
            </span>
          </Link>
          <button aria-label="Close menu" onClick={() => setOpen(false)} className="ml-auto p-1.5 lg:hidden">
            <X className="size-5" />
          </button>
        </div>
        <nav aria-label="Main" className="-mx-3 min-h-0 flex-1 space-y-3 overflow-y-auto px-3 pt-1">
          {NAV.map(([group, items]) => (
            <div key={group}>
              <p className={`mb-1 px-3 text-[0.82rem] text-sage ${hide}`}>{group}</p>
              {slim && <hr className="mx-3 mb-2 hidden border-forest lg:block" />}
              <div className="space-y-0.5">{items.map(link)}</div>
            </div>
          ))}
        </nav>
        <div className="mt-2 shrink-0 space-y-0.5 border-t border-forest pt-2">
          {account.map(link)}
          <button
            onClick={toggle}
            className={`hidden min-h-9 w-full items-center gap-3 rounded-lg px-3 text-cream/75 hover:bg-forest/60 hover:text-cream lg:flex ${slim ? 'justify-center px-0' : ''}`}
            aria-label={slim ? 'Expand menu' : undefined}
          >
            <ChevronsLeft className={`size-[19px] transition-transform ${slim ? 'rotate-180' : ''}`} aria-hidden />
            {!slim && 'Collapse menu'}
          </button>
          <div
            className={`mt-2 flex items-center gap-2.5 rounded-lg bg-forest/50 p-2 ${slim ? 'lg:flex-col lg:bg-transparent lg:p-0' : ''}`}
          >
            <Link to="/settings" aria-label="Your profile" className="flex min-w-0 flex-1 items-center gap-2.5">
              <Avatar user={me} />
              <span className={`min-w-0 leading-tight ${hide}`}>
                <span className="block truncate font-semibold">{me.full_name}</span>
                <span className="block truncate text-[0.85rem] text-sage capitalize">
                  {org ? <span className="normal-case">{org}</span> : me.account_type}
                </span>
              </span>
            </Link>
            <button
              onClick={out}
              aria-label="Sign out"
              title="Sign out"
              className="rounded-lg p-2 text-cream/75 hover:bg-forest hover:text-cream"
            >
              <LogOut className="size-[18px]" />
            </button>
          </div>
        </div>
      </aside>
      <main
        id="main"
        tabIndex={-1}
        className="mx-auto w-full max-w-[1480px] min-w-0 px-4 py-6 outline-none sm:px-7 lg:px-10 lg:py-9"
      >
        <Preparing />
        <Outlet />
      </main>
    </div>
  )
}

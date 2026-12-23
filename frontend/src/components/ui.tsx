import { AlertTriangle, CheckCircle2, ChevronDown, Eye, EyeOff, Info, Loader2, Lock, X } from 'lucide-react'
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
} from 'react'
import { Link } from 'react-router-dom'
import { useCan, useMe, useTitle } from '../hooks'
import { message } from '../services/api'
import { PROVENANCE } from '../services/format'
import type { Capability } from '../types'

export function Button({
  variant = 'primary',
  size,
  busy,
  children,
  className = '',
  disabled,
  ...p
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'quiet' | 'danger'
  size?: 'sm'
  busy?: boolean
}) {
  return (
    <button
      type="button"
      className={`btn btn-${variant} ${size ? 'btn-sm' : ''} ${className}`}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      {...p}
    >
      {busy && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  )
}

export function Field({
  label,
  hint,
  error,
  children,
}: {
  label: string
  hint?: ReactNode
  error?: string | null
  children: (p: { id: string; 'aria-describedby'?: string; 'aria-invalid'?: boolean }) => ReactNode
}) {
  const id = useId()
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block font-semibold">
        {label}
      </label>
      {children({
        id,
        'aria-describedby': hint || error ? `${id}-d` : undefined,
        'aria-invalid': !!error || undefined,
      })}
      {(error || hint) && (
        <p id={`${id}-d`} className={`text-[0.87rem] ${error ? 'text-ember' : 'text-moss'}`}>
          {error || hint}
        </p>
      )}
    </div>
  )
}
export const TextField = ({
  label,
  hint,
  error,
  ...p
}: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: ReactNode; error?: string | null }) => (
  <Field label={label} hint={hint} error={error}>
    {(a) => <input className="input" {...a} {...p} />}
  </Field>
)
export const SelectField = ({
  label,
  hint,
  children,
  ...p
}: SelectHTMLAttributes<HTMLSelectElement> & { label: string; hint?: ReactNode }) => (
  <Field label={label} hint={hint}>
    {(a) => (
      <select className="input" {...a} {...p}>
        {children}
      </select>
    )}
  </Field>
)

export function PasswordField({
  label,
  ...p
}: InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string | null; hint?: ReactNode }) {
  const [show, setShow] = useState(false)
  const { hint, error, ...rest } = p
  return (
    <Field label={label} hint={hint} error={error}>
      {(a) => (
        <div className="relative">
          <input className="input pr-11" type={show ? 'text' : 'password'} {...a} {...rest} />
          <button
            type="button"
            onClick={() => setShow(!show)}
            aria-label={show ? 'Hide password' : 'Show password'}
            aria-pressed={show}
            className="absolute inset-y-0 right-0 grid w-11 place-items-center text-moss hover:text-ink"
          >
            {show ? <EyeOff className="size-[18px]" /> : <Eye className="size-[18px]" />}
          </button>
        </div>
      )}
    </Field>
  )
}

export function Slider({
  label,
  value,
  onChange,
  min,
  max,
  step = 1,
  format,
}: {
  label: string
  value: number
  onChange: (v: number) => void
  min: number
  max: number
  step?: number
  format: (v: number) => string
}) {
  const id = useId()
  return (
    <div>
      <div className="flex justify-between gap-3">
        <label htmlFor={id} className="font-medium">
          {label}
        </label>
        <output htmlFor={id} className="text-right tabular-nums text-moss">
          {format(value)}
        </output>
      </div>
      <input
        id={id}
        type="range"
        className="range"
        min={min}
        max={max}
        step={step}
        value={value}
        aria-valuetext={format(value)}
        style={{ '--fill': `${((value - min) / (max - min)) * 100}%` } as React.CSSProperties}
        onChange={(e) => onChange(+e.target.value)}
      />
    </div>
  )
}

export function Page({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) {
  useTitle(title)
  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-[68ch]">
          <h1>{title}</h1>
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </header>
      {children}
    </div>
  )
}
export const Panel = ({
  title,
  aside,
  children,
  className = '',
}: {
  title?: ReactNode
  aside?: ReactNode
  children: ReactNode
  className?: string
}) => (
  <section className={`panel min-w-0 p-5 ${className}`}>
    {(title || aside) && (
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        {title && <h2>{title}</h2>}
        {aside}
      </div>
    )}
    {children}
  </section>
)
export const Figure = ({ label, value, note }: { label: string; value: ReactNode; note?: ReactNode }) => (
  <div>
    <dt className="text-moss">{label}</dt>
    <dd className="mt-0.5 text-[1.45rem] leading-tight font-semibold tabular-nums">{value}</dd>
    {note && <dd className="mt-0.5 text-[0.87rem] text-moss">{note}</dd>}
  </div>
)
export const Figures = ({
  children,
  className = 'grid-cols-2 sm:grid-cols-3 lg:grid-cols-4',
}: {
  children: ReactNode
  className?: string
}) => <dl className={`grid gap-x-6 gap-y-5 ${className}`}>{children}</dl>

/** Says where a figure comes from: observation, synthetic data, simulation, prediction or assumption. */
export function Origin({ kind }: { kind: string }) {
  const k = kind.toLowerCase().replace('prediction', 'predicted').replace('simulation', 'simulated')
  const tone: Record<string, string> = {
    observed: 'bg-sage-tint text-forest',
    processed: 'bg-sage-tint text-forest',
    synthetic: 'bg-peach-tint text-ember',
    simulated: 'bg-lavender-tint text-violet',
    predicted: 'bg-lavender-tint text-violet',
    assumption: 'bg-line text-ink',
  }
  return (
    <span
      className={`inline-block rounded-md px-2 py-0.5 text-[0.82rem] font-semibold whitespace-nowrap ${tone[k] ?? 'bg-line'}`}
    >
      {PROVENANCE[k] ?? kind}
    </span>
  )
}
export function Status({ value }: { value: string }) {
  const good = ['ready', 'succeeded', 'Good'].includes(value),
    bad = ['failed', 'Poor'].includes(value)
  const text: Record<string, string> = {
    ready: 'Ready',
    succeeded: 'Succeeded',
    failed: 'Failed',
    skipped: 'Skipped',
    running: 'Running',
    pending: 'Waiting',
    uploaded: 'Uploaded',
  }
  return (
    <span
      className={`inline-flex items-center gap-1.5 font-medium whitespace-nowrap ${bad ? 'text-ember' : good ? 'text-forest' : 'text-moss'}`}
    >
      {good ? (
        <CheckCircle2 className="size-4" aria-hidden />
      ) : bad ? (
        <AlertTriangle className="size-4" aria-hidden />
      ) : (
        <Info className="size-4" aria-hidden />
      )}
      {text[value] ?? value}
    </span>
  )
}
export const Note = ({
  tone = 'info',
  children,
}: {
  tone?: 'info' | 'warn' | 'error' | 'success'
  children: ReactNode
}) => {
  const s = {
    info: ['bg-lavender-tint', Info],
    warn: ['bg-peach-tint', AlertTriangle],
    error: ['bg-peach-tint text-ember', AlertTriangle],
    success: ['bg-sage-tint', CheckCircle2],
  }[tone] as [string, typeof Info]
  const I = s[1]
  return (
    <div
      role={tone === 'error' ? 'alert' : undefined}
      className={`flex gap-2.5 rounded-[10px] px-3.5 py-3 leading-relaxed ${s[0]}`}
    >
      <I className="mt-0.5 size-[18px] shrink-0" aria-hidden />
      <div className="min-w-0">{children}</div>
    </div>
  )
}
export const ErrorState = ({ error, retry }: { error: unknown; retry?: () => void }) => (
  <Note tone="error">
    <p>{message(error)}</p>
    {retry && (
      <Button variant="secondary" size="sm" className="mt-2" onClick={retry}>
        Try again
      </Button>
    )}
  </Note>
)
export const Empty = ({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) => (
  <div className="rounded-panel border border-dashed border-line-strong px-6 py-10 text-center">
    <p className="font-display text-xl">{title}</p>
    {children && <p className="mx-auto mt-2 max-w-[52ch] text-moss">{children}</p>}
    {action && <div className="mt-4">{action}</div>}
  </div>
)
export const Skeleton = ({ className = 'h-40' }: { className?: string }) => (
  <div className={`skeleton ${className}`} role="status" aria-label="Loading" />
)
export const Bullets = ({ items }: { items: ReactNode[] }) => (
  <ul className="space-y-1.5">
    {items.map((x, i) => (
      <li key={i} className="flex gap-2.5 leading-relaxed">
        <span className="mt-[0.6em] size-1.5 shrink-0 rounded-full bg-sage" />
        <span>{x}</span>
      </li>
    ))}
  </ul>
)
export const Details = ({ summary, children }: { summary: ReactNode; children: ReactNode }) => (
  <details className="group border-b border-line last:border-0">
    <summary className="flex list-none items-center justify-between gap-3 py-3 [&::-webkit-details-marker]:hidden">
      <span className="min-w-0">{summary}</span>
      <ChevronDown className="size-4 shrink-0 text-moss transition-transform group-open:rotate-180" aria-hidden />
    </summary>
    <div className="pb-4">{children}</div>
  </details>
)

export function Tabs<T extends string>({
  value,
  onChange,
  options,
  label,
}: {
  value: T
  onChange: (v: T) => void
  options: [T, string][]
  label: string
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex flex-wrap rounded-[10px] bg-sage-tint p-1">
      {options.map(([v, t]) => (
        <button
          key={v}
          type="button"
          aria-pressed={v === value}
          onClick={() => onChange(v)}
          className={`min-h-8 rounded-[7px] px-3 font-medium transition-colors ${v === value ? 'bg-surface text-ink shadow-[0_1px_2px_rgb(41_72_61/.18)]' : 'text-moss hover:text-ink'}`}
        >
          {t}
        </button>
      ))}
    </div>
  )
}

export function Modal({
  open,
  onClose,
  title,
  children,
}: {
  open: boolean
  onClose: () => void
  title: string
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const d = ref.current
    if (open && !d?.open) d?.showModal()
    if (!open && d?.open) d.close()
  }, [open])
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onClick={(e) => e.target === ref.current && onClose()}
      aria-label={title}
      className="m-auto max-h-[90dvh] w-[min(34rem,calc(100vw-2rem))] rounded-panel bg-surface p-0 text-ink shadow-lift"
    >
      {open && (
        <div className="p-6">
          <div className="mb-4 flex items-start justify-between gap-4">
            <h2>{title}</h2>
            <button type="button" onClick={onClose} aria-label="Close" className="-m-2 p-2 text-moss hover:text-ink">
              <X className="size-5" />
            </button>
          </div>
          {children}
        </div>
      )}
    </dialog>
  )
}
export function useConfirm() {
  const [ask, setAsk] = useState<{ title: string; body: string; action: string; run: () => void } | null>(null)
  const view = (
    <Modal open={!!ask} onClose={() => setAsk(null)} title={ask?.title ?? ''}>
      <p className="leading-relaxed">{ask?.body}</p>
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" onClick={() => setAsk(null)}>
          Cancel
        </Button>
        <Button
          variant="danger"
          onClick={() => {
            ask?.run()
            setAsk(null)
          }}
        >
          {ask?.action}
        </Button>
      </div>
    </Modal>
  )
  return [view, setAsk] as const
}

const ToastCtx = createContext<(text: string, tone?: 'success' | 'error') => void>(() => {})
export const useToast = () => useContext(ToastCtx)
export function ToastProvider({ children }: { children: ReactNode }) {
  const [list, setList] = useState<{ id: number; text: string; tone: 'success' | 'error' }[]>([])
  const next = useRef(0)
  const push = useCallback((text: string, tone: 'success' | 'error' = 'success') => {
    const id = next.current++
    setList((l) => [...l.slice(-2), { id, text, tone }])
    setTimeout(() => setList((l) => l.filter((t) => t.id !== id)), tone === 'error' ? 8000 : 4000)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div aria-live="polite" className="fixed right-4 bottom-4 z-[2000] space-y-2">
        {list.map((t) => (
          <div
            key={t.id}
            className="flex max-w-sm animate-[rise_.2s_ease-out] items-start gap-2.5 rounded-[10px] bg-pine px-4 py-3 text-cream shadow-lift"
          >
            {t.tone === 'error' ? (
              <AlertTriangle className="mt-0.5 size-[18px] shrink-0 text-peach" />
            ) : (
              <CheckCircle2 className="mt-0.5 size-[18px] shrink-0 text-sage" />
            )}
            <span>{t.text}</span>
            <button
              aria-label="Dismiss"
              onClick={() => setList((l) => l.filter((x) => x.id !== t.id))}
              className="-m-1 p-1 opacity-70 hover:opacity-100"
            >
              <X className="size-4" />
            </button>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}

export function Gate({ need, title, children }: { need: Capability; title: string; children: ReactNode }) {
  const ok = useCan(need),
    me = useMe().data
  if (ok) return children
  return (
    <Page title={title}>
      <Empty
        title={
          need === 'team'
            ? 'You are not in a team yet'
            : need === 'admin'
              ? 'This page is for administrators'
              : 'This page is for researchers'
        }
        action={
          need !== 'admin' &&
          need !== 'team' && (
            <Link to="/settings" className="btn btn-primary">
              Change role
            </Link>
          )
        }
      >
        <Lock className="mx-auto mb-2 size-5" aria-hidden />
        {need === 'admin' ? 'Ask an administrator if you need access.' : `You are signed in as ${me?.account_type}.`}
      </Empty>
    </Page>
  )
}
export const Avatar = ({
  user,
  size = 36,
}: {
  user: { full_name: string; photo_url: string | null }
  size?: number
}) => {
  const [bad, setBad] = useState(false)
  return user.photo_url && !bad ? (
    <img
      src={user.photo_url}
      referrerPolicy="no-referrer"
      onError={() => setBad(true)}
      alt=""
      width={size}
      height={size}
      className="shrink-0 rounded-full object-cover"
      style={{ width: size, height: size }}
    />
  ) : (
    <span
      aria-hidden
      className="grid shrink-0 place-items-center rounded-full bg-lavender font-semibold text-pine"
      style={{ width: size, height: size }}
    >
      {(user.full_name[0] ?? '?').toUpperCase()}
    </span>
  )
}

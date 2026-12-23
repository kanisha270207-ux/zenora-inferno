import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'
import { FcGoogle } from 'react-icons/fc'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { RolePicker, keepRole, lastRole, type RoleId } from '../components/Profile'
import { Button, Note, PasswordField, TextField } from '../components/ui'
import { useGet, useMe, useTitle } from '../hooks'
import AuthLayout from '../layouts/AuthLayout'
import { ApiError, api } from '../services/api'
import {
  authMessage,
  finishRedirect,
  firebase,
  openSession,
  passwordRules,
  signInWithGoogle,
  type AuthConfig,
} from '../services/firebase'

type Mode = 'login' | 'register' | 'forgot' | 'verify'
/** Only same-site paths are followed after sign-in. */
export const safeNext = (n: string | null) => (n && /^\/(?![/\\])/.test(n) ? n : '/')

export default function AuthPage({ mode }: { mode: Mode }) {
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'))
  const nav = useNavigate(),
    qc = useQueryClient(),
    me = useMe()
  const cfg = useGet<AuthConfig>('/auth/config')
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [info, setInfo] = useState<string | null>(null)
  const [f, setF] = useState({ name: '', email: params.get('email') ?? '', password: '' }),
    [role, setRole] = useState<RoleId>(lastRole)
  const [tried, setTried] = useState(false)
  useTitle(
    { login: 'Sign in', register: 'Create account', forgot: 'Reset password', verify: 'Confirm your email' }[mode],
  )
  const go = (to: string) =>
    `${to}?${new URLSearchParams({ ...(next !== '/' ? { next } : {}), ...(f.email ? { email: f.email } : {}) })}`
  useEffect(() => {
    setError(null)
    setInfo(null)
    setTried(false)
  }, [mode])

  const run = async (label: string, work: () => Promise<void>) => {
    setBusy(label)
    setError(null)
    setInfo(null)
    try {
      await work()
    } catch (e) {
      if (e instanceof ApiError && e.code === 'email_not_verified') nav(go('/verify'))
      else setError(e instanceof ApiError ? e.message : authMessage(e))
    } finally {
      setBusy(null)
    }
  }
  const enter = async (user: Parameters<typeof openSession>[0]) => {
    await openSession(user)
    await qc.invalidateQueries({ queryKey: ['me'] })
  }
  const open = cfg.data?.mode === 'open',
    local = !!cfg.data && cfg.data.mode !== 'firebase'
  useEffect(() => {
    if (cfg.data?.mode === 'firebase' && cfg.data.configured && mode !== 'verify')
      finishRedirect()
        .then((u) => u && run('google', () => enter(u)))
        .catch((e) => setError(authMessage(e)))
  }, [cfg.data?.configured]) // eslint-disable-line

  if (me.data) return <Navigate to={next} replace />

  const google = () =>
    run('google', async () => {
      if (cfg.data?.mode !== 'firebase') throw new Error('Google sign-in is coming soon')
      const u = await signInWithGoogle()
      if (u) await enter(u)
    })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    setTried(true)
    const rules = passwordRules(f.password)
    if (
      !f.email ||
      (mode !== 'forgot' && !f.password) ||
      (mode === 'register' && (!f.name.trim() || (!open && rules.some((r) => !r.ok))))
    )
      return
    void run('form', async () => {
      if (local) {
        await api(mode === 'register' && !open ? '/auth/register' : '/auth/login', {
          json: {
            email: f.email,
            password: f.password,
            ...(open ? { role } : {}),
            ...(mode === 'register' ? { full_name: f.name } : {}),
          },
        })
        return void (await qc.invalidateQueries({ queryKey: ['me'] }))
      }
      const { auth, fb } = await firebase()
      if (mode === 'login') await enter((await fb.signInWithEmailAndPassword(auth, f.email.trim(), f.password)).user)
      if (mode === 'register') {
        const { user } = await fb.createUserWithEmailAndPassword(auth, f.email.trim(), f.password)
        await fb.updateProfile(user, { displayName: f.name.trim() })
        await fb.sendEmailVerification(user, { url: `${location.origin}/login` })
        nav(go('/verify'))
      }
      if (mode === 'forgot') {
        await fb.sendPasswordResetEmail(auth, f.email.trim(), { url: `${location.origin}/login` }).catch((err) => {
          if (err.code !== 'auth/user-not-found') throw err
        })
        setInfo('If an account uses that email, a reset link is on its way. Check your spam folder too.')
      }
    })
  }
  const field = (k: keyof typeof f) => ({
    value: f[k],
    onChange: (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value }),
  })
  const heading = {
    login: 'Sign in',
    register: 'Create your account',
    forgot: 'Reset your password',
    verify: 'Check your inbox',
  }[mode]

  return (
    <AuthLayout>
      <h1 className="text-center text-[1.75rem]">{heading}</h1>
      {mode === 'verify' && (
        <p className="mt-1.5 text-center text-moss">
          We sent a link to <b className="text-ink">{f.email || 'your email'}</b>
        </p>
      )}
      <div className="mt-5 space-y-4">
        {cfg.error && <Note tone="error">The server could not be reached. Start the backend, then reload.</Note>}
        {error && <Note tone="error">{error}</Note>}
        {info && <Note tone="success">{info}</Note>}
        {(mode === 'login' || mode === 'register') && (
          <>
            <Button
              variant="secondary"
              className="w-full min-h-11!"
              onClick={google}
              busy={busy === 'google'}
              disabled={!!busy}
            >
              {busy !== 'google' && <FcGoogle className="size-5" aria-hidden />}Continue with Google
            </Button>
            <div className="flex items-center gap-3 text-[0.9rem] text-moss before:h-px before:flex-1 before:bg-line-strong after:h-px after:flex-1 after:bg-line-strong">
              or
            </div>
          </>
        )}
        {local && (mode === 'forgot' || mode === 'verify') ? (
          <Note>
            <p>Accounts are kept on this computer, so there is no reset email. In the project folder, run:</p>
            <p className="mt-2">
              <code className="break-all">python start.py reset-password {f.email || 'your@email.com'}</code>
            </p>
            <p className="mt-2">It prints a new password. Change it in Settings afterwards.</p>
          </Note>
        ) : mode !== 'verify' ? (
          <form onSubmit={submit} noValidate className="space-y-4">
            {mode === 'register' && (
              <TextField
                label="Full name"
                autoComplete="name"
                maxLength={160}
                {...field('name')}
                error={tried && !f.name.trim() ? 'Enter your name.' : null}
              />
            )}
            <TextField
              label="Email"
              type="email"
              autoComplete="email"
              {...field('email')}
              error={tried && !f.email ? 'Enter your email.' : null}
            />
            {mode !== 'forgot' && (
              <PasswordField
                label="Password"
                autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
                {...field('password')}
                error={tried && !f.password ? 'Enter your password.' : null}
              />
            )}
            {mode === 'register' && !open && (
              <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[0.87rem]">
                {passwordRules(f.password).map((r) => (
                  <li key={r.label} className={r.ok ? 'text-forest' : tried ? 'text-ember' : 'text-moss'}>
                    {r.ok ? '✓' : '○'} {r.label}
                    <span className="sr-only">{r.ok ? ', met' : ', not met yet'}</span>
                  </li>
                ))}
              </ul>
            )}
            {mode === 'login' && !open && (
              <div className="-mt-2 text-right">
                <Link to={go('/forgot')} className="text-[0.93rem] font-medium text-violet hover:underline">
                  Forgot password?
                </Link>
              </div>
            )}
            {open && (
              <RolePicker
                value={role}
                onChange={(r) => {
                  setRole(r)
                  keepRole(r)
                }}
              />
            )}
            <Button type="submit" className="w-full min-h-11!" busy={busy === 'form'} disabled={!!busy || !cfg.data}>
              {{ login: 'Sign in', register: 'Create account', forgot: 'Send reset link' }[mode]}
            </Button>
          </form>
        ) : (
          <Verify busy={busy} run={run} enter={enter} done={setInfo} />
        )}
        <p className="text-center">
          {mode === 'login' ? (
            <>
              New here?{' '}
              <Link className="font-semibold text-violet hover:underline" to={go('/register')}>
                Create an account
              </Link>
            </>
          ) : mode === 'register' ? (
            <>
              Already have an account?{' '}
              <Link className="font-semibold text-violet hover:underline" to={go('/login')}>
                Sign in
              </Link>
            </>
          ) : (
            <Link className="font-semibold text-violet hover:underline" to={go('/login')}>
              Back to sign in
            </Link>
          )}
        </p>
        <p className="text-center text-[0.87rem] text-moss">
          <Link className="hover:text-ink hover:underline" to="/terms">
            Terms
          </Link>
          <Link className="ml-4 hover:text-ink hover:underline" to="/privacy">
            Privacy
          </Link>
        </p>
      </div>
    </AuthLayout>
  )
}

function Verify({
  busy,
  run,
  enter,
  done,
}: {
  busy: string | null
  run: (l: string, w: () => Promise<void>) => Promise<void>
  enter: (u: never) => Promise<void>
  done: (s: string) => void
}) {
  const current = async () => {
    const { auth, fb } = await firebase()
    if (!auth.currentUser) throw new Error('Sign in again to continue.')
    return { user: auth.currentUser, fb }
  }
  return (
    <div className="space-y-3">
      <Button
        className="w-full min-h-11!"
        busy={busy === 'check'}
        disabled={!!busy}
        onClick={() =>
          run('check', async () => {
            const { user } = await current()
            await user.reload()
            if (!user.emailVerified)
              throw new Error('That email is not confirmed yet. Open the link we sent, then try again.')
            await enter(user as never)
          })
        }
      >
        I have confirmed my email
      </Button>
      <Button
        variant="secondary"
        className="w-full"
        busy={busy === 'resend'}
        disabled={!!busy}
        onClick={() =>
          run('resend', async () => {
            const { user, fb } = await current()
            await fb.sendEmailVerification(user, { url: `${location.origin}/login` })
            done('A new link is on its way.')
          })
        }
      >
        Send the link again
      </Button>
    </div>
  )
}

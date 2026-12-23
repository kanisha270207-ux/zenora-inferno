/** Firebase Authentication. The SDK loads only when someone reaches a sign-in or account screen. */
import type { Auth, User as FbUser } from 'firebase/auth'
import { api } from './api'

export interface AuthConfig {
  mode: 'open' | 'accounts' | 'firebase'
  configured: boolean
  api_key: string
  auth_domain: string
  project_id: string
  app_id: string
  emulator_host: string
}
export const authConfig = () => api<AuthConfig>('/auth/config')

let ready: Promise<{ auth: Auth; fb: typeof import('firebase/auth') }> | null = null
export function firebase() {
  ready ??= (async () => {
    const [cfg, app, fb] = await Promise.all([authConfig(), import('firebase/app'), import('firebase/auth')])
    if (!cfg.configured) throw new Error('Sign-in is not set up on this server yet.')
    const auth = fb.getAuth(
      app.initializeApp({
        apiKey: cfg.api_key,
        authDomain: cfg.auth_domain,
        projectId: cfg.project_id,
        appId: cfg.app_id || undefined,
      }),
    )
    if (cfg.emulator_host) fb.connectAuthEmulator(auth, `http://${cfg.emulator_host}`, { disableWarnings: true })
    auth.useDeviceLanguage()
    await auth.authStateReady()
    return { auth, fb }
  })()
  ready.catch(() => {
    ready = null
  })
  return ready
}

const MESSAGES: Record<string, string> = {
  'auth/popup-closed-by-user': 'Google sign-in was closed before it finished. Try again when you are ready.',
  'auth/cancelled-popup-request': 'Google sign-in was closed before it finished. Try again when you are ready.',
  'auth/user-cancelled': 'Google sign-in was cancelled. Nothing was changed.',
  'auth/invalid-credential': 'That email and password do not match an account.',
  'auth/wrong-password': 'That email and password do not match an account.',
  'auth/user-not-found': 'That email and password do not match an account.',
  'auth/invalid-email': 'Enter a valid email address.',
  'auth/email-already-in-use':
    'An account already uses this email. Sign in instead. If you joined with Google, use that, then add a password in Settings.',
  'auth/account-exists-with-different-credential':
    'An account already uses this email. Sign in the way you did before, then add this method in Settings.',
  'auth/credential-already-in-use': 'That Google account already belongs to another ZENORA INFERNO account.',
  'auth/weak-password': 'Choose a stronger password.',
  'auth/password-does-not-meet-requirements': 'Choose a stronger password.',
  'auth/too-many-requests': 'Too many attempts. Wait a few minutes, or reset your password.',
  'auth/user-disabled': 'This account has been disabled. Contact an administrator.',
  'auth/internal-error':
    'Google sign-in could not be reached. Check your connection and any content blocker, or use your email.',
  'auth/network-request-failed': 'The sign-in service could not be reached. Check your connection.',
  'auth/unauthorized-domain':
    'This web address is not on the allowed list. Add it in Firebase under Authentication, Settings, Authorized domains.',
  'auth/operation-not-allowed':
    'This sign-in method is switched off. Turn it on in Firebase under Authentication, Sign-in method.',
  'auth/requires-recent-login': 'For your security, sign out and in again before changing this.',
}
export const authMessage = (e: unknown) => {
  const code = (e as { code?: string })?.code ?? ''
  return (
    MESSAGES[code] ??
    (code.startsWith('auth/')
      ? `Sign-in did not work (${code.slice(5).replaceAll('-', ' ')}). Try again.`
      : e instanceof Error
        ? e.message
        : 'Sign-in did not work. Try again.')
  )
}

/** Rules shown next to the password field. */
export const passwordRules = (p: string) => [
  { label: 'At least 10 characters', ok: p.length >= 10 },
  { label: 'A letter', ok: /\p{L}/u.test(p) },
  { label: 'A number or symbol', ok: /[^\p{L}\s]/u.test(p) },
]

export async function openSession(user: FbUser) {
  const id_token = await user.getIdToken(true)
  return api<{ created: boolean }>('/auth/session', { json: { id_token } })
}

export async function signInWithGoogle(): Promise<FbUser | null> {
  const { auth, fb } = await firebase()
  const provider = new fb.GoogleAuthProvider()
  provider.setCustomParameters({ prompt: 'select_account' })
  try {
    return (await fb.signInWithPopup(auth, provider)).user
  } catch (e) {
    if (
      ['auth/popup-blocked', 'auth/operation-not-supported-in-this-environment'].includes(
        (e as { code?: string }).code ?? '',
      )
    ) {
      await fb.signInWithRedirect(auth, provider) // the page leaves here; finishRedirect picks it up on return
      return null
    }
    throw e
  }
}
export async function finishRedirect() {
  const { auth, fb } = await firebase()
  return (await fb.getRedirectResult(auth))?.user ?? null
}
export async function signOutEverywhereHere() {
  const cfg = await authConfig()
  await api('/auth/session', { method: 'DELETE' }).catch((e) => {
    if (e.status !== 401) throw e
  })
  if (cfg.mode !== 'firebase') return
  const { auth, fb } = await firebase()
  await fb.signOut(auth)
}

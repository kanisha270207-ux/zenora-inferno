import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { FcGoogle } from 'react-icons/fc'
import { ProfileFields, RolePicker, changes, draftOf, keepRole, type RoleId } from '../components/Profile'
import { Button, Note, Page, Panel, PasswordField, Skeleton, TextField, useConfirm, useToast } from '../components/ui'
import { useGet, useMe } from '../hooks'
import { api, message } from '../services/api'
import { authMessage, firebase, openSession, passwordRules, type AuthConfig } from '../services/firebase'
import { when } from '../services/format'
import type { User } from '../types'
import { AccountTypePicker, type SelfType } from './Welcome'

function LocalPassword() {
  const toast = useToast(),
    qc = useQueryClient(),
    [old, setOld] = useState(''),
    [pw, setPw] = useState('')
  const save = useMutation({
    mutationFn: () => api('/auth/password', { json: { current_password: old, new_password: pw } }),
    onSuccess: () => {
      setOld('')
      setPw('')
      qc.invalidateQueries({ queryKey: ['/auth/sessions'] })
      toast('Password changed. Other devices were signed out')
    },
  })
  return (
    <form
      className="max-w-sm space-y-4"
      onSubmit={(e) => {
        e.preventDefault()
        save.mutate()
      }}
    >
      <PasswordField
        label="Current password"
        autoComplete="current-password"
        value={old}
        onChange={(e) => setOld(e.target.value)}
      />
      <PasswordField
        label="New password"
        autoComplete="new-password"
        value={pw}
        onChange={(e) => setPw(e.target.value)}
        hint={
          passwordRules(pw)
            .filter((r) => !r.ok)
            .map((r) => r.label)
            .join(', ') || 'Looks good'
        }
      />
      {save.error && <Note tone="error">{message(save.error)}</Note>}
      <Button type="submit" busy={save.isPending} disabled={!old || passwordRules(pw).some((r) => !r.ok)}>
        Change password
      </Button>
    </form>
  )
}

function SignInMethods({ me }: { me: User }) {
  const toast = useToast(),
    qc = useQueryClient(),
    [pw, setPw] = useState(''),
    [old, setOld] = useState(''),
    [busy, setBusy] = useState(''),
    [error, setError] = useState(''),
    [form, setForm] = useState(false)
  const q = useQuery({
    queryKey: ['fb-user'],
    staleTime: 0,
    retry: false,
    queryFn: async () => {
      const { auth } = await firebase()
      return auth.currentUser
        ? {
            ids: auth.currentUser.providerData.map((p) => p.providerId),
            same: auth.currentUser.email?.toLowerCase() === me.email,
          }
        : null
    },
  })
  const has = (p: string) => q.data?.ids.includes(p)
  const run = async (what: string, work: () => Promise<string>) => {
    setBusy(what)
    setError('')
    try {
      toast(await work())
      setForm(false)
      setPw('')
      setOld('')
      await q.refetch()
      await qc.invalidateQueries({ queryKey: ['me'] })
    } catch (e) {
      setError(authMessage(e))
    } finally {
      setBusy('')
    }
  }
  const linkGoogle = () =>
    run('google', async () => {
      const { auth, fb } = await firebase()
      const r = await fb.linkWithPopup(auth.currentUser!, new fb.GoogleAuthProvider())
      await openSession(r.user)
      return 'Google added'
    })
  const savePw = (e: FormEvent) => {
    e.preventDefault()
    void run('pw', async () => {
      const { auth, fb } = await firebase()
      const u = auth.currentUser!
      if (has('password')) {
        await fb.reauthenticateWithCredential(u, fb.EmailAuthProvider.credential(u.email!, old))
        await fb.updatePassword(u, pw)
        return 'Password changed'
      }
      await fb.linkWithCredential(u, fb.EmailAuthProvider.credential(u.email!, pw))
      return 'Password added'
    })
  }
  if (q.isPending) return <Skeleton className="h-24" />
  if (!q.data?.same) return <Note>Sign out and in again to change how you sign in.</Note>
  return (
    <div className="space-y-4">
      <ul className="divide-y divide-line">
        <li className="flex items-center justify-between gap-4 pb-3">
          <span className="flex items-center gap-3">
            <FcGoogle className="size-5" aria-hidden />
            <b>Google</b>
          </span>
          {has('google.com') ? (
            <span className="text-forest">Connected</span>
          ) : (
            <Button size="sm" variant="secondary" busy={busy === 'google'} onClick={linkGoogle}>
              Connect Google
            </Button>
          )}
        </li>
        <li className="flex items-center justify-between gap-4 pt-3">
          <b>Email and password</b>
          <Button size="sm" variant="secondary" onClick={() => setForm(!form)} aria-expanded={form}>
            {has('password') ? 'Change password' : 'Add a password'}
          </Button>
        </li>
      </ul>
      {form && (
        <form className="max-w-sm space-y-4" onSubmit={savePw}>
          {has('password') && (
            <PasswordField
              label="Current password"
              autoComplete="current-password"
              value={old}
              onChange={(e) => setOld(e.target.value)}
            />
          )}
          <PasswordField
            label="New password"
            autoComplete="new-password"
            value={pw}
            onChange={(e) => setPw(e.target.value)}
            hint={
              passwordRules(pw)
                .filter((r) => !r.ok)
                .map((r) => r.label)
                .join(', ') || 'Looks good'
            }
          />
          <Button type="submit" busy={busy === 'pw'} disabled={passwordRules(pw).some((r) => !r.ok)}>
            Save password
          </Button>
        </form>
      )}
      {error && <Note tone="error">{error}</Note>}
    </div>
  )
}

export default function SettingsPage() {
  const me = useMe().data!,
    qc = useQueryClient(),
    toast = useToast(),
    [confirmView, ask] = useConfirm(),
    mode = useGet<AuthConfig>('/auth/config').data?.mode
  const [draft, setDraft] = useState(() => draftOf(me)),
    [org, setOrg] = useState(me.organisation?.name ?? ''),
    [type, setType] = useState<string>(me.account_type)
  const done = () => qc.invalidateQueries({ queryKey: ['me'] })
  const save = useMutation({
    mutationFn: (json: object) => api<User>('/auth/me', { method: 'PATCH', json }),
    onSuccess: async () => {
      await done()
      qc.invalidateQueries()
      toast('Saved')
    },
  })
  const role = useMutation({
    mutationFn: (r: RoleId) => api<User>('/auth/role', { method: 'PUT', json: { role: r } }),
    onSuccess: async (u) => {
      keepRole(u.account_type as RoleId)
      await qc.invalidateQueries()
      toast(`You are now ${u.account_type === 'administrator' ? 'an' : 'a'} ${u.account_type}`)
    },
    onError: (e) => toast(message(e), 'error'),
  })
  const invite = useMutation({
    mutationFn: ({ id, ok }: { id: string; ok: boolean }) =>
      api(ok ? `/auth/invitations/${id}/accept` : `/auth/invitations/${id}`, { method: ok ? 'POST' : 'DELETE' }),
    onSuccess: () => qc.invalidateQueries(),
    onError: (e) => toast(message(e), 'error'),
  })
  const sessions =
    useGet<{ id: string; created_at: string; expires_at: string; user_agent: string; current: boolean }[]>(
      '/auth/sessions',
    )
  const revoke = useMutation({
    mutationFn: () => api('/auth/sessions/revoke-others', { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['/auth/sessions'] })
      toast('Signed out everywhere else')
    },
    onError: (e) => toast(message(e), 'error'),
  })
  const agent = (u: string) =>
    `${/Edg/.test(u) ? 'Edge' : /Firefox/.test(u) ? 'Firefox' : /Chrome/.test(u) ? 'Chrome' : /Safari/.test(u) ? 'Safari' : 'Browser'} on ${/Android/.test(u) ? 'Android' : /iPhone|iPad/.test(u) ? 'iOS' : /Windows/.test(u) ? 'Windows' : /Mac/.test(u) ? 'macOS' : /Linux/.test(u) ? 'Linux' : 'an unknown device'}`
  const changeType = () => {
    const go = () => save.mutate({ account_type: type, ...(type === 'organisation' ? { organisation_name: org } : {}) })
    if (me.organisation && type !== 'organisation')
      ask({
        title: 'Leave your organisation?',
        body: `You will lose access to experiments shared by ${me.organisation.name}, and yours will stop being shared with it.`,
        action: 'Leave and switch',
        run: go,
      })
    else go()
  }
  return (
    <Page title="Settings">
      {confirmView}
      {save.error && <Note tone="error">{message(save.error)}</Note>}
      {me.invitations?.map((i) => (
        <Note key={i.id}>
          <p>
            <b>{i.organisation}</b> has invited you to its team.
          </p>
          <div className="mt-2 flex gap-2">
            <Button size="sm" onClick={() => invite.mutate({ id: i.id, ok: true })}>
              Join
            </Button>
            <Button size="sm" variant="secondary" onClick={() => invite.mutate({ id: i.id, ok: false })}>
              Decline
            </Button>
          </div>
        </Note>
      ))}
      <div className="grid items-start gap-6 xl:grid-cols-2">
        <Panel title="Profile">
          <form
            className="space-y-5"
            onSubmit={(e) => {
              e.preventDefault()
              save.mutate(changes(me, draft))
            }}
          >
            <ProfileFields value={draft} onChange={setDraft} />
            <Button
              type="submit"
              busy={save.isPending}
              disabled={!draft.full_name.trim() || !Object.keys(changes(me, draft)).length}
            >
              Save profile
            </Button>
          </form>
        </Panel>
        {mode !== 'open' && (
          <Panel title={mode === 'accounts' ? 'Password' : 'Sign-in methods'}>
            {mode === 'accounts' ? <LocalPassword /> : mode ? <SignInMethods me={me} /> : <Skeleton className="h-24" />}
          </Panel>
        )}
        {mode === 'open' ? (
          <Panel title="Role">
            <RolePicker bare value={me.account_type} onChange={(r) => role.mutate(r)} />
          </Panel>
        ) : (
          <Panel title="Account type">
            {me.account_type === 'administrator' ? (
              <p className="text-moss">You are an administrator. Another administrator can change this.</p>
            ) : (
              <div className="space-y-4">
                <AccountTypePicker value={type} onChange={(t: SelfType) => setType(t)} />
                {type === 'organisation' && !me.organisation && (
                  <TextField
                    label="Organisation name"
                    value={org}
                    onChange={(e) => setOrg(e.target.value)}
                    maxLength={160}
                  />
                )}
                <Button
                  busy={save.isPending}
                  disabled={type === me.account_type || (type === 'organisation' && !org.trim())}
                  onClick={changeType}
                >
                  Change account type
                </Button>
              </div>
            )}
          </Panel>
        )}
        <Panel
          title="Active sessions"
          aside={
            (sessions.data?.length ?? 0) > 1 && (
              <Button size="sm" variant="secondary" busy={revoke.isPending} onClick={() => revoke.mutate()}>
                Sign out elsewhere
              </Button>
            )
          }
        >
          <ul className="divide-y divide-line">
            {sessions.data?.map((s) => (
              <li key={s.id} className="flex justify-between gap-4 py-3 first:pt-0">
                <span>
                  <b>{agent(s.user_agent)}</b>
                  <span className="block text-[0.9rem] text-moss">
                    Since {when(s.created_at)}. Ends {when(s.expires_at)}
                  </span>
                </span>
                {s.current && <span className="text-forest">This device</span>}
              </li>
            ))}
          </ul>
        </Panel>
      </div>
    </Page>
  )
}

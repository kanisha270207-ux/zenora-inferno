import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Building2, FlaskConical, GraduationCap } from 'lucide-react'
import { useState } from 'react'
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { ProfileFields, changes, draftOf } from '../components/Profile'
import { Button, Note, TextField } from '../components/ui'
import { useGet, useMe, useTitle } from '../hooks'
import { api, message } from '../services/api'
import type { AuthConfig } from '../services/firebase'
import type { User } from '../types'
import { safeNext } from './Auth'

export const ACCOUNT_TYPES = [
  { id: 'student', name: 'Student', icon: GraduationCap },
  { id: 'researcher', name: 'Researcher', icon: FlaskConical },
  { id: 'organisation', name: 'Organisation', icon: Building2 },
] as const
export type SelfType = (typeof ACCOUNT_TYPES)[number]['id']
export function AccountTypePicker({ value, onChange }: { value: string; onChange: (v: SelfType) => void }) {
  return (
    <fieldset className="grid grid-cols-3 gap-2">
      <legend className="mb-1.5 font-semibold">Account type</legend>
      {ACCOUNT_TYPES.map(({ id, name, icon: I }) => (
        <label
          key={id}
          className={`grid cursor-pointer justify-items-center gap-1.5 rounded-[10px] border px-1 py-3 text-[0.93rem] font-semibold transition-colors has-focus-visible:outline-2 has-focus-visible:outline-violet ${value === id ? 'border-forest bg-forest text-cream' : 'border-line-strong bg-surface hover:border-sage'}`}
        >
          <input type="radio" name="account" className="sr-only" checked={value === id} onChange={() => onChange(id)} />
          <I className="size-5" aria-hidden />
          {name}
        </label>
      ))}
    </fieldset>
  )
}

export default function Welcome() {
  useTitle('Your profile')
  const me = useMe().data!,
    qc = useQueryClient(),
    nav = useNavigate(),
    [params] = useSearchParams()
  const mode = useGet<AuthConfig>('/auth/config').data?.mode
  const [draft, setDraft] = useState(() => draftOf(me)),
    [type, setType] = useState<SelfType>('student'),
    [org, setOrg] = useState('')
  const next = safeNext(params.get('next')),
    pick = !!mode && mode !== 'open'
  const save = useMutation({
    mutationFn: (skip: boolean) =>
      api<User>('/auth/me', {
        method: 'PATCH',
        json: {
          ...(skip ? {} : changes(me, draft)),
          ...(pick ? { account_type: type, ...(type === 'organisation' ? { organisation_name: org } : {}) } : {}),
        },
      }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['me'] })
      nav(next, { replace: true })
    },
  })
  const accept = useMutation({
    mutationFn: (id: string) => api(`/auth/invitations/${id}/accept`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['me'] }),
  })
  if (me.onboarded) return <Navigate to={next} replace />
  return (
    <main className="grid min-h-dvh place-items-center bg-pine px-4 py-8">
      <div className="w-full max-w-xl rounded-[22px] bg-cream p-7 sm:p-10">
        <div className="mb-6 flex items-center gap-4">
          <img src="/icon-192.png" alt="" className="size-14 rounded-xl" />
          <h1>Your profile</h1>
        </div>
        {me.invitations?.map((i) => (
          <div key={i.id} className="mb-5">
            <Note>
              <p>
                <b>{i.organisation}</b> has invited you to its team.
              </p>
              <Button size="sm" className="mt-2" busy={accept.isPending} onClick={() => accept.mutate(i.id)}>
                Join {i.organisation}
              </Button>
            </Note>
          </div>
        ))}
        <form
          className="space-y-5"
          onSubmit={(e) => {
            e.preventDefault()
            save.mutate(false)
          }}
        >
          <ProfileFields value={draft} onChange={setDraft} />
          {pick && <AccountTypePicker value={type} onChange={setType} />}
          {pick && type === 'organisation' && (
            <TextField
              label="Organisation name"
              value={org}
              onChange={(e) => setOrg(e.target.value)}
              required
              maxLength={160}
            />
          )}
          {save.error && <Note tone="error">{message(save.error)}</Note>}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" busy={save.isPending} disabled={!mode || !draft.full_name.trim()}>
              Save and continue
            </Button>
            {mode === 'open' && (
              <Button variant="quiet" disabled={save.isPending} onClick={() => save.mutate(true)}>
                Skip
              </Button>
            )}
          </div>
        </form>
      </div>
    </main>
  )
}

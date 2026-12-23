import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Avatar,
  Button,
  Empty,
  ErrorState,
  Note,
  Page,
  Panel,
  Skeleton,
  TextField,
  useConfirm,
  useToast,
} from '../components/ui'
import { useGet, useMe } from '../hooks'
import { api, message } from '../services/api'
import { when } from '../services/format'
import type { ExperimentSummary } from '../types'

interface TeamData {
  organisation: { id: string; name: string; is_owner: boolean }
  members: {
    id: string
    full_name: string
    email: string
    photo_url: string | null
    is_owner: boolean
    last_login_at: string
  }[]
  invitations: { id: string; email: string; created_at: string }[]
}
export default function Team() {
  const me = useMe().data!,
    q = useGet<TeamData>(me.organisation ? '/team' : null),
    ex = useGet<ExperimentSummary[]>('/experiments'),
    qc = useQueryClient(),
    toast = useToast(),
    [email, setEmail] = useState(''),
    [confirmView, ask] = useConfirm()
  const done = () => qc.invalidateQueries({ queryKey: ['/team'] })
  const add = useMutation({
    mutationFn: () => api('/team/invitations', { json: { email } }),
    onSuccess: () => {
      done()
      setEmail('')
      toast('Invitation created')
    },
  })
  const drop = useMutation({
    mutationFn: (p: string) => api(p, { method: 'DELETE' }),
    onSuccess: () => {
      done()
      toast('Removed')
    },
    onError: (e) => toast(message(e), 'error'),
  })
  const t = q.data,
    shared = ex.data?.filter((e) => e.shared_with_team) ?? []
  return (
    <Page title={t?.organisation.name ?? 'Team'}>
      {confirmView}
      {!me.organisation ? (
        <Empty title="You are not in a team yet" />
      ) : q.error ? (
        <ErrorState error={q.error} />
      ) : !t ? (
        <Skeleton />
      ) : (
        <div className="grid items-start gap-6 xl:grid-cols-2">
          <Panel title="Members">
            <ul className="divide-y divide-line">
              {t.members.map((m) => (
                <li key={m.id} className="flex items-center gap-3 py-3 first:pt-0">
                  <Avatar user={m} />
                  <span className="min-w-0 flex-1">
                    <b className="block truncate">
                      {m.full_name}
                      {m.is_owner && <span className="font-normal text-moss"> (owner)</span>}
                    </b>
                    <span className="block truncate text-[0.9rem] text-moss">
                      {m.email}, last here {when(m.last_login_at)}
                    </span>
                  </span>
                  {t.organisation.is_owner && !m.is_owner && (
                    <Button
                      size="sm"
                      variant="danger"
                      onClick={() =>
                        ask({
                          title: `Remove ${m.full_name}?`,
                          body: 'They keep their own work but lose access to shared experiments.',
                          action: 'Remove member',
                          run: () => drop.mutate(`/team/members/${m.id}`),
                        })
                      }
                    >
                      Remove
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          </Panel>
          <div className="space-y-6">
            {t.organisation.is_owner && (
              <Panel title="Invite someone">
                <form
                  className="flex flex-wrap items-end gap-3"
                  onSubmit={(e) => {
                    e.preventDefault()
                    add.mutate()
                  }}
                >
                  <div className="min-w-60 flex-1">
                    <TextField
                      label="Email"
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      required
                    />
                  </div>
                  <Button type="submit" busy={add.isPending}>
                    Invite
                  </Button>
                </form>
                {add.error && (
                  <div className="mt-3">
                    <Note tone="error">{message(add.error)}</Note>
                  </div>
                )}
                {t.invitations.length > 0 && (
                  <ul className="mt-4 divide-y divide-line border-t border-line">
                    {t.invitations.map((i) => (
                      <li key={i.id} className="flex items-center justify-between gap-3 py-2.5">
                        <span>{i.email}</span>
                        <Button size="sm" variant="quiet" onClick={() => drop.mutate(`/team/invitations/${i.id}`)}>
                          Withdraw
                        </Button>
                      </li>
                    ))}
                  </ul>
                )}
              </Panel>
            )}
            <Panel title="Shared experiments">
              {shared.length ? (
                <ul className="divide-y divide-line">
                  {shared.map((e) => (
                    <li key={e.id} className="py-2.5">
                      <Link className="font-semibold text-violet underline" to={`/lab?open=${e.id}`}>
                        {e.name}
                      </Link>
                      <span className="block text-[0.9rem] text-moss">{when(e.created_at)}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty title="Nothing shared yet">Open an experiment and choose “Share with team”.</Empty>
              )}
            </Panel>
          </div>
        </div>
      )}
    </Page>
  )
}

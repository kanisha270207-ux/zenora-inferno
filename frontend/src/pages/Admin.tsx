import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Button, ErrorState, Figure, Figures, Page, Panel, Skeleton, useConfirm, useToast } from '../components/ui'
import { useGet, useMe } from '../hooks'
import { api, message } from '../services/api'
import { n0, when } from '../services/format'
import type { User } from '../types'

export default function Admin() {
  const [q, setQ] = useState(''),
    me = useMe().data!,
    users = useGet<User[]>(`/admin/users?q=${encodeURIComponent(q)}`),
    act = useGet<{
      totals: Record<string, number>
      events: { id: number; email: string | null; action: string; created_at: string }[]
    }>('/admin/activity'),
    qc = useQueryClient(),
    toast = useToast(),
    [confirmView, ask] = useConfirm()
  const change = useMutation({
    mutationFn: ({ id, json }: { id: string; json: object }) => api(`/admin/users/${id}`, { method: 'PATCH', json }),
    onSuccess: () => {
      qc.invalidateQueries({ predicate: (x) => String(x.queryKey[0]).startsWith('/admin') })
      toast('Saved')
    },
    onError: (e) => toast(message(e), 'error'),
  })
  return (
    <Page title="Administration">
      {confirmView}
      {act.data && (
        <Figures className="grid-cols-3 border-y border-line-strong py-5">
          <Figure label="Users" value={n0(act.data.totals.users)} />
          <Figure label="Simulations" value={n0(act.data.totals.simulations)} />
          <Figure label="Experiments" value={n0(act.data.totals.experiments)} />
        </Figures>
      )}
      <Panel
        title="Users"
        aside={
          <input
            type="search"
            className="input max-w-64"
            placeholder="Search name or email"
            aria-label="Search users"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        }
      >
        {users.error ? (
          <ErrorState error={users.error} />
        ) : !users.data ? (
          <Skeleton />
        ) : (
          <div className="overflow-x-auto">
            <table className="table min-w-[720px]">
              <thead>
                <tr>
                  <th>User</th>
                  <th>Signs in with</th>
                  <th>Last sign-in</th>
                  <th>Account type</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {users.data.map((u) => (
                  <tr key={u.id}>
                    <td>
                      <b>{u.full_name}</b>
                      <span className="block text-moss">
                        {u.email}
                        {u.organisation && `, ${u.organisation.name}`}
                      </span>
                    </td>
                    <td className="capitalize">{u.auth_provider.split(',').join(', ')}</td>
                    <td>{when(u.last_login_at)}</td>
                    <td>
                      {u.id === me.id ? (
                        'Administrator (you)'
                      ) : (
                        <select
                          className="input min-w-40"
                          aria-label={`Account type for ${u.email}`}
                          value={u.account_type}
                          onChange={(e) => {
                            const v = e.target.value
                            const go = () => change.mutate({ id: u.id, json: { account_type: v } })
                            v === 'administrator'
                              ? ask({
                                  title: `Make ${u.full_name} an administrator?`,
                                  body: 'They will be able to manage every account.',
                                  action: 'Make administrator',
                                  run: go,
                                })
                              : go()
                          }}
                        >
                          {['student', 'individual', 'researcher', 'organisation', 'administrator'].map((t) => (
                            <option key={t} value={t} disabled={t === 'organisation' && !u.organisation}>
                              {t[0].toUpperCase() + t.slice(1)}
                            </option>
                          ))}
                        </select>
                      )}
                    </td>
                    <td className="text-right">
                      {u.id !== me.id && (
                        <Button
                          size="sm"
                          variant={u.disabled ? 'secondary' : 'danger'}
                          onClick={() =>
                            u.disabled
                              ? change.mutate({ id: u.id, json: { disabled: false } })
                              : ask({
                                  title: `Disable ${u.full_name}?`,
                                  body: 'They are signed out at once and cannot sign in again until you enable the account.',
                                  action: 'Disable account',
                                  run: () => change.mutate({ id: u.id, json: { disabled: true } }),
                                })
                          }
                        >
                          {u.disabled ? 'Enable' : 'Disable'}
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
      <Panel title="Recent activity">
        {act.data ? (
          <div className="max-h-96 overflow-y-auto">
            <table className="table">
              <tbody>
                {act.data.events.map((e) => (
                  <tr key={e.id}>
                    <td className="whitespace-nowrap text-moss">{when(e.created_at)}</td>
                    <td>{e.email ?? 'Deleted user'}</td>
                    <td>{e.action.replaceAll('_', ' ').replace('.', ': ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Skeleton />
        )}
      </Panel>
    </Page>
  )
}

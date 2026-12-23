import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { strategyName, weatherText } from '../components/domain'
import { Empty, ErrorState, Page, Panel, Skeleton, Tabs, useConfirm, useToast } from '../components/ui'
import { useCan, useGet, useMe } from '../hooks'
import { api, message } from '../services/api'
import { clock, n0, when } from '../services/format'
import type { ExperimentSummary, SimulationSummary } from '../types'

export default function HistoryPage() {
  const can = useCan('experiment'),
    me = useMe().data!,
    [tab, setTab] = useState<'experiments' | 'simulations'>(can ? 'experiments' : 'simulations'),
    qc = useQueryClient(),
    toast = useToast(),
    [confirmView, ask] = useConfirm()
  const ex = useGet<ExperimentSummary[]>(can ? '/experiments' : null),
    sims = useGet<SimulationSummary[]>('/simulations')
  const del = useMutation({
    mutationFn: (p: string) => api(p, { method: 'DELETE' }),
    onSuccess: () => {
      for (const k of ['/experiments', '/simulations', '/dashboard']) qc.invalidateQueries({ queryKey: [k] })
      toast('Deleted')
    },
    onError: (e) => toast(message(e), 'error'),
  })
  const bin = (path: string, name: string) => (
    <button
      aria-label={`Delete ${name}`}
      className="p-1 text-moss hover:text-ember"
      onClick={() =>
        ask({
          title: `Delete “${name}”?`,
          body: 'Its stored results will be removed. This cannot be undone.',
          action: 'Delete',
          run: () => del.mutate(path),
        })
      }
    >
      <Trash2 className="size-4" />
    </button>
  )
  return (
    <Page title="Experiment History">
      {confirmView}
      {can && (
        <Tabs
          label="Type"
          value={tab}
          onChange={setTab}
          options={[
            ['experiments', 'Experiments'],
            ['simulations', 'Single runs'],
          ]}
        />
      )}
      {tab === 'experiments' ? (
        ex.error ? (
          <ErrorState error={ex.error} />
        ) : !ex.data ? (
          <Skeleton />
        ) : !ex.data.length ? (
          <Empty
            title="No experiments yet"
            action={
              <Link className="btn btn-primary" to="/lab">
                Design an experiment
              </Link>
            }
          />
        ) : (
          <Panel>
            <div className="overflow-x-auto">
              <table className="table min-w-[760px]">
                <thead>
                  <tr>
                    <th>Experiment</th>
                    <th>Mean burned area</th>
                    <th>Seeds</th>
                    <th>Engine</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {ex.data.map((e) => (
                    <tr key={e.id}>
                      <td>
                        <Link className="font-semibold text-violet underline" to={`/lab?open=${e.id}`}>
                          {e.name}
                        </Link>
                        <span className="block text-[0.9rem] text-moss">
                          {when(e.created_at)}
                          {e.shared_with_team &&
                            (e.user_id === me.id ? ', shared with your team' : ', shared by a teammate')}
                        </span>
                      </td>
                      <td>
                        {e.scenarios.map((s) => (
                          <span key={s.name} className="flex justify-between gap-4">
                            <span>{s.name}</span>
                            <b className="tabular-nums">{n0(s.burned_area_ha.mean)} ha</b>
                          </span>
                        ))}
                      </td>
                      <td>
                        {e.seeds[0]} to {e.seeds[1]}
                      </td>
                      <td>{e.engine_version}</td>
                      <td className="text-right">{e.user_id === me.id && bin(`/experiments/${e.id}`, e.name)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        )
      ) : sims.error ? (
        <ErrorState error={sims.error} />
      ) : !sims.data ? (
        <Skeleton />
      ) : (
        <Panel>
          <div className="overflow-x-auto">
            <table className="table min-w-[760px]">
              <thead>
                <tr>
                  <th>Run</th>
                  <th>Strategy</th>
                  <th>Weather</th>
                  <th className="num">Seed</th>
                  <th className="num">Burned area</th>
                  <th>Outcome</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {sims.data.map((s) => (
                  <tr key={s.id}>
                    <td>
                      <Link className="font-semibold text-violet underline" to={`/engine?run=${s.id}`}>
                        {s.name}
                      </Link>
                      <span className="block text-[0.9rem] text-moss">
                        {when(s.created_at)}, engine {s.engine_version}
                      </span>
                    </td>
                    <td>{strategyName(s.strategy)}</td>
                    <td className="max-w-64 text-moss">{weatherText(s.parameters.weather)}</td>
                    <td className="num">{s.seed}</td>
                    <td className="num font-semibold">{n0(s.metrics.burned_area_ha)} ha</td>
                    <td>
                      {s.metrics.contained ? `Out after ${clock(s.metrics.containment_minutes!)}` : 'Still burning'}
                    </td>
                    <td className="text-right">{!s.shared && bin(`/simulations/${s.id}`, s.name)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </Page>
  )
}

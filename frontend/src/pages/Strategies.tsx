import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { DEFAULT_WEATHER, METRIC_ROWS, WeatherFields } from '../components/domain'
import { Button, Note, Origin, Page, Panel, SelectField, Skeleton, Slider, TextField, useToast } from '../components/ui'
import { useCan, useLandscape, useLandscapes } from '../hooks'
import GridMap, { GridLegend } from '../maps/GridMap'
import { api, message } from '../services/api'
import { STRATEGIES, clock } from '../services/format'
import type { Experiment, Simulation, Strategy } from '../types'

const ORDER: Strategy[] = ['none', 'baseline', 'risk_priority', 'constraint_aware']
export default function Strategies() {
  const lands = useLandscapes(),
    [landId, setLandId] = useState<string>(),
    land = useLandscape(landId ?? lands.data?.[0]?.id).data,
    qc = useQueryClient(),
    nav = useNavigate(),
    toast = useToast(),
    canLab = useCan('experiment')
  const [w, setW] = useState(DEFAULT_WEATHER),
    [seed, setSeed] = useState(7),
    [delay, setDelay] = useState(9),
    [ign, setIgn] = useState<[number, number]>()
  useEffect(() => {
    if (land) setIgn(land.suggested_ignition)
  }, [land?.id]) // eslint-disable-line
  const shared = { landscape_id: land?.id, ignitions: [ign] }
  const run = useMutation({
    mutationFn: async () => {
      const out: Simulation[] = []
      for (const s of ORDER)
        out.push(
          await api<Simulation>('/simulations', {
            json: {
              ...shared,
              name: `Strategy comparison: ${STRATEGIES[s].name}`,
              weather: w,
              seed,
              response_delay: delay,
              strategy: s,
            },
          }),
        )
      return out
    },
    onSuccess: () => {
      for (const k of ['/simulations', '/dashboard']) qc.invalidateQueries({ queryKey: [k] })
    },
  })
  const many = useMutation({
    mutationFn: () =>
      api<Experiment>('/experiments', {
        json: {
          ...shared,
          name: `Strategies over 20 seeds on ${land!.name}`.slice(0, 160),
          runs: 20,
          scenarios: ([...ORDER.slice(1), 'none'] as Strategy[]).map((s) => ({
            name: STRATEGIES[s].name,
            strategy: s,
            weather: w,
            response_delay: delay,
          })),
        },
      }),
    onSuccess: (e) => {
      qc.invalidateQueries({ queryKey: ['/experiments'] })
      nav(`/lab?open=${e.id}`)
    },
  })
  const clear =
    <T,>(f: (v: T) => void) =>
    (v: T) => {
      f(v)
      run.reset()
    }
  const sims = run.data
  return (
    <Page title="Strategy Optimisation">
      <div className="grid gap-6 xl:grid-cols-[330px_minmax(0,1fr)]">
        <form
          className="panel order-2 h-fit space-y-5 p-5 xl:order-1"
          onSubmit={(e) => {
            e.preventDefault()
            run.mutate()
          }}
        >
          <SelectField label="Landscape" value={land?.id ?? ''} onChange={(e) => clear(setLandId)(e.target.value)}>
            {lands.data?.map((l) => (
              <option key={l.id} value={l.id}>
                {l.name}
              </option>
            ))}
          </SelectField>
          <WeatherFields value={w} onChange={clear(setW)} />
          <Slider
            label="Dispatch delay"
            value={delay}
            min={0}
            max={36}
            onChange={clear(setDelay)}
            format={(v) => clock(v * 10)}
          />
          <TextField
            label="Random seed"
            type="number"
            min={0}
            max={2147483647}
            value={seed}
            onChange={(e) => clear(setSeed)(Math.max(0, Math.floor(+e.target.value)))}
          />
          {(run.error || many.error) && <Note tone="error">{message(run.error ?? many.error)}</Note>}
          <Button type="submit" className="w-full" busy={run.isPending} disabled={!land || !ign || many.isPending}>
            Compare on one fire
          </Button>
          {canLab ? (
            <Button
              variant="secondary"
              className="w-full"
              busy={many.isPending}
              disabled={!land || !ign || run.isPending}
              onClick={() => many.mutate()}
            >
              Repeat over 20 seeds
            </Button>
          ) : null}
        </form>
        <div className="order-1 min-w-0 space-y-6 xl:order-2">
          {!land || !ign ? (
            <Skeleton className="h-96" />
          ) : run.isPending ? (
            <Skeleton className="h-[640px]" />
          ) : !sims ? (
            <Panel title="Choose the ignition point">
              <div className="max-w-[620px]">
                <div>
                  <GridMap
                    land={land}
                    ignitions={[ign]}
                    onCell={(r, c) =>
                      land.vegetation[r][c]
                        ? setIgn([r, c])
                        : toast('Nothing burns there. Choose a cell with vegetation.', 'error')
                    }
                    label="Choose where the fire starts"
                  />
                </div>
              </div>
            </Panel>
          ) : (
            <>
              <Panel
                title="How each run ended"
                aside={
                  <div className="flex items-center gap-2">
                    <Button variant="secondary" size="sm" onClick={() => run.reset()}>
                      New set-up
                    </Button>
                    <Origin kind="simulated" />
                  </div>
                }
              >
                <div className="grid grid-cols-2 gap-4 2xl:grid-cols-4">
                  {sims.map((s) => (
                    <figure key={s.id} className="min-w-0">
                      <GridMap
                        land={land}
                        arrays={s.arrays}
                        step={s.series.burned.length}
                        label={`${STRATEGIES[s.strategy].name}: ${s.metrics.burned_area_ha} hectares burned`}
                      />
                      <figcaption className="mt-2 font-semibold">{STRATEGIES[s.strategy].name}</figcaption>
                    </figure>
                  ))}
                </div>
                <div className="mt-4">
                  <GridLegend land={land} state />
                </div>
              </Panel>
              <Panel title="Measures">
                <div className="overflow-x-auto">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Measure</th>
                        {sims.map((s) => (
                          <th key={s.id} className="num">
                            {STRATEGIES[s.strategy].name}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {METRIC_ROWS.map(([k, f]) => (
                        <tr key={k}>
                          <td>{k}</td>
                          {sims.map((s) => (
                            <td key={s.id} className="num font-medium">
                              {f(s.metrics)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="mt-4 flex flex-wrap gap-2">
                  {sims.slice(1).map((s) => (
                    <Link key={s.id} to={`/containment?run=${s.id}`} className="btn btn-secondary btn-sm">
                      Explain {STRATEGIES[s.strategy].name}
                    </Link>
                  ))}
                </div>
              </Panel>
            </>
          )}
        </div>
      </div>
    </Page>
  )
}

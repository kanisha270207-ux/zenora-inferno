import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Evidence, Playback, strategyName, usePlayback } from '../components/domain'
import {
  Bullets,
  Button,
  Details,
  Empty,
  ErrorState,
  Figure,
  Figures,
  Modal,
  Note,
  Origin,
  Page,
  Panel,
  SelectField,
  Skeleton,
  TextField,
  useToast,
} from '../components/ui'
import { useGet, useLandscape } from '../hooks'
import GridMap, { GridLegend } from '../maps/GridMap'
import { api, message } from '../services/api'
import { KINDS, clock, n0, nf, pct } from '../services/format'
import type { Brief, Resource, Simulation, SimulationSummary } from '../types'

function Resources() {
  const list = useGet<Resource[]>('/resources'),
    qc = useQueryClient(),
    toast = useToast()
  const [open, setOpen] = useState(false),
    [f, setF] = useState({ name: '', kind: 'crew', row: '32', col: '32', capacity: '' })
  const done = () => qc.invalidateQueries({ queryKey: ['/resources'] })
  const add = useMutation({
    mutationFn: () =>
      api('/resources', {
        json: { name: f.name, kind: f.kind, row: +f.row, col: +f.col, capacity: f.capacity ? +f.capacity : null },
      }),
    onSuccess: () => {
      done()
      setOpen(false)
      toast('Resource added')
    },
  })
  const flip = useMutation({
    mutationFn: (r: Resource) =>
      api(`/resources/${r.id}`, {
        method: 'PATCH',
        json: { name: r.name, kind: r.kind, row: r.row, col: r.col, available: !r.available },
      }),
    onSuccess: done,
    onError: (e) => toast(message(e), 'error'),
  })
  const del = useMutation({
    mutationFn: (id: string) => api(`/resources/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      done()
      toast('Resource removed')
    },
    onError: (e) => toast(message(e), 'error'),
  })
  const on = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  return (
    <Panel
      title="Available resources"
      aside={
        <Button variant="secondary" size="sm" onClick={() => setOpen(true)}>
          <Plus className="size-4" />
          Add resource
        </Button>
      }
    >
      {list.error ? (
        <ErrorState error={list.error} />
      ) : !list.data ? (
        <Skeleton />
      ) : (
        <div className="overflow-x-auto">
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Type</th>
                <th>Start (row, column)</th>
                <th className="num">Capacity</th>
                <th className="num">Speed</th>
                <th>In new runs</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {list.data.map((r) => (
                <tr key={r.id}>
                  <td className="font-medium">{r.name}</td>
                  <td>{KINDS[r.kind]}</td>
                  <td>
                    {r.row}, {r.col}
                  </td>
                  <td className="num">{r.capacity}</td>
                  <td className="num">{nf(r.speed * 0.6, 0)} km/h</td>
                  <td>
                    {r.shared ? (
                      'Yes, shared set'
                    ) : (
                      <label className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          className="size-4 accent-forest"
                          checked={r.available}
                          onChange={() => flip.mutate(r)}
                        />
                        {r.available ? 'Yes' : 'No'}
                      </label>
                    )}
                  </td>
                  <td className="text-right">
                    {!r.shared && (
                      <button
                        aria-label={`Remove ${r.name}`}
                        onClick={() => del.mutate(r.id)}
                        className="p-1 text-moss hover:text-ember"
                      >
                        <Trash2 className="size-4" />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="Add resource">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault()
            add.mutate()
          }}
        >
          <TextField label="Name" value={f.name} onChange={on('name')} required maxLength={80} />
          <SelectField label="Type" value={f.kind} onChange={on('kind')}>
            {Object.entries(KINDS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </SelectField>
          <div className="grid grid-cols-3 gap-3">
            <TextField label="Row" type="number" min={0} max={63} value={f.row} onChange={on('row')} required />
            <TextField label="Column" type="number" min={0} max={63} value={f.col} onChange={on('col')} required />
            <TextField
              label="Capacity"
              type="number"
              min={1}
              max={20}
              placeholder="Default"
              value={f.capacity}
              onChange={on('capacity')}
            />
          </div>
          {add.error && <Note tone="error">{message(add.error)}</Note>}
          <div className="flex justify-end">
            <Button type="submit" busy={add.isPending}>
              Add resource
            </Button>
          </div>
        </form>
      </Modal>
    </Panel>
  )
}

export default function Containment() {
  const [params, setParams] = useSearchParams()
  const sims = useGet<SimulationSummary[]>('/simulations'),
    runs = sims.data?.filter((s) => s.strategy !== 'none') ?? []
  const id = params.get('run') ?? runs[0]?.id
  const sq = useGet<Simulation>(id ? `/simulations/${id}` : null),
    brief = useGet<Brief>(id ? `/simulations/${id}/brief` : null),
    s = sq.data
  const land = useLandscape(s?.landscape_id).data,
    play = usePlayback(s ? s.series.burned.length - 1 : 0, s?.id)
  const [zone, setZone] = useState<number | null>(null)
  const now = s?.agent_tracks[play.t]
  const lastFor = (name: string) => s?.allocations.filter((a) => a.agent === name && a.step <= play.t).at(-1)
  const shown = zone == null ? s?.allocations : s?.allocations.filter((a) => a.zone === zone)
  return (
    <Page
      title="Containment Intelligence"
      actions={
        <Link to="/strategies" className="btn btn-primary">
          Compare strategies
        </Link>
      }
    >
      {sims.error || sq.error ? (
        <ErrorState error={sims.error ?? sq.error} />
      ) : sims.isPending ? (
        <Skeleton className="h-96" />
      ) : !id ? (
        <Empty
          title="No contained runs yet"
          action={
            <Link to="/strategies" className="btn btn-primary">
              Compare strategies
            </Link>
          }
        />
      ) : !s || !land ? (
        <Skeleton className="h-[600px]" />
      ) : (
        <>
          <div className="max-w-md">
            <SelectField
              label="Run"
              value={id}
              onChange={(e) => {
                setZone(null)
                setParams({ run: e.target.value })
              }}
            >
              {(runs.some((r) => r.id === id) ? runs : [s, ...runs]).map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}, {strategyName(r.strategy)}, seed {r.seed}
                </option>
              ))}
            </SelectField>
          </div>
          <Figures className="grid-cols-2 border-y border-line-strong py-5 md:grid-cols-3 xl:grid-cols-6">
            <Figure
              label="Burned area"
              value={`${n0(s.metrics.burned_area_ha)} ha`}
              note={
                s.metrics.reference_burned_area_ha != null &&
                `${n0(s.metrics.reference_burned_area_ha)} ha with no resources`
              }
            />
            <Figure
              label="Nothing burning after"
              value={s.metrics.contained ? clock(s.metrics.containment_minutes!) : 'Not reached'}
            />
            <Figure
              label="Priority coverage"
              value={s.metrics.priority_coverage == null ? '–' : pct(s.metrics.priority_coverage)}
              note={s.metrics.priority_coverage == null && 'No priority zone threatened'}
            />
            <Figure label="Resources used" value={`${s.metrics.resources_used} of ${s.metrics.resources_available}`} />
            <Figure label="Utilisation" value={pct(s.metrics.resource_utilisation)} />
            <Figure label="Distance travelled" value={`${nf(s.metrics.travel_km)} km`} />
          </Figures>
          <div className="grid gap-6 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
            <Panel title="Priority zones and movements" aside={<Origin kind="simulated" />}>
              <div className="mx-auto max-w-[620px] space-y-4">
                <GridMap
                  land={land}
                  step={play.t}
                  arrays={s.arrays}
                  agents={now}
                  fleet={s.resources}
                  zones={s.zones}
                  highlight={zone}
                  label={`Resources and fire after ${clock(play.t * 10)}`}
                />
                <Playback p={play} />
                <GridLegend land={land} state priority fleet={s.resources} />
              </div>
            </Panel>
            <div className="space-y-6">
              <Panel title={`Status at ${clock(play.t * 10)}`}>
                <table className="table">
                  <thead>
                    <tr>
                      <th className="pl-0!">Resource</th>
                      <th>Status</th>
                      <th>Sent to</th>
                    </tr>
                  </thead>
                  <tbody>
                    {s.resources.map((r, i) => {
                      const a = lastFor(r.name)
                      return (
                        <tr key={r.name}>
                          <td className="pl-0! font-medium">{r.name}</td>
                          <td className="capitalize">{now?.[i][2]}</td>
                          <td>
                            {a ? (
                              <button
                                className="text-violet underline"
                                onClick={() => setZone(zone === a.zone ? null : a.zone)}
                              >
                                Zone {a.zone_label}
                              </button>
                            ) : (
                              '–'
                            )}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </Panel>
              <Panel title="ZENORA INTELLIGENCE">
                {brief.error ? (
                  <ErrorState error={brief.error} />
                ) : !brief.data ? (
                  <Skeleton />
                ) : (
                  <div className="space-y-4">
                    <Bullets items={brief.data.trade_offs} />
                    <h3>Priority zones in play</h3>
                    <ul className="divide-y divide-line">
                      {brief.data.regions.slice(0, 5).map((r) => (
                        <li key={r.zone} className="py-2.5">
                          <button
                            className="font-semibold text-violet underline"
                            onClick={() => setZone(zone === r.zone ? null : r.zone)}
                          >
                            Zone {r.label}
                          </button>
                          <span className="text-moss">
                            {' '}
                            {r.resources_sent.length
                              ? `received ${r.resources_sent.join(', ')}`
                              : r.burned_cells
                                ? 'received no resource'
                                : 'was not reached by fire'}
                          </span>
                          <ul className="mt-1.5 space-y-1.5">
                            {r.reasons.map((x) => (
                              <li key={x.text} className="flex flex-wrap items-baseline gap-x-2">
                                <Origin kind={x.source} />
                                <span className="min-w-0 flex-1 basis-56">{x.text}</span>
                              </li>
                            ))}
                          </ul>
                        </li>
                      ))}
                    </ul>
                    <Details summary={<b>Uncertainty and missing data</b>}>
                      <Bullets items={[...brief.data.uncertainty, ...brief.data.missing]} />
                    </Details>
                    <Evidence items={brief.data.evidence} />
                  </div>
                )}
              </Panel>
            </div>
          </div>
          <Panel
            title="Allocation decisions"
            aside={
              zone != null && (
                <Button size="sm" variant="secondary" onClick={() => setZone(null)}>
                  Show every zone
                </Button>
              )
            }
          >
            {shown?.length ? (
              shown.slice(0, 40).map((a, i) => (
                <Details
                  key={i}
                  summary={
                    <span className="flex flex-wrap gap-x-4">
                      <span className="w-20 text-moss tabular-nums">{clock(a.step * 10)}</span>
                      <b>
                        {a.agent} to zone {a.zone_label}
                      </b>
                      <span className="text-moss">
                        {a.distance_km} km away, {a.burning_cells} cells burning
                      </span>
                    </span>
                  }
                >
                  <div className="grid gap-5 lg:grid-cols-2">
                    <div className="space-y-3">
                      <p className="leading-relaxed">{a.why}</p>
                      <p className="text-moss">Considered {a.considered}.</p>
                      <h3>Constraints</h3>
                      <Bullets items={a.constraints} />
                    </div>
                    <div className="space-y-3">
                      <h3>Alternatives for {a.agent}</h3>
                      {a.alternatives.length ? (
                        <table className="table">
                          <thead>
                            <tr>
                              <th className="pl-0!">Zone</th>
                              <th className="num">Expected loss</th>
                              <th className="num">Arrives in</th>
                              <th className="num">Score</th>
                            </tr>
                          </thead>
                          <tbody>
                            <tr className="font-semibold">
                              <td className="pl-0!">{a.zone_label}, chosen</td>
                              <td className="num">{a.expected_loss}</td>
                              <td className="num">{a.arrival_minutes} min</td>
                              <td className="num">{a.score}</td>
                            </tr>
                            {a.alternatives.map((x) => (
                              <tr key={x.zone_label}>
                                <td className="pl-0!">{x.zone_label}</td>
                                <td className="num">{x.expected_loss}</td>
                                <td className="num">{x.arrival_minutes} min</td>
                                <td className="num">{x.score}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      ) : (
                        <p className="text-moss">No other zone was active.</p>
                      )}
                    </div>
                  </div>
                </Details>
              ))
            ) : (
              <p className="text-moss">
                {zone == null
                  ? 'The fire went out before any resource was sent.'
                  : 'No resource was sent to this zone.'}
              </p>
            )}
            {(shown?.length ?? 0) > 40 && (
              <p className="pt-3 text-moss">Showing the first 40 of {shown!.length} decisions.</p>
            )}
          </Panel>
        </>
      )}
      <Resources />
    </Page>
  )
}

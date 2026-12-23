import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Copy, Download, FileText, Plus, Share2, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import Plot from '../charts/Plot'
import { DEFAULT_WEATHER, WeatherFields } from '../components/domain'
import { NewLandscape } from '../components/NewLandscape'
import {
  Button,
  Empty,
  ErrorState,
  Note,
  Origin,
  Page,
  Panel,
  SelectField,
  Skeleton,
  Slider,
  Tabs,
  TextField,
  useToast,
} from '../components/ui'
import { useCan, useGet, useLandscape, useLandscapes, useMe } from '../hooks'
import GridMap, { GridLegend } from '../maps/GridMap'
import { MOSS, SERIES } from '../maps/palette'
import { api, downloadUrl, message } from '../services/api'
import { STRATEGIES, clock, n0, nf, pct, when } from '../services/format'
import type { Diff, Experiment, ExperimentSummary, Report, Strategy, Weather } from '../types'

interface Draft {
  name: string
  strategy: Strategy
  weather: Weather
  response_delay: number
}
const show = (v: number | undefined, unit: string) =>
  v == null ? '–' : unit === 'share' ? pct(v) : `${nf(v, unit === 'ha' || unit === 'min' ? 0 : 1)}`
const signed = (v: number, unit: string) => (v > 0 ? '+' : v < 0 ? '−' : '') + show(Math.abs(v), unit)

function Difference({ d, unit }: { d: Diff | null | undefined; unit: string }) {
  if (!d) return <span className="text-moss">–</span>
  return (
    <span title={`${d.pairs} matched pairs`}>
      <b className={d.clear ? 'text-ink' : 'font-normal text-moss'}>{signed(d.mean, unit)}</b>
      <span className="block text-[0.85rem] text-moss">
        {d.clear ? `${signed(d.low, unit)} to ${signed(d.high, unit)}` : 'No clear difference'}
      </span>
    </span>
  )
}

export function ExperimentView({ e }: { e: Experiment }) {
  const land = useLandscape(e.landscape_id).data,
    qc = useQueryClient(),
    toast = useToast(),
    me = useMe().data!,
    team = useCan('team')
  const sc = e.results.scenarios
  const [a, setA] = useState(0),
    [b, setB] = useState(1)
  const chart = useMemo(
    () =>
      sc.flatMap((s, k) => {
        const x = s.per_seed.burned_area_ha as number[],
          q = [...x].sort((m, n) => m - n),
          at = (f: number) => q[Math.round(f * (q.length - 1))]
        return [
          {
            type: 'scatter',
            mode: 'lines',
            x: [at(0.25), at(0.75)],
            y: [k, k],
            line: { color: SERIES[s.strategy], width: 22 },
            opacity: 0.22,
            hoverinfo: 'skip',
          },
          {
            type: 'scatter',
            mode: 'markers',
            x,
            y: x.map((_, i) => k + (((i * 7) % 11) / 10 - 0.5) * 0.42),
            marker: { color: SERIES[s.strategy], size: 8, opacity: 0.75, line: { color: '#fffdf9', width: 1 } },
            text: e.results.seeds.map((n) => `seed ${n}`),
            hovertemplate: `${s.name.replace(/[<>&]/g, '')}: %{x:,.0f} ha, %{text}<extra></extra>`,
          },
          {
            type: 'scatter',
            mode: 'markers',
            x: [s.stats.burned_area_ha!.mean],
            y: [k],
            marker: { symbol: 'line-ns', size: 30, line: { color: '#20342c', width: 2.5 } },
            hovertemplate: 'Mean %{x:,.0f} ha<extra></extra>',
          },
        ]
      }),
    [e],
  ) // eslint-disable-line
  const layout = useMemo(
    () => ({
      showlegend: false,
      hovermode: 'closest',
      xaxis: { title: 'Burned area in each run (ha)', rangemode: 'tozero' },
      yaxis: {
        range: [sc.length - 0.5, -0.5],
        tickvals: sc.map((_, i) => i),
        ticktext: sc.map((s) => (s.name.length > 24 ? s.name.slice(0, 23) + '…' : s.name).replace(/[<>&]/g, '')),
        showgrid: false,
        tickfont: { color: MOSS, size: 13 },
      },
    }),
    [e],
  ) // eslint-disable-line
  const report = useMutation({
    mutationFn: () => api<Report>('/reports', { json: { subject: 'experiment', subject_id: e.id } }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['/reports'] })
      toast('Report saved in the Research Centre')
    },
    onError: (x) => toast(message(x), 'error'),
  })
  const share = useMutation({
    mutationFn: () => api(`/experiments/${e.id}/sharing`, { method: 'PUT', json: { shared: !e.shared_with_team } }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [`/experiments/${e.id}`] })
      qc.invalidateQueries({ queryKey: ['/experiments'] })
      toast(e.shared_with_team ? 'No longer shared' : 'Shared with your team')
    },
    onError: (x) => toast(message(x), 'error'),
  })
  const picker = (v: number, set: (n: number) => void, label: string) => (
    <select className="input" aria-label={label} value={v} onChange={(x) => set(+x.target.value)}>
      {sc.map((s, i) => (
        <option key={i} value={i}>
          {s.name}
        </option>
      ))}
    </select>
  )
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-[1.7rem]!">{e.name}</h2>
          <p className="text-moss">
            {e.runs} runs per scenario, seeds {e.seeds[0]} to {e.seeds[1]}, {when(e.created_at)}
          </p>
          {e.notes && <p className="mt-1 max-w-[70ch]">{e.notes}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          {team && me.organisation && e.user_id === me.id && (
            <Button variant="secondary" size="sm" busy={share.isPending} onClick={() => share.mutate()}>
              <Share2 className="size-4" />
              {e.shared_with_team ? 'Stop sharing' : 'Share with team'}
            </Button>
          )}
          <Button variant="secondary" size="sm" busy={report.isPending} onClick={() => report.mutate()}>
            <FileText className="size-4" />
            Save report
          </Button>
          <a className="btn btn-secondary btn-sm" href={downloadUrl(`/exports/experiments/${e.id}.csv`)}>
            <Download className="size-4" />
            CSV
          </a>
        </div>
      </div>
      <Panel title="Findings" aside={<Origin kind="simulated" />}>
        <ul className="space-y-3">
          {sc.slice(1).map((s) => (
            <li key={s.name} className="grid gap-x-5 gap-y-1 leading-relaxed md:grid-cols-[13rem_minmax(0,1fr)]">
              <b className="flex items-baseline gap-2">
                <span className="size-2.5 shrink-0 rounded-full" style={{ background: SERIES[s.strategy] }} />
                {s.name}
              </b>
              <span>{s.explanation}</span>
            </li>
          ))}
        </ul>
      </Panel>
      <Panel title="Every run">
        <Plot data={chart} layout={layout} height={80 + sc.length * 72} label="Burned area of each run by scenario" />
      </Panel>
      <Panel title="Side by side">
        <div className="overflow-x-auto">
          <table className="table min-w-[640px]">
            <thead>
              <tr>
                <th>Measure</th>
                {sc.map((s) => (
                  <th key={s.name} className="num">
                    {s.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries(e.results.measures).map(([k, m]) => (
                <tr key={k}>
                  <td>
                    {m.label}
                    {m.unit !== 'share' && <span className="text-moss"> ({m.unit})</span>}
                  </td>
                  {sc.map((s, i) => (
                    <td key={s.name} className="num">
                      <span className="font-semibold">{show(s.stats[k]?.mean, m.unit)}</span>
                      {i > 0 && (
                        <span className="block">
                          <Difference d={s.difference[k]} unit={m.unit} />
                        </span>
                      )}
                    </td>
                  ))}
                </tr>
              ))}
              <tr>
                <td>Runs that went out</td>
                {sc.map((s) => (
                  <td key={s.name} className="num font-semibold">
                    {s.contained_runs} of {e.runs}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </Panel>
      <Panel title="Where it burned">
        {land ? (
          <>
            <div className="grid gap-6 md:grid-cols-2">
              {(
                [
                  [a, setA, 'Left scenario'],
                  [b, setB, 'Right scenario'],
                ] as const
              ).map(([v, set, l]) => (
                <div key={l} className="space-y-3">
                  {picker(v, set, l)}
                  <GridMap
                    land={land}
                    base="probability"
                    probability={sc[v].burn_probability}
                    ignitions={e.configuration.ignitions}
                    label={`Burn probability for ${sc[v].name}`}
                  />
                </div>
              ))}
            </div>
            <div className="mt-4">
              <GridLegend land={land} base="probability" />
            </div>
          </>
        ) : (
          <Skeleton className="h-96" />
        )}
      </Panel>
    </div>
  )
}

export default function Lab() {
  const [params, setParams] = useSearchParams(),
    qc = useQueryClient(),
    toast = useToast(),
    lands = useLandscapes(),
    saved = useGet<ExperimentSummary[]>('/experiments')
  const openId = params.get('open'),
    exp = useGet<Experiment>(openId ? `/experiments/${openId}` : null)
  const [landId, setLandId] = useState<string>(),
    land = useLandscape(landId ?? lands.data?.[0]?.id).data
  const [name, setName] = useState('New experiment'),
    [notes, setNotes] = useState(''),
    [ign, setIgn] = useState<[number, number][]>([]),
    [runs, setRuns] = useState(20),
    [first, setFirst] = useState(1),
    [at, setAt] = useState(0)
  const [sc, setSc] = useState<Draft[]>([
    { name: 'Baseline', strategy: 'baseline', weather: DEFAULT_WEATHER, response_delay: 9 },
    { name: 'Dispatch 60 min sooner', strategy: 'baseline', weather: DEFAULT_WEATHER, response_delay: 3 },
  ])
  useEffect(() => {
    if (land) setIgn([land.suggested_ignition])
  }, [land?.id]) // eslint-disable-line
  const i = Math.min(at, sc.length - 1),
    cur = sc[i],
    set = (p: Partial<Draft>) => setSc(sc.map((s, k) => (k === i ? { ...s, ...p } : s)))
  const run = useMutation({
    mutationFn: () =>
      api<Experiment>('/experiments', {
        json: { landscape_id: land!.id, name, notes, ignitions: ign, runs, first_seed: first, scenarios: sc },
      }),
    onSuccess: (e) => {
      qc.setQueryData([`/experiments/${e.id}`], e)
      for (const k of ['/experiments', '/dashboard']) qc.invalidateQueries({ queryKey: [k] })
      setParams({ open: e.id })
      toast('Experiment saved')
    },
  })
  const add = () => {
    let n = `Scenario ${sc.length + 1}`
    while (sc.some((s) => s.name === n)) n += ' copy'
    setSc([...sc, { ...cur, name: n }])
    setAt(sc.length)
  }
  return (
    <Page
      title="INFERNO LAB"
      actions={openId ? <Button onClick={() => setParams({})}>New experiment</Button> : undefined}
    >
      {openId ? (
        exp.error ? (
          <ErrorState error={exp.error} />
        ) : exp.data ? (
          <ExperimentView e={exp.data} />
        ) : (
          <Skeleton className="h-[600px]" />
        )
      ) : (
        <>
          <Panel title="Saved experiments">
            {saved.error ? (
              <ErrorState error={saved.error} />
            ) : !saved.data ? (
              <Skeleton className="h-32" />
            ) : saved.data.length ? (
              <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                {saved.data.slice(0, 6).map((e) => {
                  const most = Math.max(...e.scenarios.map((x) => x.burned_area_ha?.mean ?? 0), 1)
                  return (
                    <li key={e.id}>
                      <button
                        onClick={() => setParams({ open: e.id })}
                        className="flex size-full flex-col rounded-[10px] border border-line-strong p-4 text-left transition-colors hover:border-sage hover:bg-sage-tint"
                      >
                        <b className="leading-snug">{e.name}</b>
                        <span className="mt-0.5 mb-3 text-[0.87rem] text-moss">
                          {when(e.created_at)}
                          {e.shared_with_team && ', shared with your team'}
                        </span>
                        <span className="mt-auto w-full space-y-1.5 text-[0.9rem]">
                          {e.scenarios.map((x) => (
                            <span key={x.name} className="block">
                              <span className="flex justify-between gap-3">
                                <span className="truncate">{x.name}</span>
                                <span className="tabular-nums">{n0(x.burned_area_ha?.mean)} ha</span>
                              </span>
                              <span className="block h-1.5 rounded bg-line/70">
                                <span
                                  className="block h-1.5 rounded"
                                  style={{
                                    width: `${((x.burned_area_ha?.mean ?? 0) / most) * 100}%`,
                                    background: SERIES[x.strategy],
                                  }}
                                />
                              </span>
                            </span>
                          ))}
                        </span>
                      </button>
                    </li>
                  )
                })}
              </ul>
            ) : (
              <Empty title="Nothing saved yet" />
            )}
          </Panel>
          <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
            <Panel title="Shared by every scenario">
              <div className="space-y-4">
                <TextField
                  label="Question or name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  maxLength={160}
                  required
                />
                <div>
                  <SelectField label="Landscape" value={land?.id ?? ''} onChange={(e) => setLandId(e.target.value)}>
                    {lands.data?.map((l) => (
                      <option key={l.id} value={l.id}>
                        {l.name}
                      </option>
                    ))}
                  </SelectField>
                  <NewLandscape onMade={setLandId} />
                </div>
                {land ? (
                  <div>
                    <p className="mb-1.5 font-semibold">Ignition</p>
                    <GridMap
                      land={land}
                      ignitions={ign}
                      onCell={(r, c) =>
                        land.vegetation[r][c]
                          ? setIgn([[r, c]])
                          : toast('Nothing burns there. Choose a cell with vegetation.', 'error')
                      }
                      label="Choose the ignition cell"
                      className="max-w-[420px]"
                    />
                  </div>
                ) : (
                  <Skeleton className="aspect-square max-w-[420px]" />
                )}
                <Slider
                  label="Runs per scenario"
                  value={runs}
                  min={5}
                  max={50}
                  onChange={setRuns}
                  format={(v) => `${v} seeds`}
                />
                <TextField
                  label="First seed"
                  type="number"
                  min={0}
                  max={1073741824}
                  value={first}
                  onChange={(e) => setFirst(Math.max(0, Math.floor(+e.target.value)))}
                />
                <TextField
                  label="Notes"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  maxLength={4000}
                  placeholder="Optional"
                />
              </div>
            </Panel>
            <Panel
              title="Scenarios"
              aside={
                <Button variant="secondary" size="sm" disabled={sc.length >= 5} onClick={add}>
                  <Plus className="size-4" />
                  Add scenario
                </Button>
              }
            >
              <div className="space-y-5">
                <Tabs
                  label="Scenario"
                  value={String(i)}
                  onChange={(v) => setAt(+v)}
                  options={sc.map((s, k) => [String(k), s.name || `Scenario ${k + 1}`])}
                />
                <TextField
                  label={i ? 'Scenario name' : 'Scenario name (the baseline)'}
                  value={cur.name}
                  maxLength={160}
                  onChange={(e) => set({ name: e.target.value })}
                />
                <SelectField
                  label="Response strategy"
                  value={cur.strategy}
                  onChange={(e) => set({ strategy: e.target.value as Strategy })}
                >
                  {Object.entries(STRATEGIES).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v.name}
                    </option>
                  ))}
                </SelectField>
                {cur.strategy !== 'none' && (
                  <Slider
                    label="Dispatch delay"
                    value={cur.response_delay}
                    min={0}
                    max={36}
                    onChange={(v) => set({ response_delay: v })}
                    format={(v) => clock(v * 10)}
                  />
                )}
                <WeatherFields value={cur.weather} onChange={(weather) => set({ weather })} />
                {i > 0 && (
                  <div className="flex gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() =>
                        set({ weather: sc[0].weather, strategy: sc[0].strategy, response_delay: sc[0].response_delay })
                      }
                    >
                      <Copy className="size-4" />
                      Reset to baseline settings
                    </Button>
                    {sc.length > 2 && (
                      <Button
                        variant="danger"
                        size="sm"
                        onClick={() => {
                          setSc(sc.filter((_, k) => k !== i))
                          setAt(0)
                        }}
                      >
                        <Trash2 className="size-4" />
                        Remove
                      </Button>
                    )}
                  </div>
                )}
                {run.error && <Note tone="error">{message(run.error)}</Note>}
                <Button
                  className="w-full"
                  busy={run.isPending}
                  disabled={!land || !ign.length || !name.trim() || sc.some((s) => !s.name.trim())}
                  onClick={() => run.mutate()}
                >
                  {run.isPending
                    ? `Running ${n0(runs * sc.length)} fires`
                    : `Run experiment (${n0(runs * sc.length)} fires)`}
                </Button>
              </div>
            </Panel>
          </div>
        </>
      )}
    </Page>
  )
}

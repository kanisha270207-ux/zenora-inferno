import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Download, FileText, ShieldCheck } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import Plot from '../charts/Plot'
import {
  DEFAULT_WEATHER,
  METRIC_ROWS,
  Playback,
  WeatherFields,
  strategyName,
  usePlayback,
  weatherText,
} from '../components/domain'
import { NewLandscape } from '../components/NewLandscape'
import {
  Button,
  Details,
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
import { useCan, useGet, useLandscape, useLandscapes } from '../hooks'
import GridMap, { GridLegend, type Base } from '../maps/GridMap'
import Terrain3D from '../maps/Terrain3D'
import { INK, SERIES } from '../maps/palette'
import { api, downloadUrl, message } from '../services/api'
import { STRATEGIES, clock, day, n0 } from '../services/format'
import type { PredictionSummary, Report, Simulation, Strategy, Weather } from '../types'

export function SeriesChart({ sim, t }: { sim: Simulation; t?: number }) {
  const { data, layout } = useMemo(() => {
    const x = sim.series.burned.map((_, i) => (i * sim.step_minutes) / 60),
      ref = sim.series.reference_burned
    return {
      data: [
        ...(ref
          ? [
              {
                type: 'scatter',
                mode: 'lines',
                name: 'Same fire, no resources',
                x: ref.map((_, i) => i / 6),
                y: ref,
                line: { color: SERIES.none, width: 2, dash: 'dot' },
                hovertemplate: '%{y:,} ha',
              },
            ]
          : []),
        {
          type: 'scatter',
          mode: 'lines',
          name: strategyName(sim.strategy),
          x,
          y: sim.series.burned,
          line: { color: SERIES[sim.strategy], width: 2.5 },
          hovertemplate: '%{y:,} ha',
        },
      ],
      layout: {
        hovermode: 'x unified',
        showlegend: !!ref,
        margin: { l: 8, r: 12, t: ref ? 34 : 10, b: 8 },
        xaxis: { title: 'Hours since ignition', showgrid: false },
        yaxis: { title: 'Burned area (ha)', rangemode: 'tozero' },
        shapes:
          t == null
            ? []
            : [
                {
                  type: 'line',
                  x0: t / 6,
                  x1: t / 6,
                  yref: 'paper',
                  y0: 0,
                  y1: 1,
                  line: { color: INK, width: 1, dash: 'dot' },
                },
              ],
        transition: undefined,
      },
    }
  }, [sim, t])
  return <Plot data={data} layout={layout} label="Line chart of burned area over time" height={270} />
}

/** Weather handed over by a dataset, or the usual start values. */
function fromUrl(text: string | null): Weather {
  try {
    return { ...DEFAULT_WEATHER, ...(text ? JSON.parse(text) : {}) }
  } catch {
    return DEFAULT_WEATHER
  }
}

export default function EnginePage() {
  const [params, setParams] = useSearchParams(),
    qc = useQueryClient(),
    toast = useToast(),
    canReport = useCan('analytics'),
    canExport = useCan('export')
  const lands = useLandscapes(),
    preds = useGet<PredictionSummary[]>('/predictions')
  const runId = params.get('run'),
    simQ = useGet<Simulation>(runId ? `/simulations/${runId}` : null)
  const sim = runId ? simQ.data : undefined
  const [landId, setLandId] = useState<string | undefined>(params.get('land') ?? undefined),
    [ign, setIgn] = useState<[number, number][]>([]),
    [w, setW] = useState<Weather>(() => fromUrl(params.get('weather')))
  const [view, setView] = useState<'map' | '3d'>('map')
  const [strategy, setStrategy] = useState<Strategy>('constraint_aware'),
    [name, setName] = useState('Simulation'),
    [seed, setSeed] = useState(42),
    [hours, setHours] = useState(12),
    [delay, setDelay] = useState(9),
    [p0, setP0] = useState(0.3),
    [predId, setPred] = useState(''),
    [base, setBase] = useState<Base>('vegetation')
  const land = useLandscape(sim?.landscape_id ?? landId ?? lands.data?.[0]?.id).data
  useEffect(() => {
    if (land && !sim) {
      setLandId(land.id)
      setIgn([land.suggested_ignition])
    }
  }, [land?.id]) // eslint-disable-line
  useEffect(() => {
    if (sim) {
      const p = sim.parameters
      setLandId(sim.landscape_id)
      setIgn(p.ignitions)
      setW(p.weather)
      setStrategy(sim.strategy)
      setSeed(sim.seed)
      setHours(p.max_steps / 6)
      setDelay(p.response_delay)
      setP0(p.base_probability)
      setName(sim.name)
      setPred(sim.prediction_id ?? '')
    }
  }, [sim?.id]) // eslint-disable-line
  const play = usePlayback(sim ? sim.series.burned.length - 1 : 0, sim?.id)
  const edit =
    <T,>(f: (v: T) => void) =>
    (v: T) => {
      f(v)
      if (runId) setParams({}, { replace: true })
    }
  const changeLand = (id: string) => {
    edit(setLandId)(id)
    setPred('')
  } // a risk map belongs to one landscape
  const run = useMutation({
    mutationFn: () =>
      api<Simulation>('/simulations', {
        json: {
          landscape_id: land!.id,
          name: name.trim() || 'Simulation',
          ignitions: ign,
          weather: w,
          strategy,
          seed,
          max_steps: hours * 6,
          response_delay: delay,
          base_probability: p0,
          prediction_id: predId || null,
        },
      }),
    onSuccess: (s) => {
      qc.setQueryData([`/simulations/${s.id}`], s)
      setParams({ run: s.id })
      for (const k of ['/simulations', '/dashboard']) qc.invalidateQueries({ queryKey: [k] })
      if (window.innerWidth < 1280) document.getElementById('stage')?.scrollIntoView({ behavior: 'smooth' })
    },
  })
  const verify = useMutation({
    mutationFn: () =>
      api<{ identical: boolean; cells_compared: number }>(`/simulations/${sim!.id}/verify`, { method: 'POST' }),
    onSuccess: (r) =>
      r.identical
        ? toast(`Reproduced. All ${n0(r.cells_compared)} cells match.`)
        : toast('The rerun does not match the stored result.', 'error'),
    onError: (e) => toast(message(e), 'error'),
  })
  const report = useMutation({
    mutationFn: () => api<Report>('/reports', { json: { subject: 'simulation', subject_id: sim!.id } }),
    onSuccess: () => {
      toast('Report saved in the Research Centre')
      qc.invalidateQueries({ queryKey: ['/reports'] })
    },
    onError: (e) => toast(message(e), 'error'),
  })
  const pickCell = (r: number, c: number) => {
    if (!land!.vegetation[r][c]) return toast('Nothing burns there. Choose a cell with vegetation.', 'error')
    const has = ign.some(([a, b]) => a === r && b === c)
    edit(setIgn)(
      has
        ? ign.length > 1
          ? ign.filter(([a, b]) => a !== r || b !== c)
          : ign
        : ign.length >= 10
          ? [...ign.slice(1), [r, c]]
          : ign.length === 1
            ? [[r, c]]
            : [...ign, [r, c]],
    )
  }
  const usable = preds.data?.filter((p) => p.scope === 'landscape' && p.landscape_id === land?.id) ?? []
  return (
    <Page title="INFERNO ENGINE">
      <div className="grid gap-6 xl:grid-cols-[330px_minmax(0,1fr)]">
        <form
          className="panel order-2 h-fit space-y-5 p-5 xl:order-1"
          onSubmit={(e) => {
            e.preventDefault()
            run.mutate()
          }}
        >
          <div className="space-y-3">
            <SelectField
              label="Landscape"
              value={sim?.landscape_id ?? landId ?? ''}
              onChange={(e) => changeLand(e.target.value)}
            >
              {lands.data?.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </SelectField>
            <NewLandscape onMade={changeLand} />
          </div>
          <WeatherFields value={w} onChange={edit(setW)} />
          <SelectField
            label="Response"
            value={strategy}
            onChange={(e) => edit(setStrategy)(e.target.value as Strategy)}
          >
            {Object.entries(STRATEGIES).map(([k, v]) => (
              <option key={k} value={k}>
                {v.name}
              </option>
            ))}
          </SelectField>
          {strategy !== 'none' && (
            <Slider
              label="Dispatch delay"
              value={delay}
              min={0}
              max={36}
              onChange={edit(setDelay)}
              format={(v) => clock(v * 10)}
            />
          )}
          <Slider
            label="Longest run"
            value={hours}
            min={1}
            max={24}
            onChange={edit(setHours)}
            format={(v) => `${v} h`}
          />
          <Details summary={<b>Advanced</b>}>
            <div className="space-y-4">
              <TextField label="Name" value={name} maxLength={160} onChange={(e) => edit(setName)(e.target.value)} />
              <TextField
                label="Random seed"
                type="number"
                min={0}
                max={2147483647}
                value={seed}
                onChange={(e) => edit(setSeed)(Math.max(0, Math.floor(+e.target.value)))}
              />
              <Slider
                label="Base spread probability"
                value={p0}
                min={0.1}
                max={0.9}
                step={0.05}
                onChange={edit(setP0)}
                format={(v) => v.toFixed(2)}
              />
              <SelectField
                label="Risk map for priorities"
                value={predId}
                onChange={(e) => edit(setPred)(e.target.value)}
              >
                {<option value="">None</option>}
                {usable.map((p) => (
                  <option key={p.id} value={p.id}>
                    {day(p.inputs.date)}, {p.model.name} v{p.model.version}
                  </option>
                ))}
              </SelectField>
            </div>
          </Details>
          {run.error && <Note tone="error">{message(run.error)}</Note>}
          <Button type="submit" className="w-full" busy={run.isPending} disabled={!land}>
            {run.isPending ? 'Running' : 'Run simulation'}
          </Button>
        </form>
        <div id="stage" className="order-1 min-w-0 scroll-mt-20 space-y-6 xl:order-2">
          {simQ.error ? (
            <ErrorState error={simQ.error} />
          ) : !land || (runId && !sim) ? (
            <Skeleton className="aspect-square max-h-[720px]" />
          ) : (
            <>
              <div className="grid gap-6 2xl:grid-cols-[minmax(0,1.5fr)_minmax(300px,1fr)]">
                <Panel
                  title={sim ? sim.name : 'Choose the ignition point'}
                  aside={
                    <div className="flex flex-wrap items-center gap-2">
                      {sim && (
                        <Button variant="secondary" size="sm" onClick={() => setParams({})}>
                          New set-up
                        </Button>
                      )}
                      <Tabs
                        label="View"
                        value={view}
                        onChange={setView}
                        options={[
                          ['map', 'Map'],
                          ['3d', '3D'],
                        ]}
                      />
                      <Tabs
                        label="Grid colouring"
                        value={base}
                        onChange={setBase}
                        options={[
                          ['vegetation', 'Vegetation'],
                          ['elevation', 'Elevation'],
                        ]}
                      />
                    </div>
                  }
                >
                  <div className="mx-auto max-w-[680px] space-y-4">
                    {view === '3d' ? (
                      <Terrain3D
                        land={land}
                        base={base}
                        step={play.t}
                        arrays={sim?.arrays}
                        ignitions={ign}
                        label={land.name}
                      />
                    ) : (
                      <GridMap
                        land={land}
                        base={base}
                        step={play.t}
                        arrays={sim?.arrays}
                        ignitions={sim && play.t ? undefined : ign}
                        agents={sim?.agent_tracks[play.t]}
                        fleet={sim?.resources}
                        onCell={sim ? undefined : pickCell}
                        label={
                          sim
                            ? `Simulated fire after ${clock(play.t * 10)}: ${sim.series.burned[play.t]} hectares burned`
                            : 'Landscape grid. Choose an ignition cell.'
                        }
                      />
                    )}
                    {sim && <Playback p={play} />}
                    <GridLegend land={land} base={base} state={!!sim} fleet={sim?.resources} />
                  </div>
                </Panel>
                <div className="space-y-6">
                  {sim ? (
                    <>
                      <Panel title="Now" aside={<Origin kind="simulated" />}>
                        <dl className="grid grid-cols-2 gap-4">
                          <div>
                            <dt className="text-moss">Burned</dt>
                            <dd className="text-[1.9rem] leading-tight font-semibold tabular-nums">
                              {n0(sim.series.burned[play.t])} ha
                            </dd>
                          </div>
                          <div>
                            <dt className="text-moss">Burning</dt>
                            <dd className="text-[1.9rem] leading-tight font-semibold text-ember tabular-nums">
                              {n0(sim.series.burning[play.t])} ha
                            </dd>
                          </div>
                        </dl>
                        <p className="mt-3 text-moss">{weatherText(sim.parameters.weather)}</p>
                      </Panel>
                      <Panel title="Result">
                        <table className="table">
                          <tbody>
                            {METRIC_ROWS.filter(
                              ([k]) => sim.strategy !== 'none' || METRIC_ROWS.findIndex(([x]) => x === k) < 3,
                            ).map(([k, f]) => (
                              <tr key={k}>
                                <td className="pl-0! text-moss">{k}</td>
                                <td className="num pr-0! font-semibold">{f(sim.metrics)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                        <div className="mt-4 flex flex-wrap gap-2">
                          <Button variant="secondary" size="sm" busy={verify.isPending} onClick={() => verify.mutate()}>
                            <ShieldCheck className="size-4" />
                            Verify
                          </Button>
                          {canReport && (
                            <Button
                              variant="secondary"
                              size="sm"
                              busy={report.isPending}
                              onClick={() => report.mutate()}
                            >
                              <FileText className="size-4" />
                              Save report
                            </Button>
                          )}
                          {canExport && (
                            <a
                              className="btn btn-secondary btn-sm"
                              href={downloadUrl(`/exports/simulations/${sim.id}.csv`)}
                            >
                              <Download className="size-4" />
                              CSV
                            </a>
                          )}
                          {sim.strategy !== 'none' && (
                            <Link className="btn btn-secondary btn-sm" to={`/containment?run=${sim.id}`}>
                              Explain
                            </Link>
                          )}
                        </div>
                      </Panel>
                    </>
                  ) : (
                    <Panel title="Landscape">
                      <table className="table">
                        <tbody>
                          {Object.entries(land.provenance).map(([k, v]) => (
                            <tr key={k}>
                              <td className="pl-0! capitalize">
                                {k.replace('_', ' ')}
                                <span className="block text-[0.87rem] text-moss normal-case">{v.source}</span>
                              </td>
                              <td className="pr-0! text-right">
                                <Origin kind={v.kind} />
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </Panel>
                  )}
                </div>
              </div>
              {sim && (
                <Panel title="Burned area over time" aside={<Origin kind="simulated" />}>
                  <SeriesChart sim={sim} t={play.on ? undefined : play.t} />
                </Panel>
              )}
            </>
          )}
        </div>
      </div>
    </Page>
  )
}

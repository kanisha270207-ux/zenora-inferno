import { ArrowDown, Download } from 'lucide-react'
import { useEffect, useState } from 'react'
import {
  Bullets,
  Details,
  Empty,
  ErrorState,
  Figure,
  Figures,
  Origin,
  Page,
  Panel,
  Skeleton,
  Tabs,
} from '../components/ui'
import { useCan, useGet } from '../hooks'
import BlazeMap, { BlazeLegend, type Layer } from '../maps/BlazeMap'
import { downloadUrl } from '../services/api'
import { clock, compass, n0, pct } from '../services/format'
import type { BlazeIndex, Checkpoint, Plan } from '../types/blazewatch'

const PLANS: Record<Plan, string> = { optimised: 'Blazewatch', risk: 'Highest risk', nearest: 'Nearest fire' }
const FIRE: Record<string, string> = { BLIND01: 'Fire 1', BLIND02: 'Fire 2', CAL01: 'Reference fire' }
const METHODS = ['Zenora reconstruction', 'Latest reading', 'No sensors']
const range = (a: number[]) => `${n0(a[0])} to ${n0(a[2])}`

function Sensors({ d }: { d: Checkpoint }) {
  const steps = d.sensors[0].bias.length,
    w = 100 / steps
  return (
    <div className="grid gap-x-8 gap-y-5 sm:grid-cols-2">
      {d.sensors.map((s) => {
        const worst = s.bias.reduce((m, b, i) => (Math.abs(b) > Math.abs(s.bias[m]) ? i : m), 0),
          drift = Math.abs(s.bias[worst]) > 0.05
        return (
          <figure key={s.source}>
            <figcaption className="flex justify-between gap-2">
              <b>{s.source.replace('_', ' ')}</b>
              <span className={drift ? 'font-medium text-ember' : 'text-moss'}>
                {drift
                  ? `${s.bias[worst] > 0 ? 'Reads high' : 'Reads low'} around step ${worst * 4 + 2}`
                  : 'No clear drift'}
              </span>
            </figcaption>
            <svg
              viewBox="0 0 100 34"
              preserveAspectRatio="none"
              className="mt-1.5 h-20 w-full"
              role="img"
              aria-label={`Estimated bias of ${s.source} over time, at most ${s.bias[worst].toFixed(2)}`}
            >
              <line x1={0} x2={100} y1={17} y2={17} stroke="#cfc4b2" strokeWidth={0.4} />
              {s.bias.map((b, i) => {
                const h = Math.min(Math.abs(b) / 0.2, 1) * 16
                return (
                  <rect
                    key={i}
                    x={i * w + 0.4}
                    width={w - 0.8}
                    y={b > 0 ? 17 - h : 17}
                    height={Math.max(h, 0.4)}
                    fill={Math.abs(b) > 0.05 ? '#d9764f' : '#829b83'}
                  >
                    <title>{`Steps ${i * 4} to ${i * 4 + 3}: bias ${b.toFixed(2)}, spread ${s.spread[i].toFixed(2)}, ${s.readings[i] ?? 0} readings`}</title>
                  </rect>
                )
              })}
            </svg>
            <p className="text-[0.87rem] text-moss">
              Largest offset {s.bias[worst] >= 0 ? '+' : '−'}
              {Math.abs(s.bias[worst]).toFixed(2)}, {n0(s.readings.reduce((a, b) => a + b, 0))} readings used
            </p>
          </figure>
        )
      })}
    </div>
  )
}

export default function Blazewatch() {
  const idx = useGet<BlazeIndex>('/blazewatch'),
    canExport = useCan('export')
  const [sc, setSc] = useState('BLIND01'),
    [step, setStep] = useState(18),
    [layer, setLayer] = useState<Layer>('new_affected_6'),
    [plan, setPlan] = useState<Plan>('optimised'),
    [pick, setPick] = useState<number | null>(null)
  const info = idx.data?.scenarios.find((s) => s.id === sc),
    q = useGet<Checkpoint>(info?.checkpoints.includes(step) ? `/blazewatch/${sc}/${step}` : null),
    d = q.data
  useEffect(() => {
    setPick(null)
  }, [sc, step, plan])
  useEffect(() => {
    if (layer === 'check' && sc !== 'CAL01') setLayer('affected_now')
  }, [sc]) // eslint-disable-line
  const layers: [Layer, string][] = [
    ['burning_now', 'Burning'],
    ['affected_now', 'Affected'],
    ['new_affected_3', 'New in 30 min'],
    ['new_affected_6', 'New in 60 min'],
    ['unsure', 'Uncertainty'],
    ['unseen', 'Blind spots'],
    ...(sc === 'CAL01' ? [['check', 'Compare'] as [Layer, string]] : []),
  ]
  if (idx.error)
    return (
      <Page title="BLAZEWATCH">
        <ErrorState error={idx.error} retry={() => idx.refetch()} />
      </Page>
    )
  if (!idx.data)
    return (
      <Page title="BLAZEWATCH">
        <Skeleton className="h-[600px]" />
      </Page>
    )
  const chosen = d?.plans[plan],
    s120 = (p: Plan) => d!.plans[p].from_true_state?.['120'] ?? d!.plans[p].score['120']
  return (
    <Page
      title="BLAZEWATCH"
      actions={
        canExport && idx.data.files.length > 0
          ? idx.data.files.map((f) => (
              <a key={f} href={downloadUrl(`/blazewatch/files/${f}`)} className="btn btn-secondary btn-sm">
                <Download className="size-4" />
                {
                  {
                    'blind_forecasts.csv': 'Forecasts',
                    'containment_plan.csv': 'Unit plan',
                    'evaluation.md': 'Evaluation',
                  }[f]
                }
              </a>
            ))
          : undefined
      }
    >
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <Tabs
          label="Scenario"
          value={sc}
          onChange={setSc}
          options={[...idx.data.scenarios]
            .sort((a, b) => FIRE[a.id].localeCompare(FIRE[b.id]))
            .map((s) => [s.id, FIRE[s.id]])}
        />
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Checkpoint">
          {[18, 30, 42, 54, 66].map((k) => (
            <button
              key={k}
              aria-pressed={k === step}
              disabled={!info?.checkpoints.includes(k)}
              onClick={() => setStep(k)}
              className={`min-h-10 rounded-lg border px-3.5 text-left leading-tight font-semibold transition-colors disabled:opacity-40 ${k === step ? 'border-forest bg-forest text-cream' : 'border-line-strong bg-surface hover:border-sage'}`}
            >
              {clock(k * 10)}
            </button>
          ))}
        </div>
      </div>
      {q.error ? (
        <ErrorState error={q.error} />
      ) : !info?.checkpoints.length ? (
        <Empty title="No results for this fire yet">
          Run <code>python start.py blazewatch</code>
        </Empty>
      ) : !d || !chosen ? (
        <Skeleton className="h-[640px]" />
      ) : (
        <>
          <div className="grid gap-6 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
            <Panel title="Fire map" aside={<Origin kind="predicted" />}>
              <div className="space-y-4">
                <Tabs label="Map layer" value={layer} onChange={setLayer} options={layers} />
                <div className="mx-auto max-w-[720px]">
                  <BlazeMap
                    d={d}
                    terrain={idx.data.terrain}
                    layer={layer}
                    dispatches={chosen.dispatches}
                    picked={pick}
                    onPick={setPick}
                  />
                </div>
                <BlazeLegend layer={layer} />
              </div>
            </Panel>
            <div className="space-y-6">
              <Panel title={`At ${clock(step * 10)}`}>
                <Figures className="grid-cols-2">
                  <Figure
                    label="Affected so far"
                    value={`${n0(d.area.affected[1])} ha`}
                    note={`90% range ${range(d.area.affected)}`}
                  />
                  <Figure label="Burning now" value={`${n0(d.area.burning_expected)} ha`} />
                  <Figure
                    label="New in 30 min"
                    value={`${n0(d.area.new_3[1])} ha`}
                    note={`90% range ${range(d.area.new_3)}`}
                  />
                  <Figure
                    label="New in 60 min"
                    value={`${n0(d.area.new_6[1])} ha`}
                    note={`90% range ${range(d.area.new_6)}`}
                  />
                </Figures>
                <div className="mt-5 flex items-center gap-3 border-t border-line pt-4">
                  <span className="grid size-11 place-items-center rounded-full bg-lavender-tint" aria-hidden>
                    <ArrowDown className="size-5 text-violet" style={{ transform: `rotate(${d.wind.from_deg}deg)` }} />
                  </span>
                  <p>
                    <b>
                      {d.wind.speed} m/s from the {compass(d.wind.from_deg)}
                    </b>
                    <span className="block text-moss">Wind</span>
                  </p>
                </div>
              </Panel>
              <Panel title="Sensor readings">
                <Figures className="grid-cols-2 sm:grid-cols-3">
                  <Figure label="Received" value={n0(d.packets.received)} />
                  <Figure label="Usable" value={n0(d.packets.used)} />
                  <Figure label="Still in transit" value={n0(d.packets.still_in_transit)} />
                  <Figure label="False hot spots" value={n0(d.doubt.false_hot)} />
                  <Figure label="False cold" value={n0(d.doubt.false_cold)} />
                  <Figure label="Contradictions" value={n0(d.doubt.conflicts)} />
                </Figures>
                <div className="mt-3 border-t border-line">
                  <Details summary={<b>Rejected readings</b>}>
                    <Bullets items={Object.entries(d.packets.rejected).map(([k, v]) => `${n0(v)}: ${k}`)} />
                  </Details>
                  <Details summary={<b>Doubtful readings</b>}>
                    {d.doubt.recent.length ? (
                      <table className="table">
                        <thead>
                          <tr>
                            <th>Cell</th>
                            <th>Source</th>
                            <th className="num">Reading</th>
                            <th className="num">Chance of fire</th>
                          </tr>
                        </thead>
                        <tbody>
                          {d.doubt.recent.slice(0, 10).map((r, i) => (
                            <tr key={i}>
                              <td>{r.cell}</td>
                              <td>
                                {r.source.replace('_', ' ')}, step {r.step}
                              </td>
                              <td className="num">{r.value.toFixed(2)}</td>
                              <td className="num">{r.p_burning < 0.01 ? 'Under 1%' : pct(r.p_burning)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    ) : (
                      <p className="text-moss">None in the last hour.</p>
                    )}
                  </Details>
                </div>
              </Panel>
            </div>
          </div>
          <Panel title="Sensor health">
            <Sensors d={d} />
          </Panel>
          <Panel
            title="Unit deployment"
            aside={
              <Tabs
                label="Plan"
                value={plan}
                onChange={setPlan}
                options={(Object.keys(PLANS) as Plan[]).map((k) => [k, PLANS[k]])}
              />
            }
          >
            <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
              <div>
                <h3>Hectares spared in two hours</h3>
                <ul className="mt-3 space-y-3">
                  {(Object.keys(PLANS) as Plan[]).map((k) => {
                    const v = s120(k),
                      max = Math.max(...(Object.keys(PLANS) as Plan[]).map((p) => s120(p).saved), 1)
                    return (
                      <li key={k}>
                        <div className="flex justify-between">
                          <span className={k === plan ? 'font-semibold' : ''}>{PLANS[k]}</span>
                          <span className="tabular-nums">
                            {n0(v.saved)} of {n0(v.without)}
                          </span>
                        </div>
                        <div className="mt-1 h-3 rounded bg-line/60">
                          <div
                            className="h-3 rounded"
                            style={{
                              width: `${(v.saved / max) * 100}%`,
                              background: { optimised: '#066c46', risk: '#7d5fb5', nearest: '#d9764f' }[k],
                            }}
                          />
                        </div>
                      </li>
                    )
                  })}
                </ul>
              </div>
              <div>
                {chosen.dispatches.map((m) => (
                  <Details
                    key={m.unit}
                    summary={
                      <span className="flex flex-wrap gap-x-4">
                        <b>
                          {m.unit} to {m.target}
                        </b>
                        <span className="text-moss">
                          {m.distance_km} km, arrives at {clock(m.arrives_minute)}, {m.cells.length} ha
                        </span>
                      </span>
                    }
                  >
                    <div className="space-y-3">
                      <dl className="grid grid-cols-3 gap-3">
                        {(
                          [
                            ['Spares', m.gain == null ? '–' : `${n0(m.gain)} ha`],
                            ['Unburned on arrival', pct(m.still_unaffected)],
                            ['Would burn otherwise', pct(m.burn_chance)],
                          ] as const
                        ).map(([k, v]) => (
                          <div key={k}>
                            <dt className="text-[0.9rem] text-moss">{k}</dt>
                            <dd className="text-lg font-semibold">{v}</dd>
                          </div>
                        ))}
                      </dl>
                      <Bullets
                        items={[
                          `${m.speed} m per minute from ${m.from_cell}, leaving at ${clock(Math.round(m.departs_minute))}`,
                          `Treats up to ${m.capacity} ha`,
                          `Free again at ${clock(Math.round(m.ready_again_minute))}, after a ${m.cooldown} min cooldown`,
                        ]}
                      />
                      {m.alternatives.length > 0 && (
                        <p className="text-moss">
                          Alternatives: {m.alternatives.map((a) => `${a.target} (${n0(a.gain)} ha)`).join(', ')}.
                        </p>
                      )}
                    </div>
                  </Details>
                ))}
                {chosen.waiting.length > 0 && <p className="pt-3 text-moss">Not sent: {chosen.waiting.join(', ')}.</p>}
              </div>
            </div>
          </Panel>
        </>
      )}
      {idx.data.evaluation.length > 0 && (
        <Panel title="Accuracy" aside={<span className="text-moss">Reference fire, average precision</span>}>
          <div className="overflow-x-auto">
            <table className="table min-w-[560px]">
              <thead>
                <tr>
                  <th>Target</th>
                  {METHODS.map((m) => (
                    <th key={m} className="num">
                      {m === METHODS[0] ? 'Blazewatch' : m}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {[...new Set(idx.data.evaluation.map((e) => e.target))].map((t) => (
                  <tr key={t}>
                    <td>{idx.data!.evaluation.find((e) => e.target === t)!.label}</td>
                    {METHODS.map((m, i) => {
                      const e = idx.data!.evaluation.find((x) => x.target === t && x.method === m)!
                      return (
                        <td key={m} className="num">
                          <span className={i ? '' : 'font-bold'}>{e.ap.toFixed(3)}</span>
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
      <Panel title="Source data">
        <div className="overflow-x-auto">
          <table className="table">
            <thead>
              <tr>
                <th>File</th>
                <th className="num">Rows</th>
              </tr>
            </thead>
            <tbody>
              {idx.data.inputs.map((f) => (
                <tr key={f.name}>
                  <td>
                    <a className="text-violet underline" href={downloadUrl(`/blazewatch/inputs/${f.name}`)}>
                      {f.name}
                    </a>
                  </td>
                  <td className="num">{f.rows == null ? '' : n0(f.rows)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </Page>
  )
}

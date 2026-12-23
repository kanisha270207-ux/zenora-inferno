import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { DEFAULT_WEATHER, WeatherFields, weatherText } from '../components/domain'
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
  Tabs,
  TextField,
  useToast,
} from '../components/ui'
import { useGet, useLandscape, useLandscapes } from '../hooks'
import GridMap, { GridLegend } from '../maps/GridMap'
import Terrain3D from '../maps/Terrain3D'
import { RISK, RISK_NAMES, SERIES } from '../maps/palette'
import { api, message } from '../services/api'
import { day, n0, pct, when } from '../services/format'
import type { Dataset, Model, Prediction, PredictionSummary } from '../types'

function RegionGrid({ p }: { p: Prediction }) {
  const { latitude: la, longitude: lo, category, score, low, high, recorded } = p.result
  const [at, setAt] = useState<number | null>(null)
  const b = useMemo(
    () => ({ s: Math.min(...la!), n: Math.max(...la!), w: Math.min(...lo!), e: Math.max(...lo!) }),
    [la, lo],
  )
  const q = 0.5,
    k = Math.cos(((b.n + b.s) / 2) * (Math.PI / 180))
  const W = (b.e - b.w + q) * k,
    H = b.n - b.s + q
  return (
    <div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="mx-auto max-h-[560px] w-full"
        role="img"
        aria-label="Map of predicted risk for each half-degree cell"
        onPointerLeave={() => setAt(null)}
      >
        {la!.map((y, i) => (
          <rect
            key={i}
            x={(lo![i] - b.w) * k}
            y={b.n - y}
            width={q * k * 0.96}
            height={q * 0.96}
            rx={0.04}
            fill={RISK[category[i]]}
            stroke={at === i ? '#20342c' : 'none'}
            strokeWidth={0.05}
            onPointerEnter={() => setAt(i)}
          />
        ))}
        {recorded?.map(
          (r, i) =>
            r === 1 && (
              <circle
                key={i}
                cx={(lo![i] - b.w + q / 2) * k}
                cy={b.n - la![i] + q / 2}
                r={0.1}
                fill="#20342c"
                stroke="#fffdf9"
                strokeWidth={0.03}
                pointerEvents="none"
              />
            ),
        )}
      </svg>
      <p className="mt-2 min-h-12 text-moss" aria-live="polite">
        {at == null ? (
          <>{recorded?.some((r) => r === 1) && 'Black dots: recorded fires'}</>
        ) : (
          <>
            <b className="text-ink">{RISK_NAMES[category[at]]}</b> near {la![at].toFixed(2)}, {lo![at].toFixed(2)}.
            Score {score[at].toFixed(3)}, trees range {low[at].toFixed(3)} to {high[at].toFixed(3)}
            {recorded && recorded[at] >= 0 && `. ${recorded[at] ? 'A fire was' : 'No fire was'} recorded that week`}.
          </>
        )}
      </p>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[0.9rem] text-moss">
        {RISK.map((c, i) => (
          <li key={c} className="flex items-center gap-1.5">
            <span className="size-3 rounded-[3px] border border-ink/20" style={{ background: c }} />
            {RISK_NAMES[i]}
          </li>
        ))}
      </ul>
    </div>
  )
}

export function Factors({ s }: { s: PredictionSummary['summary'] }) {
  const m = Math.max(...s.factors.map((f) => Math.abs(f.effect)), 1e-9)
  return (
    <ul className="space-y-3">
      {s.factors.map((f) => (
        <li key={f.feature}>
          <div className="flex justify-between gap-3">
            <span className="font-medium">{f.label}</span>
            <span className="tabular-nums">
              {f.effect >= 0 ? '+' : '−'}
              {Math.abs(f.effect).toFixed(3)}
            </span>
          </div>
          <div className="mt-1 grid grid-cols-2">
            <div className="flex justify-end border-r border-line-strong">
              {f.effect < 0 && (
                <div
                  className="h-2.5 rounded-l"
                  style={{ width: `${(-f.effect / m) * 100}%`, background: SERIES.constraint_aware }}
                />
              )}
            </div>
            <div>
              {f.effect > 0 && (
                <div
                  className="h-2.5 rounded-r"
                  style={{ width: `${(f.effect / m) * 100}%`, background: SERIES.baseline }}
                />
              )}
            </div>
          </div>
          <p className="text-[0.87rem] text-moss">
            {f.value != null &&
              f.typical != null &&
              `${f.value.toLocaleString('en-GB')} here, typically ${f.typical.toLocaleString('en-GB')}`}
          </p>
        </li>
      ))}
    </ul>
  )
}

export default function Predictions() {
  const [params, setParams] = useSearchParams(),
    qc = useQueryClient()
  const models = useGet<Model[]>('/models'),
    lands = useLandscapes(),
    data = useGet<Dataset[]>('/datasets'),
    history = useGet<PredictionSummary[]>('/predictions')
  const [modelId, setModel] = useState(''),
    [scope, setScope] = useState<'region' | 'landscape'>('region'),
    [target, setTarget] = useState(''),
    [date, setDate] = useState('2015-08-02'),
    [w, setW] = useState(DEFAULT_WEATHER),
    [view, setView] = useState<'map' | '3d'>('map'),
    toast = useToast()
  const openId = params.get('open') ?? history.data?.[0]?.id,
    pq = useGet<Prediction>(openId ? `/predictions/${openId}` : null),
    p = openId ? pq.data : undefined
  // shared weather models are made for landscapes; a region needs a record of past fires for every place
  const fit =
    models.data?.filter(
      (m) => m.scopes.includes(scope) && (scope === 'landscape' || m.scopes.length === 1 || !m.shared),
    ) ?? []
  const model =
    fit.find((m) => m.id === modelId) ??
    (scope === 'region' ? fit.find((m) => m.data_provenance !== 'synthetic') : undefined) ??
    fit[0]
  const targets =
    scope === 'landscape'
      ? lands.data?.map((l) => ({ id: l.id, name: l.name }))
      : data.data?.filter(
          (d) =>
            d.status === 'ready' &&
            d.kind !== 'raster' &&
            d.start_date &&
            (!model ||
              model.features
                .filter((f) => !f.startsWith('vegetation: '))
                .every((f) => d.variables.some((v) => v.name === f))),
        )
  const chosen =
    targets?.find((t) => t.id === target) ?? targets?.find((t) => t.id === model?.dataset.id) ?? targets?.[0]
  const ds = scope === 'region' ? data.data?.find((d) => d.id === chosen?.id) : undefined
  useEffect(() => {
    if (ds?.end_date && (date > ds.end_date || date < ds.start_date!)) setDate(ds.end_date)
  }, [ds?.id]) // eslint-disable-line
  /** Shows the newest stored result for a choice straight away, if there is one. */
  const show = (m?: string, place?: string, kind = scope) => {
    const hit = history.data?.find(
      (h) =>
        h.scope === kind &&
        (!m || h.model.id === m) &&
        (!place || (kind === 'region' ? h.dataset_id : h.landscape_id) === place),
    )
    if (hit) setParams({ open: hit.id }, { replace: true })
  }
  const run = useMutation({
    mutationFn: () =>
      api<Prediction>('/predictions', {
        json: {
          model_id: model!.id,
          scope,
          on_date: date || null,
          ...(scope === 'landscape' ? { landscape_id: chosen!.id, weather: w } : { dataset_id: chosen!.id }),
        },
      }),
    onSuccess: (r) => {
      qc.setQueryData([`/predictions/${r.id}`], r)
      setParams({ open: r.id })
      toast(`Risk predicted for ${n0(r.summary.places)} places`)
      if (window.innerWidth < 1280) window.scrollTo({ top: 0, behavior: 'smooth' })
      for (const k of ['/predictions', '/dashboard']) qc.invalidateQueries({ queryKey: [k] })
    },
  })
  const land = useLandscape(p?.landscape_id).data
  return (
    <Page title="AI Prediction Centre">
      <div className="grid gap-6 xl:grid-cols-[330px_minmax(0,1fr)]">
        <div className="order-2 space-y-6 xl:order-1">
          <form
            className="panel space-y-5 p-5"
            onSubmit={(e) => {
              e.preventDefault()
              run.mutate()
            }}
          >
            <Tabs
              label="Scope"
              value={scope}
              onChange={(s) => {
                setScope(s)
                setTarget('')
                setModel('')
                show(undefined, undefined, s)
                if (s === 'landscape') setDate(new Date().toISOString().slice(0, 10))
              }}
              options={[
                ['region', 'Region'],
                ['landscape', 'Landscape'],
              ]}
            />
            <SelectField
              label="Model"
              value={model?.id ?? ''}
              onChange={(e) => {
                setModel(e.target.value)
                setTarget('')
                show(e.target.value, scope === 'landscape' ? chosen?.id : undefined)
              }}
            >
              {fit.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} v{m.version}
                </option>
              ))}
            </SelectField>
            {model && (
              <p className="-mt-2">
                <Origin kind={model.data_provenance} />{' '}
                <Link to={`/models?open=${model.id}`} className="ml-1 text-violet underline">
                  View model
                </Link>
              </p>
            )}
            <SelectField
              label={scope === 'region' ? 'Dataset' : 'Landscape'}
              value={chosen?.id ?? ''}
              onChange={(e) => {
                setTarget(e.target.value)
                show(model?.id, e.target.value)
              }}
            >
              {targets?.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </SelectField>
            <TextField
              label="Date"
              type="date"
              value={date}
              min={ds?.start_date ?? undefined}
              max={ds?.end_date ?? undefined}
              onChange={(e) => setDate(e.target.value)}
            />
            {scope === 'landscape' && <WeatherFields value={w} onChange={setW} />}
            {run.error && <Note tone="error">{message(run.error)}</Note>}
            <Button type="submit" className="w-full" busy={run.isPending} disabled={!model || !chosen}>
              Predict risk
            </Button>
          </form>
          <Panel title="Earlier predictions">
            {history.data?.length ? (
              <ul className="-mx-2 max-h-80 overflow-y-auto">
                {history.data.map((h) => (
                  <li key={h.id}>
                    <button
                      onClick={() => setParams({ open: h.id })}
                      aria-current={h.id === openId || undefined}
                      className={`w-full rounded-lg px-2 py-2 text-left hover:bg-sage-tint ${h.id === openId ? 'bg-sage-tint' : ''}`}
                    >
                      <b>
                        {h.scope === 'region' ? 'Region' : 'Landscape'}, {day(h.inputs.date)}
                      </b>
                      <span className="block text-[0.87rem] text-moss">
                        {h.model.name} v{h.model.version}, made {when(h.created_at)}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-moss">None yet.</p>
            )}
          </Panel>
        </div>
        <div className="order-1 min-w-0 space-y-6 xl:order-2">
          {pq.error ? (
            <ErrorState error={pq.error} />
          ) : openId && !p ? (
            <Skeleton className="h-[560px]" />
          ) : !p ? (
            <Empty title="Choose a model and a place" />
          ) : (
            <>
              <div className="grid gap-6 2xl:grid-cols-[minmax(0,1.35fr)_minmax(300px,1fr)]">
                <Panel
                  title={`${p.scope === 'landscape' && land ? land.name.split(' (')[0] : p.model.name}, ${day(p.summary.date)}`}
                  aside={<Origin kind="predicted" />}
                >
                  {p.scope === 'region' ? (
                    <RegionGrid p={p} />
                  ) : land ? (
                    <div className="mx-auto max-w-[620px] space-y-4">
                      <Tabs
                        label="View"
                        value={view}
                        onChange={setView}
                        options={[
                          ['map', 'Map'],
                          ['3d', '3D'],
                        ]}
                      />
                      {view === '3d' ? (
                        <Terrain3D
                          land={land}
                          base="risk"
                          category={p.result.category}
                          label="Predicted ignition risk"
                        />
                      ) : (
                        <GridMap
                          land={land}
                          base="risk"
                          category={p.result.category}
                          label="Predicted ignition risk for each hectare"
                        />
                      )}
                      <GridLegend land={land} base="risk" />
                      <p className="text-moss">{weatherText(p.inputs.weather)}</p>
                    </div>
                  ) : (
                    <Skeleton className="aspect-square" />
                  )}
                </Panel>
                <Panel title="Key factors">
                  <Factors s={p.summary} />
                </Panel>
              </div>
              <div className="max-w-2xl">
                <Panel title="Risk bands">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Band</th>
                        <th className="num">Places</th>
                        <th className="num">Observed fire rate</th>
                      </tr>
                    </thead>
                    <tbody>
                      {p.summary.category_rates.map((c, i) => (
                        <tr key={c.name}>
                          <td>
                            <span
                              className="mr-2 inline-block size-3 rounded-[3px] border border-ink/20"
                              style={{ background: RISK[i] }}
                            />
                            {c.name}
                          </td>
                          <td className="num">{n0(p.summary.categories[c.name])}</td>
                          <td className="num">{pct(c.observed_rate, 1)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </Panel>
              </div>
            </>
          )}
        </div>
      </div>
    </Page>
  )
}

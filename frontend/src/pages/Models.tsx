import { useMutation, useQueryClient } from '@tanstack/react-query'
import { FileText } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import Plot from '../charts/Plot'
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
  Slider,
  TextField,
  useToast,
} from '../components/ui'
import { useCan, useGet } from '../hooks'
import { FOREST, RISK, SERIES } from '../maps/palette'
import { api, message } from '../services/api'
import { n0, pct, when } from '../services/format'
import type { Dataset, Model, Report } from '../types'

const signed = (v: number) => (v < 0 ? '−' : '+') + Math.abs(v).toFixed(3)

function View({ m }: { m: Model }) {
  const r = m.metrics,
    rf = r.models['Random Forest'],
    c = rf.confusion,
    toast = useToast(),
    qc = useQueryClient(),
    can = useCan('analytics')
  const roc = useMemo(
    () => [
      {
        type: 'scatter',
        mode: 'lines',
        x: [0, 1],
        y: [0, 1],
        line: { color: SERIES.none, dash: 'dot', width: 1.5 },
        hoverinfo: 'skip',
      },
      {
        type: 'scatter',
        mode: 'lines',
        x: r.roc_curve.fpr,
        y: r.roc_curve.tpr,
        line: { color: FOREST, width: 2.5 },
        hovertemplate: 'Catches %{y:.0%} of fires<br>with %{x:.0%} false alarms<extra></extra>',
      },
    ],
    [r],
  )
  const rocL = useMemo(
    () => ({
      showlegend: false,
      xaxis: { title: 'False alarms, share of non-fires', tickformat: '.0%', range: [0, 1] },
      yaxis: { title: 'Fires caught', tickformat: '.0%', range: [0, 1.02] },
      annotations: [{ x: 0.62, y: 0.55, text: 'Guessing', showarrow: false, font: { color: '#56695f' } }],
    }),
    [],
  )
  const top = r.importance.slice(0, 10)
  const imp = useMemo(
    () => [
      {
        type: 'bar',
        orientation: 'h',
        y: top.map((i) => i.label),
        x: top.map((i) => i.mean),
        error_x: { type: 'data', array: top.map((i) => i.sd), color: '#56695f', thickness: 1, width: 3 },
        marker: { color: SERIES.risk_priority, cornerradius: 4 },
        hovertemplate: '%{y}: %{x:.4f}<extra></extra>',
      },
    ],
    [m.id],
  ) // eslint-disable-line
  const impL = useMemo(
    () => ({ xaxis: { title: 'Drop in ROC-AUC when shuffled' }, yaxis: { autorange: 'reversed', showgrid: false } }),
    [],
  )
  const report = useMutation({
    mutationFn: () => api<Report>('/reports', { json: { subject: 'model', subject_id: m.id } }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['/reports'] })
      toast('Report saved in the Research Centre')
    },
    onError: (e) => toast(message(e), 'error'),
  })
  const cell = (n: number, total: number, label: string) => (
    <td
      className="text-center!"
      style={{ background: `color-mix(in srgb, var(--color-lavender) ${Math.round((n / total) * 70)}%, transparent)` }}
    >
      <b className="block text-lg">{n0(n)}</b>
      <span className="text-[0.87rem]">{label}</span>
    </td>
  )
  return (
    <div className="space-y-6">
      <Figures className="grid-cols-2 border-y border-line-strong py-5 md:grid-cols-3 xl:grid-cols-6">
        <Figure label="ROC-AUC" value={rf.roc_auc?.toFixed(3) ?? '–'} />
        <Figure label="PR-AUC" value={rf.pr_auc?.toFixed(3) ?? '–'} />
        <Figure label="Precision" value={pct(rf.precision)} />
        <Figure label="Recall" value={pct(rf.recall)} />
        <Figure label="F1" value={rf.f1.toFixed(3)} />
        <Figure label="Unseen places" value={r.geographic?.roc_auc.toFixed(3) ?? '–'} />
      </Figures>

      <Panel
        title="Comparison"
        aside={
          can && (
            <Button variant="secondary" size="sm" busy={report.isPending} onClick={() => report.mutate()}>
              <FileText className="size-4" />
              Save report
            </Button>
          )
        }
      >
        <div className="overflow-x-auto">
          <table className="table">
            <thead>
              <tr>
                <th>Method</th>
                <th className="num">ROC-AUC</th>
                <th className="num">PR-AUC</th>
                <th className="num">Precision</th>
                <th className="num">Recall</th>
                <th className="num">F1</th>
                <th className="num">Brier (lower is better)</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(r.models).map(([k, v]) => (
                <tr key={k} className={k === 'Random Forest' ? 'font-semibold' : ''}>
                  <td>{k}</td>
                  <td className="num">{v.roc_auc?.toFixed(3)}</td>
                  <td className="num">{v.pr_auc?.toFixed(3)}</td>
                  <td className="num">{v.precision.toFixed(3)}</td>
                  <td className="num">{v.recall.toFixed(3)}</td>
                  <td className="num">{v.f1.toFixed(3)}</td>
                  <td className="num">{v.brier.toFixed(4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {r.comparison && (
          <p className="mt-4">
            ROC-AUC gain over “{r.comparison.baseline}”:{' '}
            <b className="tabular-nums">{signed(r.comparison.roc_auc.gain)}</b>{' '}
            <span className="text-moss">
              (95% interval {signed(r.comparison.roc_auc.low)} to {signed(r.comparison.roc_auc.high)})
            </span>
          </p>
        )}
      </Panel>
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Observed fire rate by risk band">
          <ul className="space-y-3">
            {r.categories.map((b, i) => {
              const max = Math.max(...r.categories.map((x) => x.observed_rate ?? 0))
              return (
                <li key={b.name}>
                  <div className="flex justify-between">
                    <span>
                      {b.name} <span className="text-moss">({n0(b.rows)} rows)</span>
                    </span>
                    <b className="tabular-nums">{pct(b.observed_rate, 1)}</b>
                  </div>
                  <div className="mt-1 h-3 rounded bg-line/60">
                    <div
                      className="h-3 rounded border border-ink/15"
                      style={{
                        width: `${Math.max(((b.observed_rate ?? 0) / (max || 1)) * 100, 0.8)}%`,
                        background: RISK[i],
                      }}
                    />
                  </div>
                </li>
              )
            })}
          </ul>
        </Panel>
        <Panel title="Confusion matrix">
          <table className="table">
            <thead>
              <tr>
                <th />
                <th className="text-center!">Model said no fire</th>
                <th className="text-center!">Model said fire</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th>No fire recorded</th>
                {cell(c.tn, c.tn + c.fp, 'correct')}
                {cell(c.fp, c.tn + c.fp, 'false alarm')}
              </tr>
              <tr>
                <th>Fire recorded</th>
                {cell(c.fn, c.fn + c.tp, 'missed')}
                {cell(c.tp, c.fn + c.tp, 'caught')}
              </tr>
            </tbody>
          </table>
          <table className="table mt-4">
            <thead>
              <tr>
                <th>Class</th>
                <th className="num">Precision</th>
                <th className="num">Recall</th>
                <th className="num">F1</th>
              </tr>
            </thead>
            <tbody>
              {rf.classes.map((x) => (
                <tr key={x.name}>
                  <td>{x.name}</td>
                  <td className="num">{x.precision.toFixed(3)}</td>
                  <td className="num">{x.recall.toFixed(3)}</td>
                  <td className="num">{x.f1.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
        <Panel title="ROC curve">
          <Plot data={roc} layout={rocL} height={320} label="ROC curve for the Random Forest" />
        </Panel>
        <Panel title="Feature importance">
          <Plot
            data={imp}
            layout={impL}
            height={Math.max(220, 60 + top.length * 30)}
            label="Permutation importance of each input"
          />
        </Panel>
      </div>
      <Panel>
        <Details summary={<b>Limitations</b>}>
          <Bullets items={m.limitations} />
        </Details>
        <Details summary={<b>Training record</b>}>
          <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-[11rem_minmax(0,1fr)]">
            <dt className="text-moss">Trained</dt>
            <dd>{when(m.created_at)}</dd>
            <dt className="text-moss">Data</dt>
            <dd>{m.dataset.name}</dd>
            <dt className="text-moss">Settings</dt>
            <dd>
              {Object.entries(m.params)
                .map(([k, v]) => `${k} ${v}`)
                .join(', ')}
            </dd>
            <dt className="text-moss">SHA-256, data</dt>
            <dd className="break-all">{m.dataset_sha256}</dd>
            <dt className="text-moss">SHA-256, model</dt>
            <dd className="break-all">{m.artifact_sha256}</dd>
          </dl>
        </Details>
      </Panel>
    </div>
  )
}

/** The test period must be later than the training period, so every row needs a date. */
const dated = (d: Dataset) => d.variables.some((v) => v.name === 'date' && !v.missing_share)

export default function Models() {
  const q = useGet<Model[]>('/models'),
    data = useGet<Dataset[]>('/datasets'),
    [params, setParams] = useSearchParams(),
    can = useCan('model.train'),
    qc = useQueryClient(),
    toast = useToast()
  const [open, setOpen] = useState(!!params.get('train')),
    [f, setF] = useState({
      dataset_id: params.get('train') ?? '',
      name: 'Ignition risk',
      n_estimators: 200,
      max_depth: 12,
      min_samples_leaf: 20,
    })
  const m =
    q.data?.find((x) => x.id === params.get('open')) ??
    q.data?.find((x) => x.data_provenance !== 'synthetic') ??
    q.data?.[0]
  const usable = data.data?.filter((d) => d.kind === 'labelled' && d.status === 'ready' && dated(d)) ?? []
  const train = useMutation({
    mutationFn: () => api<Model>('/models', { json: { ...f, dataset_id: f.dataset_id || usable[0].id } }),
    onSuccess: (r) => {
      for (const k of ['/models', '/dashboard']) qc.invalidateQueries({ queryKey: [k] })
      setParams({ open: r.id })
      setOpen(false)
      toast(`Trained ${r.name} v${r.version}`)
    },
  })
  return (
    <Page
      title="Model Evaluation"
      actions={can ? <Button onClick={() => setOpen(true)}>Train a model</Button> : undefined}
    >
      {q.error ? (
        <ErrorState error={q.error} />
      ) : !q.data ? (
        <Skeleton className="h-96" />
      ) : !m ? (
        <Empty title="No models yet">Train one on a dataset with a fire / no-fire label.</Empty>
      ) : (
        <>
          <div className="flex flex-wrap items-end gap-4">
            <div className="w-full max-w-md">
              <SelectField label="Model" value={m.id} onChange={(e) => setParams({ open: e.target.value })}>
                {q.data.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.name} v{x.version}
                  </option>
                ))}
              </SelectField>
            </div>
            <div className="pb-2">
              <Origin kind={m.data_provenance} />
            </div>
          </div>
          <View key={m.id} m={m} />
        </>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="Train a model">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault()
            train.mutate()
          }}
        >
          {usable.length ? (
            <SelectField
              label="Dataset"
              value={f.dataset_id || usable[0].id}
              onChange={(e) => setF({ ...f, dataset_id: e.target.value })}
            >
              {usable.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </SelectField>
          ) : (
            <Note>No dataset has a fire / no-fire label yet.</Note>
          )}
          <TextField
            label="Name"
            value={f.name}
            maxLength={160}
            onChange={(e) => setF({ ...f, name: e.target.value })}
          />
          <Slider
            label="Trees"
            value={f.n_estimators}
            min={20}
            max={400}
            step={20}
            onChange={(v) => setF({ ...f, n_estimators: v })}
            format={String}
          />
          <Slider
            label="Deepest tree"
            value={f.max_depth}
            min={2}
            max={30}
            onChange={(v) => setF({ ...f, max_depth: v })}
            format={(v) => `${v} levels`}
          />
          <Slider
            label="Smallest leaf"
            value={f.min_samples_leaf}
            min={1}
            max={200}
            onChange={(v) => setF({ ...f, min_samples_leaf: v })}
            format={(v) => `${v} rows`}
          />
          {train.error && <Note tone="error">{message(train.error)}</Note>}
          <div className="flex justify-end">
            <Button type="submit" busy={train.isPending} disabled={!usable.length}>
              {train.isPending ? 'Training and testing' : 'Train model'}
            </Button>
          </div>
        </form>
      </Modal>
    </Page>
  )
}

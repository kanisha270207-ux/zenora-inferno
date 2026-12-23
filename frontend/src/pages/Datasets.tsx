import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Download, RefreshCw, Trash2, Upload } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Stages } from '../components/domain'
import {
  Button,
  Details,
  Empty,
  ErrorState,
  Field,
  Figure,
  Figures,
  Modal,
  Note,
  Origin,
  Page,
  Panel,
  SelectField,
  Skeleton,
  Status,
  Tabs,
  TextField,
  useConfirm,
  useToast,
} from '../components/ui'
import { useCan, useGet, useLandscapes } from '../hooks'
import { api, downloadUrl, message } from '../services/api'
import { DATA_KINDS, day, n0, pct, when } from '../services/format'
import type { Dataset, DatasetDetail, Source, Stage, Weather } from '../types'

function UploadForm({ done }: { done: (id: string) => void }) {
  const [file, setFile] = useState<File>(),
    [f, setF] = useState({ name: '', provider: '', source_url: '', licence: '', provenance: 'observed' })
  const up = useMutation({
    mutationFn: () => {
      const d = new FormData()
      d.append('file', file!)
      Object.entries(f).forEach(([k, v]) => v && d.append(k, v))
      return api<DatasetDetail>('/datasets', { form: d })
    },
    onSuccess: (d) => done(d.id),
  })
  const on = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault()
        up.mutate()
      }}
    >
      <Field label="File" hint="CSV, TSV, JSON, GeoJSON, Excel, GeoTIFF or a zipped shapefile, up to 50 MB">
        {(a) => (
          <input
            {...a}
            type="file"
            required
            accept=".csv,.gz,.tsv,.json,.geojson,.xlsx,.tif,.tiff,.zip"
            className="input py-1.5! file:mr-3 file:rounded-md file:border-0 file:bg-sage-tint file:px-3 file:py-1 file:font-semibold file:text-forest"
            onChange={(e) => {
              const x = e.target.files?.[0]
              setFile(x)
              if (x && !f.name) setF({ ...f, name: x.name.replace(/\.[^.]+$/, '') })
            }}
          />
        )}
      </Field>
      <TextField label="Name" value={f.name} onChange={on('name')} required maxLength={200} />
      <SelectField label="What the file holds" value={f.provenance} onChange={on('provenance')}>
        <option value="observed">Real observations</option>
        <option value="processed">Processed from real observations</option>
        <option value="synthetic">Synthetic or test data</option>
      </SelectField>
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="Provider" value={f.provider} onChange={on('provider')} placeholder="Forest Survey of India" />
        <TextField label="Licence" value={f.licence} onChange={on('licence')} placeholder="Not stated" />
      </div>
      <TextField
        label="Source link"
        type="url"
        value={f.source_url}
        onChange={on('source_url')}
        placeholder="https://"
      />
      {up.error && <Note tone="error">{message(up.error)}</Note>}
      <div className="flex justify-end">
        <Button type="submit" busy={up.isPending} disabled={!file}>
          {up.isPending ? 'Uploading and processing' : 'Upload dataset'}
        </Button>
      </div>
    </form>
  )
}

function Acquire({ kind, done }: { kind: 'firms' | 'era5'; done: (id: string) => void }) {
  const data =
    useGet<Dataset[]>('/datasets').data?.filter((d) => d.kind === 'fire_points' && d.status === 'ready') ?? []
  const [f, setF] = useState({
    south: '10',
    west: '76',
    north: '13',
    east: '79',
    start: new Date(Date.now() - 6 * 864e5).toISOString().slice(0, 10),
    days: '5',
    product: 'VIIRS_SNPP_NRT',
    dataset_id: '',
    fires: '150',
  })
  const go = useMutation({
    mutationFn: () =>
      api<DatasetDetail>(kind === 'firms' ? '/datasets/acquire/firms' : '/datasets/acquire/weather', {
        json:
          kind === 'firms'
            ? {
                south: +f.south,
                west: +f.west,
                north: +f.north,
                east: +f.east,
                start: f.start,
                days: +f.days,
                product: f.product,
              }
            : { dataset_id: f.dataset_id || data[0]?.id, fires: +f.fires },
      }),
    onSuccess: (d) => done(d.id),
  })
  const on = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault()
        go.mutate()
      }}
    >
      {kind === 'firms' ? (
        <>
          <div className="grid grid-cols-2 gap-3">
            {(['south', 'north', 'west', 'east'] as const).map((k) => (
              <TextField
                key={k}
                label={k[0].toUpperCase() + k.slice(1)}
                type="number"
                step="any"
                value={f[k]}
                onChange={on(k)}
                required
              />
            ))}
          </div>
          <SelectField label="Satellite product" value={f.product} onChange={on('product')}>
            <option value="VIIRS_SNPP_NRT">VIIRS S-NPP, recent</option>
            <option value="VIIRS_NOAA20_NRT">VIIRS NOAA-20, recent</option>
            <option value="MODIS_NRT">MODIS, recent</option>
            <option value="VIIRS_SNPP_SP">VIIRS S-NPP, archive</option>
            <option value="MODIS_SP">MODIS, archive</option>
          </SelectField>
          <div className="grid grid-cols-2 gap-3">
            <TextField label="First day" type="date" value={f.start} onChange={on('start')} required />
            <TextField label="Days" type="number" min={1} max={5} value={f.days} onChange={on('days')} required />
          </div>
        </>
      ) : (
        <>
          <SelectField label="Fire locations" value={f.dataset_id || data[0]?.id || ''} onChange={on('dataset_id')}>
            {data.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </SelectField>
          <TextField label="Fires to sample" type="number" min={30} max={1000} value={f.fires} onChange={on('fires')} />
        </>
      )}
      {go.error && <Note tone="error">{message(go.error)}</Note>}
      <div className="flex justify-end">
        <Button type="submit" busy={go.isPending}>
          {kind === 'firms' ? 'Download detections' : 'Build training table'}
        </Button>
      </div>
    </form>
  )
}

function Detail({ id }: { id: string }) {
  const q = useGet<DatasetDetail>(`/datasets/${id}`),
    d = q.data,
    qc = useQueryClient(),
    toast = useToast(),
    write = useCan('data.write'),
    exp = useCan('export'),
    [, setParams] = useSearchParams(),
    [confirmView, ask] = useConfirm(),
    canTrain = useCan('model.train'),
    nav = useNavigate()
  const start = useMutation({
    mutationFn: () => api<{ landscape_id: string; weather: Weather }>(`/datasets/${id}/scenario`, { method: 'POST' }),
    onSuccess: async (r) => {
      await qc.invalidateQueries({ queryKey: ['/landscapes'] })
      nav(`/engine?land=${r.landscape_id}&weather=${encodeURIComponent(JSON.stringify(r.weather))}`)
    },
    onError: (e) => toast(message(e), 'error'),
  })
  const refresh = () => {
    for (const k of ['/datasets', `/datasets/${id}`, '/dashboard', '/pipeline/runs'])
      qc.invalidateQueries({ queryKey: [k] })
  }
  const again = useMutation({
    mutationFn: () => api<DatasetDetail>(`/datasets/${id}/process`, { method: 'POST' }),
    onSuccess: (r) => {
      refresh()
      r.status === 'ready' ? toast('Processed again') : toast('Processing failed. See the history.', 'error')
    },
    onError: (e) => toast(message(e), 'error'),
  })
  const del = useMutation({
    mutationFn: () => api(`/datasets/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      setParams({})
      qc.removeQueries({ queryKey: [`/datasets/${id}`] })
      refresh()
      toast('Dataset deleted')
    },
    onError: (e) => toast(message(e), 'error'),
  })
  if (q.error) return <ErrorState error={q.error} />
  if (!d) return <Skeleton className="h-96" />
  const runs = Object.values(
    d.history.reduce<Record<string, Stage[]>>((m, s) => {
      ;(m[s.run_id] ??= []).push(s)
      return m
    }, {}),
  )
  return (
    <Panel>
      {confirmView}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2>{d.name}</h2>
          <p className="mt-2 flex flex-wrap items-center gap-3">
            <Origin kind={d.provenance} />
            <Status value={d.status} />
            {d.quality && <span className="text-moss">Quality: {d.quality.status}</span>}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {d.status === 'ready' && d.kind === 'fire_points' && (
            <Link className="btn btn-primary btn-sm" to={`/map?dataset=${d.id}`}>
              View on map
            </Link>
          )}
          {d.status === 'ready' && d.kind === 'labelled' && canTrain && (
            <Link className="btn btn-primary btn-sm" to={`/models?train=${d.id}`}>
              Train a model
            </Link>
          )}
          {d.status === 'ready' && d.kind !== 'raster' && (
            <Button size="sm" variant="secondary" busy={start.isPending} onClick={() => start.mutate()}>
              Simulate a fire here
            </Button>
          )}
          {exp && d.status === 'ready' && (
            <a className="btn btn-secondary btn-sm" href={downloadUrl(`/datasets/${id}/download`)}>
              <Download className="size-4" />
              Download
            </a>
          )}
          {write && !d.shared && (
            <>
              <Button size="sm" variant="secondary" busy={again.isPending} onClick={() => again.mutate()}>
                <RefreshCw className="size-4" />
                Process again
              </Button>
              <Button
                size="sm"
                variant="danger"
                onClick={() =>
                  ask({
                    title: 'Delete this dataset?',
                    body: `“${d.name}” and its records will be removed. This cannot be undone.`,
                    action: 'Delete dataset',
                    run: () => del.mutate(),
                  })
                }
              >
                <Trash2 className="size-4" />
                Delete
              </Button>
            </>
          )}
        </div>
      </div>
      <Figures className="mt-6 grid-cols-2 md:grid-cols-4">
        <Figure label={d.kind === 'raster' ? 'Pixels' : 'Rows'} value={n0(d.row_count)} />
        <Figure label="Kind" value={<span className="text-lg">{DATA_KINDS[d.kind]}</span>} />
        <Figure
          label="Period"
          value={
            <span className="text-lg">
              {d.start_date ? `${d.start_date.slice(0, 4)} to ${d.end_date!.slice(0, 4)}` : '–'}
            </span>
          }
          note={d.start_date && `${day(d.start_date)} to ${day(d.end_date)}`}
        />
        <Figure
          label="Area"
          value={
            <span className="text-lg">
              {d.bounds ? `${d.bounds[0].toFixed(1)}° to ${d.bounds[2].toFixed(1)}°` : '–'}
            </span>
          }
          note={d.bounds && `Longitude ${d.bounds[1].toFixed(1)}° to ${d.bounds[3].toFixed(1)}°`}
        />
      </Figures>
      <div className="mt-5 border-t border-line">
        <Details summary={<b>Quality report</b>}>
          {d.quality ? (
            <div className="space-y-3">
              <p>
                {n0(d.quality.rows_out)} of {n0(d.quality.rows_in)} rows kept.
              </p>
              {d.quality.issues.length ? (
                <table className="table">
                  <thead>
                    <tr>
                      <th>Check</th>
                      <th className="num">Rows</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.quality.issues.map((i) => (
                      <tr key={i.check}>
                        <td>{i.check}</td>
                        <td className="num">{n0(i.rows)}</td>
                        <td>{i.action}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p>No problems found.</p>
              )}
            </div>
          ) : (
            <p className="text-moss">Not available, because processing did not finish.</p>
          )}
        </Details>
        <Details summary={<b>Columns ({d.variables.length})</b>}>
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Column</th>
                  <th>Values</th>
                  <th className="num">Missing</th>
                </tr>
              </thead>
              <tbody>
                {d.variables.map((v) => (
                  <tr key={v.name}>
                    <td className="font-medium">{v.name}</td>
                    <td>
                      {v.type === 'number'
                        ? `${v.min?.toLocaleString('en-GB')} to ${v.max?.toLocaleString('en-GB')}, mean ${v.mean?.toLocaleString('en-GB')}`
                        : v.examples?.join(', ')}
                    </td>
                    <td className="num">{pct(v.missing_share, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Details>
        {d.sample.length > 0 && (
          <Details summary={<b>First rows</b>}>
            <div className="overflow-x-auto">
              <table className="table text-[0.9rem]">
                <thead>
                  <tr>
                    {Object.keys(d.sample[0]).map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {d.sample.map((r, i) => (
                    <tr key={i}>
                      {Object.values(r).map((v, j) => (
                        <td key={j} className="whitespace-nowrap">
                          {v == null ? '–' : String(v)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Details>
        )}
        <Details summary={<b>Processing history</b>}>
          <div className="space-y-5">
            {runs.map((r) => (
              <div key={r[0].run_id}>
                <p className="mb-1 text-moss">{when(r[0].started_at)}</p>
                <Stages stages={r} />
              </div>
            ))}
          </div>
        </Details>
        <Details summary={<b>Source and licence</b>}>
          <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-[9rem_minmax(0,1fr)]">
            <dt className="text-moss">Provider</dt>
            <dd>{d.provider || 'Not stated'}</dd>
            <dt className="text-moss">Licence</dt>
            <dd>{d.licence}</dd>
            {d.source_url && (
              <>
                <dt className="text-moss">Link</dt>
                <dd>
                  <a
                    href={d.source_url}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="break-all text-violet underline"
                  >
                    {d.source_url}
                  </a>
                </dd>
              </>
            )}
            <dt className="text-moss">Original file</dt>
            <dd>
              {d.raw_name}, {d.file_format}, added {day(d.created_at)}
            </dd>
            <dt className="text-moss">SHA-256, original</dt>
            <dd className="break-all">{d.raw_sha256}</dd>
            {d.processed_sha256 && (
              <>
                <dt className="text-moss">SHA-256, processed</dt>
                <dd className="break-all">{d.processed_sha256}</dd>
              </>
            )}
          </dl>
        </Details>
      </div>
    </Panel>
  )
}

function Pipeline() {
  const data = useGet<Dataset[]>('/datasets').data?.filter((d) => d.kind !== 'raster') ?? [],
    lands = useLandscapes().data ?? [],
    runs = useGet<{ run_id: string; stages: Stage[] }[]>('/pipeline/runs'),
    can = useCan('model.train'),
    qc = useQueryClient()
  const [ds, setDs] = useState(''),
    [land, setLand] = useState('')
  const labelled = data.filter((d) => d.kind === 'labelled' && d.variables.some((v) => v.name === 'temperature'))
  const go = useMutation({
    mutationFn: () =>
      api<{ succeeded: boolean; stages: Stage[] }>('/pipeline/run', {
        json: { dataset_id: ds || labelled[0]?.id || data[0].id, landscape_id: land || lands[0].id },
      }),
    onSettled: () => qc.invalidateQueries(),
  })
  return (
    <div className="space-y-6">
      <Panel title="Run the whole pipeline">
        {can ? (
          <div className="grid items-end gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]">
            <SelectField label="Dataset" value={ds || labelled[0]?.id || ''} onChange={(e) => setDs(e.target.value)}>
              {data.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </SelectField>
            <SelectField label="Landscape" value={land || lands[0]?.id || ''} onChange={(e) => setLand(e.target.value)}>
              {lands.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </SelectField>
            <Button busy={go.isPending} disabled={!data.length || !lands.length} onClick={() => go.mutate()}>
              Run pipeline
            </Button>
          </div>
        ) : (
          <Note>The pipeline is for researchers.</Note>
        )}
        {go.error && (
          <div className="mt-4">
            <Note tone="error">{message(go.error)}</Note>
          </div>
        )}
        {go.data && (
          <div className="mt-5">
            <Note tone={go.data.succeeded ? 'success' : 'error'}>
              {go.data.succeeded ? 'Every stage succeeded.' : 'The run stopped at a failed stage.'}
            </Note>
            <div className="mt-3">
              <Stages stages={go.data.stages} />
            </div>
          </div>
        )}
      </Panel>
      <Panel title="Recent runs">
        {runs.error ? (
          <ErrorState error={runs.error} />
        ) : (
          runs.data?.map((r) => {
            const bad = r.stages.find((s) => s.status === 'failed')
            const first = r.stages[0]
            return (
              <Details
                key={r.run_id}
                summary={
                  <span className="flex flex-wrap items-center gap-x-4">
                    <span className="text-moss">{when(first.started_at)}</span>
                    <b>{r.stages.length > 4 ? 'Full pipeline' : 'Dataset processing'}</b>
                    <Status value={bad ? 'failed' : r.stages.at(-1)!.status} />
                    {bad && <span className="text-ember">at {bad.stage}</span>}
                  </span>
                }
              >
                <Stages stages={r.stages} />
              </Details>
            )
          })
        )}
      </Panel>
    </div>
  )
}

export default function Datasets() {
  const [params, setParams] = useSearchParams(),
    qc = useQueryClient(),
    list = useGet<Dataset[]>('/datasets'),
    sources = useGet<Source[]>('/sources'),
    write = useCan('data.write')
  const [tab, setTab] = useState<'catalogue' | 'sources' | 'pipeline'>('catalogue'),
    [modal, setModal] = useState<'upload' | 'firms' | 'era5' | null>(null)
  const id = params.get('open') ?? list.data?.[0]?.id
  const done = (x: string) => {
    setModal(null)
    setTab('catalogue')
    for (const k of ['/datasets', '/dashboard', '/pipeline/runs']) qc.invalidateQueries({ queryKey: [k] })
    setParams({ open: x })
  }
  return (
    <Page
      title="Dataset Explorer"
      actions={
        write ? (
          <Button onClick={() => setModal('upload')}>
            <Upload className="size-4" />
            Upload dataset
          </Button>
        ) : undefined
      }
    >
      <Tabs
        label="Section"
        value={tab}
        onChange={setTab}
        options={[
          ['catalogue', 'Catalogue'],
          ['sources', 'Sources'],
          ['pipeline', 'Pipeline'],
        ]}
      />
      {tab === 'catalogue' &&
        (list.error ? (
          <ErrorState error={list.error} />
        ) : !list.data ? (
          <Skeleton className="h-96" />
        ) : !list.data.length ? (
          <Empty title="No datasets yet">Upload one, or run the setup command to load the bundled data.</Empty>
        ) : (
          <div className="grid items-start gap-6 xl:grid-cols-[360px_minmax(0,1fr)]">
            <ul className="space-y-1">
              {list.data.map((d) => (
                <li key={d.id}>
                  <button
                    onClick={() => setParams({ open: d.id })}
                    aria-current={d.id === id || undefined}
                    className={`w-full rounded-[10px] border p-3.5 text-left transition-colors ${d.id === id ? 'border-line-strong bg-surface' : 'border-transparent hover:bg-sage-tint'}`}
                  >
                    <b className="leading-snug">{d.name}</b>
                    <span className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[0.9rem] text-moss">
                      <Origin kind={d.provenance} />
                      {n0(d.row_count)} rows{d.status !== 'ready' && <Status value={d.status} />}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            {id && <Detail id={id} />}
          </div>
        ))}
      {tab === 'sources' &&
        (sources.data ? (
          <Panel>
            <ul className="divide-y divide-line">
              {sources.data.map((s) => (
                <li
                  key={s.key}
                  className="grid gap-x-8 gap-y-3 py-5 first:pt-0 last:pb-0 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]"
                >
                  <div>
                    <h3>{s.name}</h3>
                    <p className="text-moss">{s.provider}</p>
                    <p className="mt-2">{s.variables.join(', ')}</p>
                    {s.url && (
                      <a href={s.url} target="_blank" rel="noreferrer noopener" className="text-violet underline">
                        Visit the source
                      </a>
                    )}
                  </div>
                  <div className="space-y-2">
                    <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[7rem_minmax(0,1fr)]">
                      <dt className="text-moss">Access</dt>
                      <dd>{s.access}</dd>
                      <dt className="text-moss">Licence</dt>
                      <dd>{s.licence}</dd>
                      <dt className="text-moss">Coverage</dt>
                      <dd>{s.coverage}</dd>
                      <dt className="text-moss">Updated</dt>
                      <dd>{s.update_frequency}</dd>
                    </dl>
                    {write &&
                      (s.key === 'firms' ? (
                        <>
                          <Button size="sm" variant="secondary" disabled={!s.ready} onClick={() => setModal('firms')}>
                            Download detections
                          </Button>
                          {!s.ready && <p className="text-[0.9rem] text-moss">Needs a NASA key</p>}
                        </>
                      ) : s.key === 'era5' ? (
                        <Button size="sm" variant="secondary" onClick={() => setModal('era5')}>
                          Join weather to fires
                        </Button>
                      ) : s.acquisition === 'upload' ? (
                        <Button size="sm" variant="secondary" onClick={() => setModal('upload')}>
                          Upload a file
                        </Button>
                      ) : null)}
                    {['copernicus_dem', 'worldcover'].includes(s.key) && (
                      <Link to="/engine" className="text-violet underline">
                        Use it in a new landscape
                      </Link>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </Panel>
        ) : (
          <Skeleton className="h-96" />
        ))}
      {tab === 'pipeline' && <Pipeline />}
      <Modal
        open={!!modal}
        onClose={() => setModal(null)}
        title={
          { upload: 'Upload dataset', firms: 'Download FIRMS detections', era5: 'Join ERA5 weather to fires' }[
            modal ?? 'upload'
          ]
        }
      >
        {modal === 'upload' ? <UploadForm done={done} /> : modal && <Acquire kind={modal} done={done} />}
      </Modal>
    </Page>
  )
}

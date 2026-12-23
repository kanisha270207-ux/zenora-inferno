import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Button, ErrorState, Origin, Page, Skeleton, Slider } from '../components/ui'
import { useGet, useLandscape, useLandscapes } from '../hooks'
import { GridLegend, paint, type Base } from '../maps/GridMap'
import { FLAME, RISK, RISK_NAMES } from '../maps/palette'
import { KINDS, clock, day, n0 } from '../services/format'
import type { Dataset, Landscape, Prediction, PredictionSummary, Simulation, SimulationSummary } from '../types'

interface Fires {
  total: number
  returned: number
  fires: {
    latitude: number
    longitude: number
    date: string | null
    size_ha: number | null
    name: string | null
    cause: string | null
    provenance: string
  }[]
}
const cellPos = (land: Landscape, r: number, c: number): [number, number] => {
  const [s, w, n, e] = land.bounds
  return [n - ((r + 0.5) / 64) * (n - s), w + ((c + 0.5) / 64) * (e - w)]
}
/** Tooltips are built as DOM text, so names from uploaded files can never inject markup. */
const tip = (...lines: (string | null | false)[]) => {
  const d = document.createElement('div')
  lines.filter(Boolean).forEach((l, i) => {
    const p = document.createElement(i ? 'div' : 'b')
    p.textContent = l as string
    d.append(p)
  })
  return d
}

export default function FireMap() {
  const [params] = useSearchParams()
  const el = useRef<HTMLDivElement>(null),
    map = useRef<L.Map | null>(null),
    layers = useRef<Record<string, L.Layer>>({}),
    placed = useRef(false)
  const lands = useLandscapes(),
    sims = useGet<SimulationSummary[]>('/simulations'),
    preds = useGet<PredictionSummary[]>('/predictions'),
    data = useGet<Dataset[]>('/datasets')
  const [years, setYears] = useState([1992, 2015]),
    [landId, setLand] = useState<string>(),
    [simId, setSim] = useState(params.get('run') ?? ''),
    [predId, setPred] = useState('')
  const [on, setOn] = useState({ fires: true, base: true, sim: true, resources: true, region: true, tiles: true }),
    [base, setBase] = useState<Base>('vegetation'),
    [step, setStep] = useState(24),
    [tilesFailed, setTilesFailed] = useState(false),
    [minHa, setMinHa] = useState(params.get('dataset') ? 0 : 400)
  const [setId, setSet] = useState(params.get('dataset') ?? '')
  const fires = useGet<Fires>(
    `/fires?limit=10000&year_from=${years[0]}&year_to=${years[1]}${setId ? `&dataset_id=${setId}` : ''}`,
  )
  const sim = useGet<Simulation>(simId ? `/simulations/${simId}` : null),
    pred = useGet<Prediction>(predId ? `/predictions/${predId}` : null)
  useEffect(() => {
    if (sim.data) {
      setLand(sim.data.landscape_id)
      setStep(sim.data.series.burned.length - 1)
    } else if (!landId && lands.data) setLand(lands.data[0]?.id)
  }, [sim.data, lands.data]) // eslint-disable-line
  const land = useLandscape(landId).data
  const regional = pred.data?.scope === 'region' ? pred.data : null
  const onGrid = pred.data?.scope === 'landscape' && pred.data.landscape_id === landId ? pred.data : null
  const span = useMemo(() => {
    const d = data.data?.filter((x) => x.kind === 'fire_points' && x.start_date && (!setId || x.id === setId)) ?? []
    return d.length
      ? [Math.min(...d.map((x) => +x.start_date!.slice(0, 4))), Math.max(...d.map((x) => +x.end_date!.slice(0, 4)))]
      : [1992, 2015]
  }, [data.data, setId])
  useEffect(() => setYears(span), [span])
  const shownFires = useMemo(
    () => fires.data?.fires.filter((f) => f.size_ha == null || f.size_ha >= minHa) ?? [],
    [fires.data, minHa],
  )

  useEffect(() => {
    const m = L.map(el.current!, { preferCanvas: true, zoomControl: false, minZoom: 3 }).setView([37.5, -119.5], 6)
    L.control.zoom({ position: 'bottomright' }).addTo(m)
    L.control.scale({ imperial: false, position: 'bottomright' }).addTo(m)
    map.current = m
    // drawn under the online map, so places can be recognised without a connection
    m.createPane('outline').style.zIndex = '150'
    fetch('/world.json')
      .then((r) => r.json())
      .then((w: Record<'land' | 'borders' | 'states', GeoJSON.Geometry>) => {
        if (map.current !== m) return
        const draw = (g: GeoJSON.Geometry, style: L.PathOptions) =>
          L.geoJSON(g, { pane: 'outline', interactive: false, style }).addTo(m)
        draw(w.land, { stroke: true, color: '#829b83', weight: 1, fillColor: '#f4efe2', fillOpacity: 1 })
        draw(w.states, { color: '#c9bfae', weight: 0.8 })
        draw(w.borders, { color: '#829b83', weight: 1.1 })
      })
      .catch(() => undefined)
    const ro = new ResizeObserver(() => m.invalidateSize())
    ro.observe(el.current!)
    return () => {
      ro.disconnect()
      m.remove()
      map.current = null
      layers.current = {}
      placed.current = false
    }
  }, [])
  // after the map exists: the bounds may already be known on the first render
  const spread = data.data?.find((x) => x.id === setId)?.bounds
  useEffect(() => {
    if (spread)
      map.current?.fitBounds(
        [
          [spread[0], spread[1]],
          [spread[2], spread[3]],
        ],
        { padding: [30, 30] },
      )
  }, [spread?.join()]) // eslint-disable-line
  const put = (k: string, l: L.Layer | null) => {
    layers.current[k]?.remove()
    delete layers.current[k]
    if (l && map.current) layers.current[k] = l.addTo(map.current)
  }
  useEffect(() => {
    const t = on.tiles
      ? L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
          maxZoom: 18,
          attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        })
      : null
    t?.on('tileerror', () => setTilesFailed(true))
    t?.on('tileload', () => setTilesFailed(false))
    put('tiles', t)
  }, [on.tiles])
  useEffect(() => {
    const g =
      on.fires && fires.data
        ? L.layerGroup(
            shownFires.map((f) =>
              L.circleMarker([f.latitude, f.longitude], {
                radius: Math.max(2.5, Math.min(18, Math.sqrt((f.size_ha ?? 0) / 220))),
                color: '#7e2f1c',
                weight: 0.8,
                fillColor: f.provenance === 'synthetic' ? '#7d5fb5' : FLAME,
                fillOpacity: 0.5,
              }).bindTooltip(() =>
                tip(
                  f.name ?? 'Fire record',
                  f.date && day(f.date),
                  f.size_ha != null && `${n0(f.size_ha)} ha`,
                  f.cause && `Cause: ${f.cause}`,
                  f.provenance === 'synthetic' && 'Synthetic record',
                ),
              ),
            ),
          )
        : null
    put('fires', g)
  }, [on.fires, shownFires])
  useEffect(() => {
    const r = regional?.result
    put(
      'region',
      on.region && r?.latitude
        ? L.layerGroup(
            r.latitude.map((la, i) =>
              L.rectangle(
                [
                  [la - 0.25, r.longitude![i] - 0.25],
                  [la + 0.25, r.longitude![i] + 0.25],
                ],
                { stroke: true, color: '#fffdf9', weight: 0.5, fillColor: RISK[r.category[i]], fillOpacity: 0.62 },
              ).bindTooltip(() =>
                tip(
                  `${RISK_NAMES[r.category[i]]} predicted risk`,
                  `Score ${r.score[i].toFixed(3)}, trees range ${r.low[i].toFixed(3)} to ${r.high[i].toFixed(3)}`,
                  `For ${day(regional!.summary.date)}`,
                ),
              ),
            ),
          )
        : null,
    )
    layers.current.fires &&
      (layers.current.fires as L.LayerGroup).eachLayer((x) => (x as L.CircleMarker).bringToFront())
  }, [regional, on.region, fires.data])
  useEffect(() => {
    const r = regional?.result
    if (r?.latitude?.length)
      map.current?.fitBounds(
        r.latitude.map((la, i) => [la, r.longitude![i]] as [number, number]),
        { padding: [30, 30] },
      )
  }, [regional])
  useEffect(() => {
    if (!land || !map.current) return
    const cv = document.createElement('canvas')
    cv.width = cv.height = 64
    paint(cv.getContext('2d')!, {
      land,
      base: base === 'risk' && !onGrid ? 'vegetation' : base,
      arrays: on.sim && sim.data?.landscape_id === land.id ? sim.data.arrays : undefined,
      step,
      category: onGrid?.result.category,
    })
    const box = L.latLngBounds([land.bounds[0], land.bounds[1]], [land.bounds[2], land.bounds[3]])
    put(
      'base',
      on.base ? L.imageOverlay(cv.toDataURL(), box, { opacity: 0.9, alt: `${land.name} simulation grid` }) : null,
    )
    put(
      'edge',
      L.rectangle(box, { color: '#29483d', weight: 2, fill: false }).bindTooltip(() =>
        tip(land.name, '6.4 × 6.4 km simulation area'),
      ),
    )
  }, [land, base, on.base, on.sim, sim.data, step, onGrid])
  useEffect(() => {
    const s = sim.data
    const track = s?.agent_tracks[Math.min(step, (s?.agent_tracks.length ?? 1) - 1)]
    put(
      'resources',
      on.resources && land && s?.landscape_id === land.id && track
        ? L.layerGroup(
            track.map(([r, c, st], i) =>
              L.circleMarker(cellPos(land, r, c), {
                radius: 7,
                color: '#20342c',
                weight: 2,
                fillColor: st === 'working' ? '#b9a9d2' : '#fffdf9',
                fillOpacity: 1,
              }).bindTooltip(() => tip(s.resources[i].name, KINDS[s.resources[i].kind], `Simulated, ${st}`)),
            ),
          )
        : null,
    )
  }, [on.resources, sim.data, land, step])
  const zoomTo = (l?: Landscape) =>
    l &&
    map.current?.fitBounds(
      [
        [l.bounds[0], l.bounds[1]],
        [l.bounds[2], l.bounds[3]],
      ],
      { padding: [30, 30] },
    )
  useEffect(() => {
    if (land && simId && !placed.current) {
      zoomTo(land)
      placed.current = true
    }
  }, [land, simId])

  const [target, setZoomTo] = useState('')
  useEffect(() => {
    if (land && land.id === target) zoomTo(land)
  }, [land, target])

  const Check = ({ k, children }: { k: keyof typeof on; children: React.ReactNode }) => (
    <label className="flex cursor-pointer items-center gap-2.5 font-medium">
      <input
        type="checkbox"
        className="size-4 accent-forest"
        checked={on[k]}
        onChange={() => setOn({ ...on, [k]: !on[k] })}
      />
      {children}
    </label>
  )
  return (
    <Page title="Fire map">
      <div className="grid gap-5 xl:grid-cols-[320px_minmax(0,1fr)]">
        <aside className="panel order-2 space-y-5 p-5 xl:order-1">
          <section className="space-y-2.5">
            <div className="flex items-center justify-between">
              <Check k="fires">Recorded fires</Check>
              <Origin kind={data.data?.find((d) => d.id === setId)?.provenance ?? 'observed'} />
            </div>
            <select
              className="input"
              aria-label="Fire dataset"
              value={setId}
              onChange={(e) => {
                setSet(e.target.value)
                setMinHa(0)
                setOn((o) => ({ ...o, fires: true }))
                if (!e.target.value) map.current?.setView([37.5, -119.5], 6)
              }}
            >
              <option value="">All fire datasets</option>
              {data.data
                ?.filter((d) => d.kind === 'fire_points' && d.status === 'ready')
                .map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
            </select>
            {fires.error ? (
              <ErrorState error={fires.error} />
            ) : (
              <p className="text-[0.93rem] text-moss">
                {fires.data ? `Showing ${n0(shownFires.length)} of ${n0(fires.data.total)} fires` : 'Loading'}
              </p>
            )}
            <Slider
              label="From"
              value={years[0]}
              min={span[0]}
              max={span[1]}
              onChange={(v) => setYears([v, Math.max(v, years[1])])}
              format={String}
            />
            <Slider
              label="To"
              value={years[1]}
              min={span[0]}
              max={span[1]}
              onChange={(v) => setYears([Math.min(v, years[0]), v])}
              format={String}
            />
            <Slider
              label="Smallest fire"
              value={minHa}
              min={0}
              max={5000}
              step={100}
              onChange={setMinHa}
              format={(v) => `${n0(v)} ha`}
            />
          </section>
          <section className="space-y-2.5 border-t border-line pt-4">
            <div className="flex items-center justify-between">
              <Check k="region">Predicted risk</Check>
              <Origin kind="predicted" />
            </div>
            <select
              className="input"
              aria-label="Prediction"
              value={predId}
              onChange={(e) => {
                setPred(e.target.value)
                const p = preds.data?.find((x) => x.id === e.target.value)
                if (p?.scope === 'landscape') {
                  setLand(p.landscape_id!)
                  setBase('risk')
                  setSim('')
                } else if (p) {
                  setOn((o) => ({ ...o, fires: false }))
                }
              }}
            >
              <option value="">Choose a prediction</option>
              {preds.data?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.scope === 'region' ? 'Region' : 'Landscape'}, {day(p.inputs.date)}, {p.model.name} v
                  {p.model.version}
                </option>
              ))}
            </select>
            {pred.data && (
              <ul className="flex flex-wrap gap-x-3 gap-y-1 text-[0.87rem] text-moss">
                {RISK.map((c, i) => (
                  <li key={c} className="flex items-center gap-1.5">
                    <span className="size-3 rounded-[3px] border border-ink/20" style={{ background: c }} />
                    {RISK_NAMES[i]}
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="space-y-2.5 border-t border-line pt-4">
            <Check k="base">Simulation grid</Check>
            <select
              className="input"
              aria-label="Landscape"
              value={landId ?? ''}
              onChange={(e) => {
                setLand(e.target.value)
                setSim('')
                setZoomTo(e.target.value)
              }}
            >
              {lands.data?.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </select>
            <select
              className="input"
              aria-label="Grid colouring"
              value={base}
              onChange={(e) => setBase(e.target.value as Base)}
            >
              <option value="vegetation">Colour by vegetation</option>
              <option value="elevation">Colour by elevation</option>
              <option value="risk" disabled={!onGrid}>
                Colour by predicted risk
              </option>
            </select>
            {land && (
              <GridLegend
                land={land}
                base={base === 'risk' && !onGrid ? 'vegetation' : base}
                state={!!sim.data && on.sim}
                assets={false}
              />
            )}
            <Button variant="secondary" size="sm" disabled={!land} onClick={() => zoomTo(land)}>
              Zoom to this grid
            </Button>
          </section>
          <section className="space-y-2.5 border-t border-line pt-4">
            <div className="flex items-center justify-between">
              <Check k="sim">Simulated fire</Check>
              <Origin kind="simulated" />
            </div>
            <select
              className="input"
              aria-label="Simulation"
              value={simId}
              onChange={(e) => {
                placed.current = false
                setSim(e.target.value)
              }}
            >
              <option value="">No simulation</option>
              {sims.data?.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}, seed {s.seed}
                </option>
              ))}
            </select>
            {sim.data && (
              <>
                <Slider
                  label="Time"
                  value={step}
                  min={0}
                  max={sim.data.series.burned.length - 1}
                  onChange={setStep}
                  format={(v) => clock(v * 10)}
                />
                <Check k="resources">Resources</Check>
              </>
            )}
          </section>
          <section className="border-t border-line pt-4">
            <Check k="tiles">Background map</Check>
          </section>
        </aside>
        <div className="order-1 xl:order-2">
          <div className="relative isolate overflow-hidden rounded-panel border border-line-strong">
            {lands.isPending && <Skeleton className="absolute inset-0 z-[500]" />}
            <div
              ref={el}
              className="h-[62dvh] min-h-[420px] xl:h-[calc(100dvh-210px)]"
              role="region"
              aria-label="Interactive fire map"
            />
          </div>
          {tilesFailed && on.tiles && (
            <p className="mt-2 text-moss">Street map is offline. Showing the built-in map.</p>
          )}
        </div>
      </div>
    </Page>
  )
}

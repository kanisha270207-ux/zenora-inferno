import { Pause, Play, RotateCcw, SkipBack, SkipForward } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import ReactMarkdown from 'react-markdown'
import { Link } from 'react-router-dom'
import remarkGfm from 'remark-gfm'
import { clock, compass, n0, nf, pct, STRATEGIES } from '../services/format'
import type { SimMetrics, Stage, Weather } from '../types'
import { Slider, Status } from './ui'

export const Markdown = ({ text }: { text: string }) => (
  <div className="prose-z">
    <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
  </div>
)
export const DEFAULT_WEATHER: Weather = {
  temperature: 32,
  relative_humidity: 25,
  wind_speed: 18,
  wind_direction: 315,
  rainfall: 0,
}

export function WeatherFields({ value: w, onChange }: { value: Weather; onChange: (w: Weather) => void }) {
  const set = (k: keyof Weather) => (v: number) => onChange({ ...w, [k]: v })
  return (
    <div className="space-y-2.5">
      <Slider
        label="Temperature"
        value={w.temperature}
        onChange={set('temperature')}
        min={5}
        max={50}
        format={(v) => `${v} °C`}
      />
      <Slider
        label="Relative humidity"
        value={w.relative_humidity}
        onChange={set('relative_humidity')}
        min={5}
        max={95}
        format={(v) => `${v}%`}
      />
      <Slider
        label="Wind speed"
        value={w.wind_speed}
        onChange={set('wind_speed')}
        min={0}
        max={80}
        format={(v) => `${v} km/h`}
      />
      <Slider
        label="Wind from"
        value={w.wind_direction}
        onChange={set('wind_direction')}
        min={0}
        max={360}
        step={15}
        format={(v) => `${compass(v)}, ${v}°`}
      />
      <Slider
        label="Rain, last 24 h"
        value={w.rainfall}
        onChange={set('rainfall')}
        min={0}
        max={40}
        format={(v) => `${v} mm`}
      />
    </div>
  )
}
export const weatherText = (w: Weather) =>
  `${w.temperature} °C, ${w.relative_humidity}% humidity, ${w.wind_speed} km/h wind from the ${compass(w.wind_direction)}${w.rainfall ? `, ${w.rainfall} mm rain` : ''}`

/** Playback of a finished run: start, pause, resume, step and reset. */
export function usePlayback(steps: number, key: string | undefined) {
  const [t, setT] = useState(0),
    [on, setOn] = useState(false),
    [speed, setSpeed] = useState(8)
  useEffect(() => {
    setT(0)
    setOn(!!key)
  }, [key])
  useEffect(() => {
    if (!on) return
    const id = setInterval(() => setT((x) => (x >= steps ? x : x + 1)), 1000 / speed)
    return () => clearInterval(id)
  }, [on, speed, steps])
  useEffect(() => {
    if (on && t >= steps && steps) setOn(false)
  }, [t, steps, on])
  return { t: Math.min(t, steps), setT, on, setOn, speed, setSpeed, steps }
}
export function Playback({ p, stepMinutes = 10 }: { p: ReturnType<typeof usePlayback>; stepMinutes?: number }) {
  const b = 'grid size-10 place-items-center rounded-lg text-forest hover:bg-sage-tint disabled:opacity-40'
  const started = p.t > 0 && p.t < p.steps
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2" role="group" aria-label="Timeline">
      <button
        className="btn btn-primary min-w-28"
        onClick={() => {
          if (p.t >= p.steps) p.setT(0)
          p.setOn(!p.on)
        }}
      >
        {p.on ? (
          <>
            <Pause className="size-4" />
            Pause
          </>
        ) : (
          <>
            <Play className="size-4" />
            {started ? 'Resume' : p.t ? 'Replay' : 'Start'}
          </>
        )}
      </button>
      <div className="flex">
        <button
          className={b}
          aria-label="Back one step"
          disabled={!p.t}
          onClick={() => {
            p.setOn(false)
            p.setT(p.t - 1)
          }}
        >
          <SkipBack className="size-[18px]" />
        </button>
        <button
          className={b}
          aria-label="Forward one step"
          disabled={p.t >= p.steps}
          onClick={() => {
            p.setOn(false)
            p.setT(p.t + 1)
          }}
        >
          <SkipForward className="size-[18px]" />
        </button>
        <button
          className={b}
          aria-label="Reset to the start"
          onClick={() => {
            p.setOn(false)
            p.setT(0)
          }}
        >
          <RotateCcw className="size-[18px]" />
        </button>
      </div>
      <input
        type="range"
        className="range min-w-40 flex-1"
        aria-label="Time step"
        aria-valuetext={clock(p.t * stepMinutes)}
        min={0}
        max={p.steps}
        value={p.t}
        style={{ '--fill': `${(p.t / (p.steps || 1)) * 100}%` } as React.CSSProperties}
        onChange={(e) => {
          p.setOn(false)
          p.setT(+e.target.value)
        }}
      />
      <span className="w-24 text-right font-semibold tabular-nums">{clock(p.t * stepMinutes)}</span>
      <select
        className="input w-auto! min-h-9!"
        aria-label="Playback speed"
        value={p.speed}
        onChange={(e) => p.setSpeed(+e.target.value)}
      >
        <option value={3}>Slow</option>
        <option value={8}>Normal</option>
        <option value={20}>Fast</option>
      </select>
    </div>
  )
}

export const METRIC_ROWS: [string, (m: SimMetrics) => ReactNode][] = [
  ['Burned area', (m) => `${n0(m.burned_area_ha)} ha`],
  [
    'Nothing burning after',
    (m) => (m.contained ? clock(m.containment_minutes!) : `Still burning at ${clock(m.simulated_minutes)}`),
  ],
  ['Asset cells burned', (m) => `${m.asset_cells_burned} of ${m.asset_cells}`],
  ['Resources used', (m) => (m.resources_available ? `${m.resources_used} of ${m.resources_available}` : '–')],
  ['Resource utilisation', (m) => pct(m.resource_utilisation)],
  [
    'Priority-region coverage',
    (m) => (m.priority_coverage == null ? (m.resources_available ? 'None threatened' : '–') : pct(m.priority_coverage)),
  ],
  ['Distance travelled', (m) => (m.resources_available ? `${nf(m.travel_km)} km` : '–')],
  ['Travel cost', (m) => (m.resources_available ? `${nf(m.travel_cost)} units` : '–')],
  [
    'Area avoided per resource hour',
    (m) => (m.allocation_efficiency == null ? '–' : `${nf(m.allocation_efficiency)} ha`),
  ],
]
export const strategyName = (s: keyof typeof STRATEGIES) => STRATEGIES[s].name

export function Stages({ stages }: { stages: Stage[] }) {
  return (
    <ol>
      {stages.map((s) => (
        <li
          key={s.id}
          className="grid gap-x-4 border-b border-line py-2.5 last:border-0 sm:grid-cols-[11rem_7rem_minmax(0,1fr)]"
        >
          <span className="font-semibold">{s.stage}</span>
          <Status value={s.status} />
          <span className="min-w-0 break-words text-moss">
            {s.error ? <span className="text-ember">{s.error}</span> : s.output_ref}
            {s.warnings.map((w) => (
              <span key={w} className="block text-[0.9rem]">
                Warning: {w}
              </span>
            ))}
            {s.started_at && s.finished_at && (
              <span className="block text-[0.85rem]">
                Took {nf((+new Date(s.finished_at) - +new Date(s.started_at)) / 1000, 1)} s
              </span>
            )}
          </span>
        </li>
      ))}
    </ol>
  )
}
const EV: Record<string, (id: string) => string> = {
  simulation: (id) => `/engine?run=${id}`,
  experiment: (id) => `/lab?open=${id}`,
  prediction: (id) => `/predictions?open=${id}`,
  model: (id) => `/models?open=${id}`,
  dataset: (id) => `/datasets?open=${id}`,
  blazewatch: () => '/blazewatch',
}
export const Evidence = ({ items }: { items: { kind: string; id: string; label: string }[] }) =>
  items.length ? (
    <p className="flex flex-wrap gap-x-3 gap-y-1 text-[0.9rem] text-moss">
      <span>Based on:</span>
      {items.map((e) => (
        <Link key={e.kind + e.id} to={EV[e.kind]?.(e.id) ?? '/'} className="text-violet underline">
          {e.label}
        </Link>
      ))}
    </p>
  ) : null

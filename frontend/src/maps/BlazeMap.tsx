import { useEffect, useMemo, useRef, useState } from 'react'
import type { BlazeIndex, Checkpoint, Dispatch, Target } from '../types/blazewatch'
import { heat, hillshade, type RGB } from './palette'

export type Layer = Target | 'unsure' | 'unseen' | 'check'
const N = 64
const id = (i: number) => `C${String(i).padStart(4, '0')}`
/** Row 0 of the competition grid is the southern edge, so it is drawn at the bottom. */
const y = (i: number) => 63 - Math.floor(i / N),
  x = (i: number) => i % N
const mix = (a: RGB, b: RGB, t: number): RGB => a.map((v, k) => v + (b[k] - v) * t) as RGB
const ROCK: RGB = [178, 178, 172],
  CALM: RGB = [226, 233, 221],
  VIOLET: RGB = [84, 62, 135]
/** Share of cells coloured as if on fire in the comparison layer. */
const CUT = 0.5

export default function BlazeMap({
  d,
  terrain,
  layer,
  dispatches,
  picked,
  onPick,
  plain,
}: {
  d: Checkpoint
  terrain: BlazeIndex['terrain']
  layer: Layer
  dispatches: Dispatch[]
  picked: number | null
  onPick?: (i: number | null) => void
  plain?: boolean
}) {
  const ref = useRef<HTMLCanvasElement>(null),
    [hover, setHover] = useState<number | null>(null)
  const shade = useMemo(
    () => hillshade(Array.from({ length: N }, (_, r) => terrain.elevation.slice((63 - r) * N, (64 - r) * N))),
    [terrain],
  )
  const active = dispatches.find((m) => m.target_index === picked) ?? null
  useEffect(() => {
    const ctx = ref.current?.getContext('2d')
    if (!ctx) return
    const img = ctx.createImageData(N, N)
    for (let i = 0; i < N * N; i++) {
      let c: RGB = CALM
      if (layer === 'unseen')
        c = mix([255, 249, 240], VIOLET, Math.min(1, (d.last_seen[i] < 0 ? 18 : d.cutoff - d.last_seen[i]) / 18))
      else if (layer === 'unsure') {
        const p = d.prob.affected_now[i]
        c = mix(CALM, VIOLET, 4 * p * (1 - p))
      } else if (layer === 'check' && d.truth) {
        const t = d.truth.affected_now[i],
          p = d.prob.affected_now[i] >= CUT
        c = t && p ? [126, 47, 28] : t ? [185, 169, 210] : p ? [242, 182, 160] : CALM
      } else if (layer !== 'check') {
        const p = d.prob[layer][i]
        if (p > 0.02) c = heat(0.1 + 0.9 * p)
      }
      if (!terrain.burnable[i]) c = ROCK
      const k = (y(i) * N + x(i)) * 4,
        s = 0.35 * shade[y(i)][x(i)] + 0.65
      for (let j = 0; j < 3; j++) img.data[k + j] = Math.min(255, c[j] * s)
      img.data[k + 3] = 255
    }
    ctx.putImageData(img, 0, 0)
  }, [d, layer, terrain, shade])
  const at = (e: React.PointerEvent | React.MouseEvent) => {
    const b = e.currentTarget.getBoundingClientRect(),
      f = (v: number) => Math.min(63, Math.max(0, Math.floor(v * N)))
    return (63 - f((e.clientY - b.top) / b.height)) * N + f((e.clientX - b.left) / b.width)
  }
  const pc = (v: number) => (v < 0.01 ? 'under 1%' : v > 0.99 ? 'over 99%' : `${Math.round(v * 100)}%`)
  return (
    <div className="relative">
      <div
        className={`relative aspect-square w-full overflow-hidden ${plain ? '' : 'rounded-[10px]'}`}
        role="img"
        aria-label={`${d.scenario} at step ${d.cutoff}: about ${d.area.affected[1]} cells affected`}
        onPointerMove={(e) => setHover(at(e))}
        onPointerLeave={() => setHover(null)}
        onClick={(e) => {
          const i = at(e)
          onPick?.(dispatches.find((m) => m.cell_index.includes(i) || m.target_index === i)?.target_index ?? null)
        }}
      >
        <canvas ref={ref} width={N} height={N} className="absolute inset-0 size-full [image-rendering:pixelated]" />
        <svg viewBox="0 0 64 64" className="pointer-events-none absolute inset-0 size-full" aria-hidden>
          {dispatches.map((m) => {
            const on = !active || active === m,
              s = Number(m.from_cell.slice(1))
            return (
              <g key={m.unit} opacity={on ? 1 : 0.3}>
                <line
                  x1={x(s) + 0.5}
                  y1={y(s) + 0.5}
                  x2={x(m.target_index) + 0.5}
                  y2={y(m.target_index) + 0.5}
                  stroke="#fffdf9"
                  strokeWidth={0.9}
                  opacity={0.75}
                />
                <line
                  x1={x(s) + 0.5}
                  y1={y(s) + 0.5}
                  x2={x(m.target_index) + 0.5}
                  y2={y(m.target_index) + 0.5}
                  stroke="#1b332a"
                  strokeWidth={0.35}
                  strokeDasharray="1 0.7"
                />
                {m.cell_index.map((i) => (
                  <rect
                    key={i}
                    x={x(i) + 0.1}
                    y={y(i) + 0.1}
                    width={0.8}
                    height={0.8}
                    fill="#fffdf9"
                    stroke="#1b332a"
                    strokeWidth={0.22}
                  />
                ))}
                <circle cx={x(s) + 0.5} cy={y(s) + 0.5} r={0.7} fill="#1b332a" />
              </g>
            )
          })}
          {/* labels last, so no unit hides behind another unit's treated cells */}
          {dispatches.map((m) => (
            <g
              key={m.unit}
              opacity={!active || active === m ? 1 : 0.3}
              transform={`translate(${Math.min(61, Math.max(3, x(m.target_index) + 0.5))} ${Math.max(2.5, y(m.target_index) - 3.4)})`}
            >
              <rect x={-2.2} y={-1.5} width={4.4} height={3} rx={0.8} fill="#1b332a" />
              <text textAnchor="middle" y={0.8} fontSize={2.2} fontWeight={700} fill="#fff9f0">
                {m.unit}
              </text>
            </g>
          ))}
        </svg>
      </div>
      {hover != null && !plain && (
        <div
          className="pointer-events-none absolute z-10 w-52 rounded-lg bg-pine px-3 py-2 text-[0.84rem] leading-snug text-cream shadow-lift"
          style={{
            [x(hover) > 32 ? 'right' : 'left']: `${((x(hover) > 32 ? 64 - x(hover) : x(hover) + 1) / 64) * 100 + 1}%`,
            [y(hover) > 32 ? 'bottom' : 'top']: `${((y(hover) > 32 ? 64 - y(hover) : y(hover) + 1) / 64) * 100}%`,
          }}
        >
          <b>{id(hover)}</b>, {terrain.cover[hover]}
          {terrain.burnable[hover] ? (
            <dl className="mt-1 grid grid-cols-[1fr_auto] gap-x-3">
              {(
                [
                  ['burning_now', 'Burning'],
                  ['affected_now', 'Affected'],
                  ['new_affected_3', 'New in 30 min'],
                  ['new_affected_6', 'New in 60 min'],
                ] as const
              ).map(([k, l]) => (
                <div key={k} className="contents">
                  <dt>{l}</dt>
                  <dd className="text-right tabular-nums">{pc(d.prob[k][hover])}</dd>
                </div>
              ))}
            </dl>
          ) : (
            <p>Cannot burn</p>
          )}
          <p className="mt-1 text-cream/75">
            {d.last_seen[hover] < 0 ? 'Never observed' : `Last seen ${(d.cutoff - d.last_seen[hover]) * 10} min ago`}
            {d.truth &&
              `. Actual: ${d.truth.burning_now[hover] ? 'burning' : d.truth.affected_now[hover] ? 'burned out' : 'unaffected'}`}
          </p>
        </div>
      )}
    </div>
  )
}
export function BlazeLegend({ layer }: { layer: Layer }) {
  const bar = (a: string, b: string, g: string) => (
    <span className="flex items-center gap-2">
      {a}
      <span className="h-3 w-28 rounded-[3px] border border-ink/10" style={{ background: g }} />
      {b}
    </span>
  )
  const k = (c: string, t: string) => (
    <span key={t} className="flex items-center gap-1.5">
      <span className="size-3 rounded-[3px] border border-ink/20" style={{ background: c }} />
      {t}
    </span>
  )
  return (
    <div className="flex flex-wrap gap-x-5 gap-y-1.5 text-[0.9rem] text-moss">
      {layer === 'unsure' ? (
        bar('Certain', 'Uncertain', 'linear-gradient(to right,#e2e9dd,#543e87)')
      ) : layer === 'unseen' ? (
        bar('Just seen', '3 hours or more', 'linear-gradient(to right,#fff9f0,#543e87)')
      ) : layer === 'check' ? (
        <>
          {k('#7e2f1c', 'Correct')}
          {k('#b9a9d2', 'Missed')}
          {k('#f2b6a0', 'Over-called')}
        </>
      ) : (
        bar('Unlikely', 'Near certain', 'linear-gradient(to right,#fff3e6,#f9d3bd,#ef9f7f,#cc6540,#7e2f1c)')
      )}
      {k('#b2b2ac', 'Rock')}
      {k('#fffdf9', 'Treated')}
    </div>
  )
}

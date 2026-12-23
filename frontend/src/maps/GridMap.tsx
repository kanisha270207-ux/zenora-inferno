import { useEffect, useMemo, useRef, useState } from 'react'
import { KINDS } from '../services/format'
import type { Landscape, SimAgent, SimArrays, Zone } from '../types'
import { RISK, RISK_NAMES, STATE, STATE_NAMES, VEG, css, heat, hillshade, stateAt, terrain, type RGB } from './palette'

export type Base = 'vegetation' | 'elevation' | 'risk' | 'probability'
const N = 64
interface Props {
  land: Landscape
  base?: Base
  step?: number
  arrays?: SimArrays
  category?: number[]
  probability?: number[][]
  agents?: [number, number, string][]
  fleet?: SimAgent[]
  zones?: Zone[]
  highlight?: number | null
  ignitions?: [number, number][]
  onCell?: (r: number, c: number) => void
  label: string
  className?: string
}
export function paint(
  ctx: CanvasRenderingContext2D,
  p: Pick<Props, 'land' | 'base' | 'step' | 'arrays' | 'category' | 'probability'>,
  alpha = 255,
) {
  const { land, base = 'vegetation', step = 0, arrays, category, probability } = p
  const img = ctx.createImageData(N, N)
  const shade = hillshade(land.elevation)
  const flat = land.elevation.flat()
  const lo = Math.min(...flat),
    hi = Math.max(...flat)
  const risk = RISK.map((h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)) as RGB)
  for (let r = 0; r < N; r++)
    for (let c = 0; c < N; c++) {
      let rgb: RGB =
        base === 'elevation' ? terrain((land.elevation[r][c] - lo) / (hi - lo || 1)) : VEG[land.vegetation[r][c]]
      if (base === 'risk' && category && land.vegetation[r][c]) rgb = risk[category[r * N + c]]
      if (base === 'probability' && probability)
        rgb = probability[r][c] > 0 ? heat(0.12 + 0.88 * probability[r][c]) : [240, 238, 228]
      let k = base === 'probability' ? 1 : shade[r][c]
      if (arrays) {
        const s = stateAt(arrays, r, c, step)
        if (STATE[s]) {
          rgb = STATE[s]
          k = s === 2 ? 0.75 + 0.35 * shade[r][c] : 1
        }
      }
      const i = (r * N + c) * 4
      for (let j = 0; j < 3; j++) img.data[i + j] = Math.min(255, rgb[j] * k)
      img.data[i + 3] = alpha
    }
  ctx.putImageData(img, 0, 0)
}

const MARK: Record<string, string> = { crew: 'C', engine: 'E', dozer: 'D', aircraft: 'A' }

/** The 64 x 64 simulation grid: north at the top, one square per hectare. */
export default function GridMap({
  land,
  base = 'vegetation',
  step = 0,
  arrays,
  category,
  probability,
  agents,
  fleet,
  zones,
  highlight,
  ignitions,
  onCell,
  label,
  className = '',
}: Props) {
  const ref = useRef<HTMLCanvasElement>(null)
  const [hover, setHover] = useState<[number, number] | null>(null)
  const [cursor, setCursor] = useState<[number, number] | null>(null)
  useEffect(() => {
    const ctx = ref.current?.getContext('2d')
    if (ctx) paint(ctx, { land, base, step, arrays, category, probability })
  }, [land, base, step, arrays, category, probability])
  const assets = useMemo(
    () =>
      land.assets.flatMap((row, r) =>
        row.flatMap((v, c) => (v && !land.assets[r - 1]?.[c] && !row[c - 1] ? [[r, c]] : [])),
      ),
    [land],
  )
  const cell = (e: React.PointerEvent | React.MouseEvent): [number, number] => {
    const b = e.currentTarget.getBoundingClientRect()
    const f = (v: number) => Math.min(63, Math.max(0, Math.floor(v * N)))
    return [f((e.clientY - b.top) / b.height), f((e.clientX - b.left) / b.width)]
  }
  const at = hover ?? cursor
  const lines = at && describe(at)
  function describe([r, c]: [number, number]) {
    const out = [
      `${land.vegetation_names[land.vegetation[r][c]]}, ${Math.round(land.elevation[r][c])} m, slope ${Math.round(land.slope[r][c])}°`,
    ]
    if (land.assets[r][c]) out.push('Asset cell')
    if (base === 'risk' && category) out.push(`${RISK_NAMES[category[r * N + c]]} predicted risk`)
    if (base === 'probability' && probability) out.push(`Burned in ${Math.round(probability[r][c] * 100)}% of runs`)
    if (arrays) {
      const s = stateAt(arrays, r, c, step)
      out.push(s ? STATE_NAMES[s] : 'Not burned')
      if (arrays.ignited[r][c] >= 0 && arrays.ignited[r][c] <= step)
        out.push(`Caught fire at ${arrays.ignited[r][c] * 10} min`)
    }
    return out
  }
  return (
    <div className={`relative ${className}`}>
      <div
        className={`relative aspect-square w-full overflow-hidden rounded-[10px] ${onCell ? 'cursor-crosshair' : ''}`}
        role={onCell ? 'application' : 'img'}
        aria-label={label}
        tabIndex={onCell ? 0 : undefined}
        onPointerMove={(e) => setHover(cell(e))}
        onPointerLeave={() => setHover(null)}
        onClick={(e) => onCell?.(...cell(e))}
        onFocus={() => onCell && !cursor && setCursor(ignitions?.[0] ?? [32, 32])}
        onBlur={() => setCursor(null)}
        onKeyDown={(e) => {
          if (!onCell) return
          const d = (
            { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] } as Record<string, number[]>
          )[e.key]
          if (d) {
            e.preventDefault()
            const [r, c] = cursor ?? [32, 32]
            setCursor([Math.min(63, Math.max(0, r + d[0])), Math.min(63, Math.max(0, c + d[1]))])
          } else if ((e.key === 'Enter' || e.key === ' ') && cursor) {
            e.preventDefault()
            onCell(...cursor)
          }
        }}
      >
        <canvas ref={ref} width={N} height={N} className="absolute inset-0 size-full [image-rendering:pixelated]" />
        <svg viewBox="0 0 64 64" className="pointer-events-none absolute inset-0 size-full" aria-hidden>
          {zones
            ?.filter((z) => z.priority)
            .map((z) => (
              <rect
                key={z.zone}
                x={(z.zone % 8) * 8 + 0.2}
                y={Math.floor(z.zone / 8) * 8 + 0.2}
                width={7.6}
                height={7.6}
                fill="none"
                stroke="#6b529d"
                strokeWidth={0.28}
                strokeDasharray="0.9 0.6"
              />
            ))}
          {highlight != null && (
            <rect
              x={(highlight % 8) * 8}
              y={Math.floor(highlight / 8) * 8}
              width={8}
              height={8}
              fill="#b9a9d2"
              fillOpacity={0.35}
              stroke="#29483d"
              strokeWidth={0.5}
            />
          )}
          {assets.map(([r, c]) => (
            <rect key={`${r}-${c}`} x={c} y={r} width={3} height={3} fill="none" stroke="#20342c" strokeWidth={0.45} />
          ))}
          {ignitions?.map(([r, c]) => (
            <g key={`${r}-${c}`}>
              <circle cx={c + 0.5} cy={r + 0.5} r={1.7} fill="none" stroke="#fffdf9" strokeWidth={1.1} />
              <circle cx={c + 0.5} cy={r + 0.5} r={1.7} fill="none" stroke="#a8442a" strokeWidth={0.55} />
            </g>
          ))}
          {agents?.map(
            ([r, c, s], i) =>
              fleet?.[i] &&
              s !== 'unavailable' && (
                <g key={i} transform={`translate(${c + 0.5} ${r + 0.5})`}>
                  <circle r={1.75} fill={s === 'working' ? '#b9a9d2' : '#fffdf9'} stroke="#20342c" strokeWidth={0.4} />
                  <text textAnchor="middle" y={0.85} fontSize={2.4} fontWeight={700} fill="#20342c">
                    {MARK[fleet[i].kind]}
                  </text>
                </g>
              ),
          )}
          {cursor && !hover && (
            <rect x={cursor[1]} y={cursor[0]} width={1} height={1} fill="none" stroke="#20342c" strokeWidth={0.3} />
          )}
        </svg>
      </div>
      {lines && at && (
        <div
          className="pointer-events-none absolute z-10 w-max max-w-56 rounded-lg bg-pine px-2.5 py-1.5 text-[0.82rem] leading-snug text-cream shadow-lift"
          style={{
            [at[1] > 32 ? 'right' : 'left']: `${(at[1] > 32 ? 64 - at[1] : at[1] + 1) / 0.64 + 1}%`,
            [at[0] > 32 ? 'bottom' : 'top']: `${(at[0] > 32 ? 64 - at[0] : at[0] + 1) / 0.64}%`,
          }}
        >
          {lines.map((l) => (
            <div key={l}>{l}</div>
          ))}
        </div>
      )}
    </div>
  )
}

const Key = ({ color, children, outline }: { color?: string; children: React.ReactNode; outline?: string }) => (
  <li className="flex items-center gap-1.5">
    <span
      className="size-3 rounded-[3px]"
      style={{ background: color, border: outline ?? '1px solid rgb(32 52 44 / .18)' }}
    />
    {children}
  </li>
)
export function GridLegend({
  base = 'vegetation',
  land,
  state,
  assets = true,
  priority,
  fleet,
}: {
  base?: Base
  land: Landscape
  state?: boolean
  assets?: boolean
  priority?: boolean
  fleet?: SimAgent[]
}) {
  const present = new Set(land.vegetation.flat())
  const kinds = [...new Set(fleet?.map((a) => a.kind))]
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1.5 text-[0.87rem] text-moss">
      {base === 'vegetation' &&
        VEG.map(
          (c, i) =>
            present.has(i) && (
              <Key key={i} color={css(c)}>
                {land.vegetation_names[i]}
              </Key>
            ),
        )}
      {base === 'risk' &&
        RISK.map((c, i) => (
          <Key key={c} color={c}>
            {RISK_NAMES[i]}
          </Key>
        ))}
      {(base === 'elevation' || base === 'probability') && (
        <li className="flex items-center gap-2">
          {base === 'elevation' ? `${Math.round(Math.min(...land.elevation.flat()))} m` : 'Never burned'}
          <span
            className="h-3 w-24 rounded-[3px]"
            style={{
              background: `linear-gradient(to right, ${[0, 0.25, 0.5, 0.75, 1].map((t) => css((base === 'elevation' ? terrain : heat)(t))).join(',')})`,
            }}
          />
          {base === 'elevation' ? `${Math.round(Math.max(...land.elevation.flat()))} m` : 'Every run'}
        </li>
      )}
      {state &&
        [1, 2, 3, 4].map((s) => (
          <Key key={s} color={css(STATE[s])}>
            {STATE_NAMES[s]}
          </Key>
        ))}
      {assets && <Key outline="2px solid #20342c">Assets</Key>}
      {priority && <Key outline="1.5px dashed #6b529d">Priority zone</Key>}
      {kinds.map((k) => (
        <li key={k}>
          <b className="text-ink">{MARK[k]}</b> {KINDS[k]}
        </li>
      ))}
    </ul>
  )
}

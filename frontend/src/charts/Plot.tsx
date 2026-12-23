import { useEffect, useRef, useState } from 'react'
import { useReducedMotion } from '../hooks'
import { INK, LINE, MOSS } from '../maps/palette'

type Fig = Record<string, unknown>
const AXIS = {
  gridcolor: LINE,
  linecolor: '#cfc4b2',
  zeroline: false,
  tickfont: { color: MOSS, size: 12 },
  title: { font: { color: MOSS, size: 13 }, standoff: 10 },
  automargin: true,
  fixedrange: true,
}
const merge = (a: Fig, b: Fig = {}): Fig => ({
  ...a,
  ...b,
  title: { ...(a.title as Fig), ...(typeof b.title === 'string' ? { text: b.title } : (b.title as Fig)) },
})

/** Thin Plotly.js wrapper with the shared chart style. The library loads on first use. */
export default function Plot({
  data,
  layout = {},
  height = 280,
  label,
}: {
  data: Fig[]
  layout?: Fig
  height?: number
  label: string
}) {
  const ref = useRef<HTMLDivElement>(null)
  const [failed, setFailed] = useState(false)
  const still = useReducedMotion()
  useEffect(() => {
    let live = true
    const el = ref.current
    let P: { react: (...a: unknown[]) => Promise<unknown>; purge: (e: unknown) => void } | null = null
    import('plotly.js-basic-dist-min')
      .then((m) => {
        if (!live || !el) return
        P = (m.default ?? m) as typeof P
        const { xaxis, yaxis, ...rest } = layout as { xaxis?: Fig; yaxis?: Fig }
        return P!.react(
          el,
          data,
          {
            height,
            margin: { l: 8, r: 12, t: 10, b: 8 },
            paper_bgcolor: 'transparent',
            plot_bgcolor: 'transparent',
            font: { family: 'Figtree Variable, system-ui, sans-serif', color: INK, size: 13 },
            hoverlabel: {
              bgcolor: '#1b332a',
              bordercolor: '#1b332a',
              font: { color: '#fff9f0', family: 'Figtree Variable, sans-serif' },
            },
            legend: { orientation: 'h', y: 1.02, yanchor: 'bottom', x: 0, font: { color: INK } },
            bargap: 0.25,
            transition: still ? undefined : { duration: 250, easing: 'cubic-out' },
            ...rest,
            xaxis: merge(AXIS, xaxis),
            yaxis: merge(AXIS, yaxis),
          },
          { displayModeBar: false, responsive: true },
        )
      })
      .catch(() => live && setFailed(true))
    return () => {
      live = false
    }
  }, [data, layout, height, still])
  useEffect(() => {
    const el = ref.current
    return () => {
      import('plotly.js-basic-dist-min').then((m) => el && (m.default ?? m).purge(el)).catch(() => {})
    }
  }, [])
  return failed ? (
    <p className="text-moss">The chart could not load. The same figures are in the table.</p>
  ) : (
    <div ref={ref} role="img" aria-label={label} style={{ minHeight: height }} />
  )
}

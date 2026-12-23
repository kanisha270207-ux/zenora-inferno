import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, type ReactNode } from 'react'
import { useReducedMotion } from '../hooks'
import { api } from '../services/api'

interface Scene {
  ignited: number[][]
  elevation: number[][]
  steps: number
  seed: number
  burned_area_ha: number
}

/** Linear contour segments on the 64 x 64 grid (marching squares), in cell units. */
function contours(z: number[][], levels: number[]) {
  const out: number[][] = []
  for (const l of levels)
    for (let r = 0; r < 63; r++)
      for (let c = 0; c < 63; c++) {
        const a = z[r][c],
          b = z[r][c + 1],
          d = z[r + 1][c + 1],
          e = z[r + 1][c]
        const p: number[][] = []
        const cut = (u: number, v: number, x: number, y: number, dx: number, dy: number) => {
          if (u < l !== v < l) {
            const f = (l - u) / (v - u)
            p.push([x + dx * f, y + dy * f])
          }
        }
        cut(a, b, c, r, 1, 0)
        cut(b, d, c + 1, r, 0, 1)
        cut(e, d, c, r + 1, 1, 0)
        cut(a, e, c, r, 0, 1)
        for (let i = 0; i + 1 < p.length; i += 2) out.push([...p[i], ...p[i + 1]])
      }
  return out
}

/** A stored INFERNO ENGINE run, replayed on its own terrain contours. */
function FireScene() {
  const ref = useRef<HTMLCanvasElement>(null)
  const still = useReducedMotion()
  const { data } = useQuery({
    queryKey: ['scene'],
    queryFn: () => api<Scene | null>('/login-scene'),
    staleTime: Infinity,
    retry: false,
  })
  useEffect(() => {
    const cv = ref.current,
      ctx = cv?.getContext('2d')
    if (!cv || !ctx || !data) return
    const lo = Math.min(...data.elevation.flat()),
      hi = Math.max(...data.elevation.flat())
    const lines = contours(
      data.elevation,
      Array.from({ length: 15 }, (_, i) => lo + ((i + 0.5) / 15) * (hi - lo)),
    )
    const cells = data.ignited.flatMap((row, r) => row.flatMap((t, c) => (t >= 0 ? [[r, c, t]] : [])))
    let raf = 0,
      t0 = 0
    const draw = (t: number) => {
      const w = cv.clientWidth,
        h = cv.clientHeight,
        dpr = Math.min(window.devicePixelRatio, 2)
      if (cv.width !== Math.round(w * dpr)) {
        cv.width = w * dpr
        cv.height = h * dpr
      }
      const s = Math.max(w, h) / 63,
        ox = (w - 63 * s) / 2,
        oy = (h - 63 * s) / 2
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.fillStyle = '#1b332a'
      ctx.fillRect(0, 0, w, h)
      ctx.strokeStyle = 'rgb(130 155 131 / .42)'
      ctx.lineWidth = 1
      ctx.beginPath()
      for (const [a, b, c, d] of lines) {
        ctx.moveTo(ox + a * s, oy + b * s)
        ctx.lineTo(ox + c * s, oy + d * s)
      }
      ctx.stroke()
      for (const [r, c, at] of cells) {
        const age = t - at
        if (age < 0) continue
        ctx.fillStyle =
          age < 4
            ? `rgb(242 182 160 / ${1 - age * 0.12})`
            : age < 14
              ? `rgb(217 118 79 / ${0.55 - (age - 4) * 0.035})`
              : 'rgb(185 169 210 / .2)'
        const d = s * (age < 4 ? 0.62 : 0.34)
        ctx.beginPath()
        ctx.arc(ox + c * s, oy + r * s, d / 2, 0, 7)
        ctx.fill()
      }
    }
    if (still) {
      draw(data.steps * 0.6)
      const f = () => draw(data.steps * 0.6)
      window.addEventListener('resize', f)
      return () => window.removeEventListener('resize', f)
    }
    const loop = (now: number) => {
      t0 ||= now
      const span = data.steps + 10
      draw((((now - t0) / 1000) * 3.4) % span)
      raf = requestAnimationFrame(loop)
    }
    raf = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(raf)
  }, [data, still])
  return (
    <>
      <canvas ref={ref} className="absolute inset-0 size-full" aria-hidden />
      <div className="absolute inset-0 bg-linear-to-t from-pine via-pine/25 to-transparent" aria-hidden />
    </>
  )
}

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="grid min-h-dvh bg-pine lg:grid-cols-[minmax(0,1fr)_minmax(440px,540px)]">
      <aside className="relative hidden overflow-hidden lg:block">
        <FireScene />
        <div className="absolute inset-x-0 bottom-0 p-12 text-cream">
          <p className="max-w-[18ch] font-display text-[3rem] leading-[1.08]">
            Predict. Understand. Simulate. Optimise.
          </p>
        </div>
      </aside>
      <main className="flex items-center justify-center bg-cream px-6 py-6 lg:my-3 lg:mr-3 lg:rounded-[22px]">
        <div className="w-full max-w-[400px]">
          <img
            src="/logo-full.png"
            alt="Zenora Inferno: Wildfire Control and Forest Resilience"
            width={900}
            height={664}
            className="mx-auto mb-3 w-52"
          />
          {children}
        </div>
      </main>
    </div>
  )
}

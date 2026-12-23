import { useEffect, useMemo, useRef, useState } from 'react'
import { paint, type Base } from './GridMap'
import type { Landscape, SimArrays } from '../types'

const N = 64
interface Props {
  land: Landscape
  base?: Base
  step?: number
  arrays?: SimArrays
  category?: number[]
  ignitions?: [number, number][]
  label: string
}

/** The landscape as a raised block. Drag to turn it. Heights are stretched so that gentle hills can be seen. */
export default function Terrain3D({ land, base = 'vegetation', step = 0, arrays, category, ignitions, label }: Props) {
  const ref = useRef<HTMLCanvasElement>(null)
  const [turn, setTurn] = useState(-0.6),
    [size, setSize] = useState(600)
  const drag = useRef<{ x: number; turn: number } | null>(null)
  const height = useMemo(() => {
    const flat = land.elevation.flat(),
      lo = Math.min(...flat),
      hi = Math.max(...flat)
    return land.elevation.map((row) => row.map((v) => ((v - lo) / (hi - lo || 1)) * 15))
  }, [land])
  const colour = useMemo(() => {
    const cv = document.createElement('canvas')
    cv.width = cv.height = N
    const ctx = cv.getContext('2d')
    if (!ctx) return null
    paint(ctx, { land, base, step, arrays, category })
    return ctx.getImageData(0, 0, N, N).data
  }, [land, base, step, arrays, category])
  useEffect(() => {
    const el = ref.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(() => el.clientWidth && setSize(el.clientWidth))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  useEffect(() => {
    const cv = ref.current,
      ctx = cv?.getContext('2d')
    if (!cv || !ctx || !colour) return
    const dpr = Math.min(window.devicePixelRatio || 1, 2),
      W = size * dpr,
      H = W * 0.7
    if (cv.width !== Math.round(W)) {
      cv.width = Math.round(W)
      cv.height = Math.round(H)
    }
    ctx.clearRect(0, 0, cv.width, cv.height)
    const k = W / 94,
      cos = Math.cos(turn),
      sin = Math.sin(turn),
      mid = (N - 1) / 2
    const at = (r: number, c: number, h: number): [number, number] => {
      const x = c - mid,
        y = r - mid
      return [W / 2 + (x * cos - y * sin) * k, H * 0.53 + (x * sin + y * cos) * k * 0.52 - h * k]
    }
    const quad = (p: [number, number][], fill: string) => {
      ctx.beginPath()
      p.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)))
      ctx.closePath()
      ctx.fillStyle = ctx.strokeStyle = fill
      ctx.fill()
      ctx.stroke() // hides the hairlines between neighbours
    }
    ctx.lineWidth = 0.6 * dpr
    // the cut sides that face the viewer
    const edge = (cells: [number, number][]) => {
      const top = cells.map(([r, c]) => at(r, c, height[r][c])),
        bottom = cells.map(([r, c]) => at(r, c, -4)).reverse()
      quad([...top, ...bottom], '#6d5a4b')
    }
    const all = Array.from({ length: N }, (_, i) => i)
    const order = (up: boolean) => (up ? all.slice(0, -1) : all.slice(0, -1).reverse())
    // far to near: depth grows with x*sin + y*cos
    for (const r of order(cos >= 0))
      for (const c of order(sin >= 0)) {
        const i = (r * N + c) * 4
        quad(
          [
            at(r, c, height[r][c]),
            at(r, c + 1, height[r][c + 1]),
            at(r + 1, c + 1, height[r + 1][c + 1]),
            at(r + 1, c, height[r + 1][c]),
          ],
          `rgb(${colour[i]},${colour[i + 1]},${colour[i + 2]})`,
        )
      }
    edge(all.map((c) => [cos >= 0 ? N - 1 : 0, c]))
    edge(all.map((r) => [r, sin >= 0 ? N - 1 : 0]))
    const pin = (r: number, c: number, fill: string) => {
      const [x, y] = at(r, c, height[r][c])
      ctx.strokeStyle = '#20342c'
      ctx.lineWidth = 1.6 * dpr
      ctx.beginPath()
      ctx.moveTo(x, y)
      ctx.lineTo(x, y - 5 * k)
      ctx.stroke()
      ctx.beginPath()
      ctx.arc(x, y - 5 * k, 1.1 * k, 0, 7)
      ctx.fillStyle = fill
      ctx.fill()
      ctx.stroke()
    }
    land.assets.forEach((row, r) =>
      row.forEach((v, c) => v && !land.assets[r - 1]?.[c] && !row[c - 1] && pin(r + 1, c + 1, '#fffdf9')),
    )
    ignitions?.forEach(([r, c]) => pin(r, c, '#e4572e'))
    const [nx, ny] = at(-4, mid, 0)
    ctx.fillStyle = '#56695f'
    ctx.font = `600 ${2.6 * k}px Figtree Variable, sans-serif`
    ctx.textAlign = 'center'
    ctx.fillText('N', nx, ny)
  }, [colour, height, turn, size, land, ignitions])
  return (
    <canvas
      ref={ref}
      className="aspect-[10/7] w-full cursor-grab touch-pan-y rounded-[10px] bg-sage-tint active:cursor-grabbing"
      role="img"
      aria-label={`${label}, in three dimensions`}
      tabIndex={0}
      onPointerDown={(e) => {
        drag.current = { x: e.clientX, turn }
        e.currentTarget.setPointerCapture(e.pointerId)
      }}
      onPointerMove={(e) => drag.current && setTurn(drag.current.turn - (e.clientX - drag.current.x) / 160)}
      onPointerUp={() => (drag.current = null)}
      onPointerCancel={() => (drag.current = null)}
      onKeyDown={(e) => {
        if (e.key === 'ArrowLeft') setTurn((t) => t + 0.15)
        if (e.key === 'ArrowRight') setTurn((t) => t - 0.15)
      }}
    />
  )
}

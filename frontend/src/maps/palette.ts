/** Map and chart colours. Series colours were checked for colour-vision separation on the surface colour. */
export type RGB = [number, number, number]
const hex = (h: string): RGB => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)) as RGB
export const VEG = ['#a9bcc4', '#dfe0b4', '#bccb9d', '#8eaa86', '#5d8068', '#ead9ae'].map(hex)
export const RISK = ['#e3eadf', '#f7dfc0', '#ef9f7f', '#a8442a']
export const RISK_NAMES = ['Low', 'Moderate', 'High', 'Very high']
export const STATE: Record<number, RGB> = { 1: hex('#e4572e'), 2: hex('#4a3b3a'), 3: hex('#6b529d'), 4: hex('#fffdf9') }
export const STATE_NAMES = ['Not burned', 'Burning', 'Burned out', 'Put out by a resource', 'Fireline', 'Cannot burn']
export const SERIES = {
  none: '#7d6f66',
  baseline: '#d9764f',
  risk_priority: '#7d5fb5',
  constraint_aware: '#066c46',
} as const
export const FOREST = '#29483d',
  INK = '#20342c',
  MOSS = '#56695f',
  LINE = '#e8dfd1',
  FLAME = '#d9764f'

const ramp = (stops: string[]) => {
  const c = stops.map(hex)
  return (t: number): RGB => {
    const x = Math.min(Math.max(t, 0), 1) * (c.length - 1)
    const i = Math.min(Math.floor(x), c.length - 2)
    const f = x - i
    return c[i].map((v, k) => Math.round(v + (c[i + 1][k] - v) * f)) as RGB
  }
}
export const heat = ramp(['#fff3e6', '#f9d3bd', '#ef9f7f', '#cc6540', '#7e2f1c'])
export const terrain = ramp(['#dfe8da', '#b9c9b4', '#8fa58d', '#6d7f73', '#efe7da'])
export const css = (c: RGB) => `rgb(${c.join(',')})`

/** North-west hillshade, 0.75 to 1.15. */
export function hillshade(z: number[][]): number[][] {
  const at = (r: number, c: number) => z[Math.min(Math.max(r, 0), 63)][Math.min(Math.max(c, 0), 63)]
  return z.map((row, r) =>
    row.map((_, c) => {
      const gx = (at(r, c + 1) - at(r, c - 1)) / 200,
        gy = (at(r + 1, c) - at(r - 1, c)) / 200
      const s = (1 + (gx + gy) * 0.7) / Math.sqrt(1 + gx * gx + gy * gy)
      return Math.min(Math.max(0.15 + 0.85 * s, 0.72), 1.15)
    }),
  )
}

export function stateAt(
  a: { ignited: number[][]; ended: number[][]; extinguished: number[][]; fireline: number[][] },
  r: number,
  c: number,
  t: number,
): number {
  const ig = a.ignited[r][c]
  if (ig >= 0 && ig <= t) {
    const e = a.ended[r][c]
    return e >= 0 && e <= t ? (a.extinguished[r][c] ? 3 : 2) : 1
  }
  const f = a.fireline[r][c]
  return f >= 0 && f <= t ? 4 : 0
}

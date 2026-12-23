import type { Strategy } from '../types'
export const n0 = (v: number | null | undefined) => (v == null ? '–' : Math.round(v).toLocaleString('en-GB'))
export const nf = (v: number | null | undefined, d = 1) =>
  v == null ? '–' : v.toLocaleString('en-GB', { minimumFractionDigits: d, maximumFractionDigits: d })
export const pct = (v: number | null | undefined, d = 0) => (v == null ? '–' : `${(v * 100).toFixed(d)}%`)
export const when = (s: string | null | undefined) =>
  s
    ? new Date(s).toLocaleString('en-GB', {
        day: 'numeric',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
    : '–'
export const day = (s: string | null | undefined) =>
  s
    ? new Date(s).toLocaleDateString('en-GB', {
        day: 'numeric',
        month: 'short',
        year: 'numeric',
        timeZone: s.length === 10 ? 'UTC' : undefined,
      })
    : '–'
export const clock = (min: number) =>
  min < 60 ? `${min} min` : `${Math.floor(min / 60)} h${min % 60 ? ` ${min % 60} min` : ''}`
const POINTS = ['north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west']
export const compass = (deg: number) => POINTS[Math.round(deg / 45) % 8]
export const STRATEGIES: Record<Strategy, { name: string; how: string }> = {
  none: { name: 'No resources', how: 'The fire runs its course. A reference to measure against.' },
  baseline: { name: 'Baseline', how: 'Each resource goes to the nearest burning zone, without coordinating.' },
  risk_priority: {
    name: 'Risk priority',
    how: 'Zones are ranked by what stands to burn next. The closest free resource goes to each in turn.',
  },
  constraint_aware: {
    name: 'Constraint-aware',
    how: 'All free resources are assigned at once, weighing loss prevented against arrival time and travel.',
  },
}
export const KINDS: Record<string, string> = {
  crew: 'Ground crew',
  engine: 'Engine',
  dozer: 'Dozer',
  aircraft: 'Aircraft',
}
export const DATA_KINDS: Record<string, string> = {
  fire_points: 'Fire locations',
  labelled: 'Training table',
  environmental: 'Weather and environment',
  raster: 'Raster',
  unknown: 'Not recognised',
}
export const PROVENANCE: Record<string, string> = {
  observed: 'Observed',
  processed: 'Processed from observations',
  synthetic: 'Synthetic',
  simulated: 'Simulated',
  predicted: 'Model prediction',
  assumption: 'Assumption',
}

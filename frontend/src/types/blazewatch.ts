export type Target = 'burning_now' | 'affected_now' | 'new_affected_3' | 'new_affected_6'
export type Plan = 'nearest' | 'risk' | 'optimised'
export interface Dispatch {
  unit: string
  from_cell: string
  target: string
  target_index: number
  cells: string[]
  cell_index: number[]
  distance_km: number
  departs_minute: number
  arrives_minute: number
  ready_again_minute: number
  capacity: number
  speed: number
  cooldown: number
  still_unaffected: number
  burn_chance: number
  gain: number | null
  alternatives: { target: string; gain: number; arrives_minute: number }[]
}
export interface Score {
  without: number
  with_plan: number
  saved: number
  saved_low: number
  saved_high: number
  worse_in: number
}
export interface Checkpoint {
  scenario: string
  cutoff: number
  prob: Record<Target, number[]>
  last_seen: number[]
  area: { affected: number[]; new_3: number[]; new_6: number[]; burning_expected: number }
  packets: {
    received: number
    used: number
    rejected: Record<string, number>
    still_in_transit: number
    weather: Record<string, number>
  }
  doubt: {
    false_hot: number
    false_cold: number
    conflicts: number
    recent: { cell: string; index: number; step: number; source: string; value: number; p_burning: number }[]
  }
  sensors: { source: string; bias: number[]; spread: number[]; readings: number[] }[]
  wind: { speed: number; from_deg: number; history: [number, number][] }
  samples: number
  agreement: number
  plans: Record<
    Plan,
    {
      dispatches: Dispatch[]
      waiting: string[]
      ready: Record<string, number>
      score: Record<'30' | '60' | '120', Score>
      from_true_state?: Record<'30' | '60' | '120', Score>
    }
  >
  truth?: Record<Target, number[]>
  measures?: Record<Target, { ap: number; log_loss: number; actual: number; expected: number }>
}
export interface BlazeIndex {
  scenarios: { id: string; split: string; checkpoints: number[] }[]
  evaluation: { target: Target; label: string; method: string; ap: number; log_loss: number; brier: number }[]
  files: string[]
  inputs: { name: string; about: string; rows: number | null }[]
  terrain: { burnable: number[]; elevation: number[]; cover: string[]; issues: Record<string, number> }
}

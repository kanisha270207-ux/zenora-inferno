export type AccountType = 'individual' | 'student' | 'researcher' | 'organisation' | 'administrator'
export type Capability =
  'simulate' | 'experiment' | 'analytics' | 'export' | 'data.write' | 'model.train' | 'team' | 'admin'
export interface User {
  id: string
  full_name: string
  email: string
  photo_url: string | null
  job_title: string
  institution: string
  location: string
  bio: string
  auth_provider: string
  account_type: AccountType
  onboarded: boolean
  disabled: boolean
  created_at: string
  last_login_at: string
  organisation: { id: string; name: string; is_owner: boolean } | null
  capabilities: Capability[]
  invitations?: { id: string; organisation: string }[]
}
export type Strategy = 'none' | 'baseline' | 'risk_priority' | 'constraint_aware'
export interface Weather {
  temperature: number
  relative_humidity: number
  wind_speed: number
  wind_direction: number
  rainfall: number
}
export interface LandscapeSummary {
  id: string
  name: string
  latitude: number
  longitude: number
  bounds: [number, number, number, number]
  provenance: Record<string, { kind: string; source: string }>
  seed: number
  area_ha: number
  shared: boolean
}
export interface Landscape extends LandscapeSummary {
  elevation: number[][]
  slope: number[][]
  vegetation: number[][]
  vegetation_density: number[][]
  assets: number[][]
  vegetation_names: Record<string, string>
  suggested_ignition: [number, number]
}
export interface SimMetrics {
  burned_area_ha: number
  contained: boolean
  containment_minutes: number | null
  simulated_minutes: number
  asset_cells: number
  asset_cells_burned: number
  fireline_cells: number
  extinguished_cells: number
  resources_used: number
  resources_available: number
  resource_utilisation: number | null
  priority_coverage: number | null
  travel_km: number
  travel_cost: number
  resource_hours: number
  area_avoided_ha: number | null
  allocation_efficiency: number | null
  reference_burned_area_ha?: number
  peak_burning_cells: number
}
export interface SimParams {
  weather: Weather
  ignitions: [number, number][]
  max_steps: number
  base_probability: number
  response_delay: number
}
export interface SimAgent {
  name: string
  kind: string
  row: number
  col: number
  capacity: number
  speed: number
  available: boolean
}
export interface SimulationSummary {
  id: string
  name: string
  shared: boolean
  seed: number
  engine_version: string
  strategy: Strategy
  landscape_id: string
  parameters: SimParams
  resources: SimAgent[]
  prediction_id: string | null
  metrics: SimMetrics
  created_at: string
}
export interface AllocationInfo {
  step: number
  agent: string
  kind: string
  zone: number
  zone_label: string
  why: string
  expected_loss: number
  loss_rank: number
  burning_cells: number
  distance_km: number
  arrival_minutes: number
  constraints: string[]
  considered: string
  alternatives: { zone_label: string; expected_loss: number; score: number; arrival_minutes: number }[]
  score: number
  uncertainty: string
}
export interface SimArrays {
  ignited: number[][]
  ended: number[][]
  extinguished: number[][]
  fireline: number[][]
}
export interface Zone {
  zone: number
  label: string
  value: number
  priority: boolean
  assets: number
}
export interface Simulation extends SimulationSummary {
  step_minutes: number
  series: { burning: number[]; burned: number[]; working: number[]; reference_burned?: number[] }
  agent_tracks: [number, number, string][][]
  arrays: SimArrays
  allocations: AllocationInfo[]
  zones: Zone[]
}
export interface Resource extends SimAgent {
  id: string
  shared: boolean
}
export interface Stage {
  id: string
  run_id: string
  dataset_id: string | null
  position: number
  stage: string
  status: string
  started_at: string | null
  finished_at: string | null
  input_ref: string
  output_ref: string
  warnings: string[]
  error: string | null
  details: Record<string, unknown>
}
export interface Variable {
  name: string
  type: string
  missing_share: number
  min?: number
  max?: number
  mean?: number
  examples?: string[]
}
export interface Dataset {
  id: string
  source_key: string | null
  name: string
  provider: string
  source_url: string
  licence: string
  provenance: string
  kind: string
  file_format: string
  status: string
  row_count: number
  variables: Variable[]
  bounds: number[] | null
  start_date: string | null
  end_date: string | null
  created_at: string
  raw_sha256: string
  processed_sha256: string | null
  shared: boolean
  raw_name: string
  quality: {
    status: string
    rows_in: number
    rows_out: number
    issues: { check: string; rows: number; action: string }[]
    missing_share: Record<string, number>
    missing_policy?: string
  } | null
}
export interface DatasetDetail extends Dataset {
  history: Stage[]
  sample: Record<string, unknown>[]
}
export interface Source {
  key: string
  name: string
  provider: string
  url: string
  licence: string
  access: string
  coverage: string
  update_frequency: string
  variables: string[]
  acquisition: string
  ready: boolean
}
export interface Scores {
  threshold: number
  roc_auc: number | null
  pr_auc: number | null
  brier: number
  precision: number
  recall: number
  f1: number
  confusion: { tn: number; fp: number; fn: number; tp: number }
  classes: { name: string; precision: number; recall: number; f1: number; rows: number }[]
}
export interface Model {
  id: string
  name: string
  version: number
  algorithm: string
  features: string[]
  params: Record<string, number>
  data_provenance: string
  dataset: { id: string; name: string }
  dataset_sha256: string
  artifact_sha256: string
  created_at: string
  limitations: string[]
  scopes: string[]
  shared: boolean
  metrics: {
    comparison?: {
      baseline: string
      roc_auc: { gain: number; low: number; high: number }
      pr_auc: { gain: number; low: number; high: number }
    }
    models: Record<string, Scores>
    geographic: { roc_auc: number; pr_auc: number; blocks: number; method: string } | null
    split: {
      method: string
      train_rows: number
      test_rows: number
      test_from: string
      threshold_period_from: string
      train_fires: number
      test_fires: number
    }
    importance: { feature: string; label: string; mean: number; sd: number }[]
    categories: { name: string; rows: number; observed_rate: number | null }[]
    roc_curve: { fpr: number[]; tpr: number[] }
  }
}
export interface PredictionSummary {
  id: string
  scope: 'landscape' | 'region'
  landscape_id: string | null
  dataset_id: string | null
  inputs: { date: string; weather: Weather; [k: string]: unknown }
  created_at: string
  model: { id: string; name: string; version: number; data_provenance: string }
  summary: {
    date: string
    places: number
    categories: Record<string, number>
    mean_score: number
    max_score: number
    mean_spread: number
    outside_training_range: number
    factors: { feature: string; label: string; value: number | null; typical: number | null; effect: number }[]
    factors_scope: string
    category_rates: { name: string; rows: number; observed_rate: number | null }[]
  }
}
export interface Prediction extends PredictionSummary {
  limitations: string[]
  result: {
    score: number[]
    low: number[]
    high: number[]
    category: number[]
    latitude?: number[]
    longitude?: number[]
    recorded?: number[]
  }
}
export interface Stat {
  mean: number
  sd: number
  min: number
  max: number
  runs: number
}
export interface Diff {
  mean: number
  low: number
  high: number
  pairs: number
  clear: boolean
  lower_in: number
  higher_in: number
}
export interface ScenarioResult {
  name: string
  strategy: Strategy
  stats: Record<string, Stat | null>
  per_seed: Record<string, (number | null)[]>
  contained_runs: number
  burn_probability: number[][]
  changed: string[]
  difference: Record<string, Diff | null>
  explanation: string
}
export interface ExperimentSummary {
  id: string
  name: string
  notes: string
  landscape_id: string
  engine_version: string
  created_at: string
  user_id: string | null
  shared_with_team: boolean
  runs: number
  seeds: [number, number]
  scenarios: { name: string; strategy: Strategy; burned_area_ha: Stat; explanation: string }[]
}
export interface Experiment extends ExperimentSummary {
  configuration: {
    ignitions: [number, number][]
    first_seed: number
    runs: number
    max_steps: number
    base_probability: number
    scenarios: { name: string; strategy: Strategy; weather: Weather; response_delay: number; resources: SimAgent[] }[]
  }
  results: {
    seeds: number[]
    scenarios: ScenarioResult[]
    measures: Record<string, { label: string; unit: string; better: string }>
    method: string
  }
}
export interface Brief {
  regions: (Zone & { burned_cells: number; resources_sent: string[]; reasons: { source: string; text: string }[] })[]
  trade_offs: string[]
  missing: string[]
  uncertainty: string[]
  evidence: { kind: string; id: string; label: string }[]
}
export interface Report {
  id: string
  title: string
  subject: string
  subject_id: string
  created_at: string
  shared_with_team: boolean
  markdown?: string
}
export interface Dashboard {
  counts: {
    datasets: number
    datasets_ready: number
    datasets_failed: number
    models: number
    simulations: number
    experiments: number | null
    predictions: number
    landscapes: number
  }
  simulation_area_ha: number
  landscapes: LandscapeSummary[]
  recorded_fires: {
    count: number
    area_ha: number | null
    from: string | null
    to: string | null
    by_year: { year: number; count: number; area_ha: number }[]
  }
  latest_prediction: { id: string; scope: string; summary: PredictionSummary['summary']; created_at: string } | null
  simulations: SimulationSummary[]
  experiments: ExperimentSummary[]
  models: { id: string; name: string; version: number; data_provenance: string; roc_auc: number; created_at: string }[]
}
export interface ChatMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  evidence: { kind: string; id: string; label: string }[]
  engine: string
}

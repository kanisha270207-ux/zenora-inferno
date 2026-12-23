# Baseline against optimised allocation

ZENORA INFERNO, engine 1.0.0. Every figure below comes from `scripts/benchmark_strategies.py`.

## Method

- 40 synthetic landscapes (seeds 3000 to 3039) that were not used while building the optimiser or the simulator
- 3 weather settings and 6 random seeds on each, 2,880 runs in total
- The same six resources, ignition, 90-minute dispatch delay and random draws for every strategy
- Averages are taken within each landscape first; intervals are 95% bootstrap intervals over landscapes

## Results

| Measure | No resources | Baseline | Risk priority | Constraint-aware |
|---|---:|---:|---:|---:|
| Burned area (ha) | 1,347.5 | 77.9 | 69.1 | 67.4 |
| Time until out (min) | – | 170 | 160 | 164 |
| Asset cells burned | 14.68 | 0.42 | 0.33 | 0.24 |
| Priority-region coverage | – | 0.48 | 0.71 | 0.55 |
| Resource utilisation | – | 0.16 | 0.16 | 0.14 |
| Resource hours | – | 3.26 | 2.74 | 2.52 |
| Travel (km) | – | 18.0 | 19.2 | 12.4 |
| Fires that went out within 12 h | 9% | 100% | 100% | 100% |

## Paired differences

Negative means the second strategy is lower.

| Comparison | Measure | Mean difference | 95% interval | Landscapes where lower |
|---|---|---:|---:|---:|
| Baseline to Constraint-aware | Burned area (ha) | -10.46 | -14.29 to -6.94 | 35 of 40 |
| Baseline to Constraint-aware | Asset cells burned | -0.18 | -0.28 to -0.09 | 14 of 40 |
| Baseline to Constraint-aware | Travel (km) | -5.61 | -6.06 to -5.17 | 40 of 40 |
| Baseline to Risk priority | Burned area (ha) | -8.75 | -12.17 to -5.61 | 34 of 40 |
| Baseline to Risk priority | Asset cells burned | -0.08 | -0.15 to -0.02 | 12 of 40 |
| Baseline to Risk priority | Travel (km) | +1.21 | +0.88 to +1.51 | 2 of 40 |
| Risk priority to Constraint-aware | Burned area (ha) | -1.71 | -2.80 to -0.85 | 29 of 40 |
| Risk priority to Constraint-aware | Asset cells burned | -0.10 | -0.15 to -0.05 | 13 of 40 |
| Risk priority to Constraint-aware | Travel (km) | -6.82 | -7.21 to -6.43 | 40 of 40 |

## Burned area by weather (ha)

| Weather | No resources | Baseline | Risk priority | Constraint-aware |
|---|---:|---:|---:|---:|
| Warm, moderate wind | 1,116.3 | 56.5 | 55.8 | 54.8 |
| Hot, dry, strong wind | 2,596.9 | 148.9 | 122.7 | 119.2 |
| Mild, humid, light wind | 329.3 | 28.2 | 28.9 | 28.2 |

## Reading

- **Constraint-aware against Baseline, burned area:** 10.5 ha less (13%), interval -14.29 to -6.94.
- **Constraint-aware against Baseline, travel:** 5.6 km less (31%), interval -6.06 to -5.17.
- **Constraint-aware against Risk priority, burned area:** 1.7 ha less (2%), interval -2.80 to -0.85.
- **Constraint-aware against Risk priority, travel:** 6.8 km less (35%), interval -7.21 to -6.43.

## Limits

- Synthetic landscapes and an uncalibrated simulator. These differences describe the simulator, not real incidents.
- One fleet, one starting layout and one ignition per landscape. Other set-ups can rank the strategies differently.
- Constraint-aware is exactly optimal only for its one-step surrogate objective. It is not proven to give the smallest burned area.

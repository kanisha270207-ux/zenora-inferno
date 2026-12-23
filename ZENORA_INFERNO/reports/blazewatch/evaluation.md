# BLAZEWATCH: evaluation on CAL01

Written by `python -m app.cli blazewatch`. CAL01 is the only labelled scenario. It was also used to describe the sensors, so these scores are slightly optimistic. BLIND01 and BLIND02 have no labels and cannot be scored here.

Average precision (AP) rewards ranking the right cells first; 1 is perfect. Log loss punishes confident mistakes; lower is better. Rock cells are left out.

## Against simpler methods, mean over five checkpoints

| Target | Method | AP | Log loss | Brier |
|---|---|---:|---:|---:|
| Burning now | Zenora reconstruction | 0.620 | 0.125 | 0.0404 |
| Burning now | Latest reading | 0.095 | 0.597 | 0.0861 |
| Burning now | No sensors | 0.367 | 0.192 | 0.0589 |
| Affected so far | Zenora reconstruction | 0.968 | 0.104 | 0.0314 |
| Affected so far | Latest reading | 0.424 | 1.985 | 0.2867 |
| Affected so far | No sensors | 0.957 | 0.194 | 0.0593 |
| Newly affected in 30 min | Zenora reconstruction | 0.362 | 0.113 | 0.0348 |
| Newly affected in 30 min | Latest reading | 0.084 | 0.324 | 0.0787 |
| Newly affected in 30 min | No sensors | 0.208 | 0.154 | 0.0413 |
| Newly affected in 60 min | Zenora reconstruction | 0.550 | 0.163 | 0.0532 |
| Newly affected in 60 min | Latest reading | 0.148 | 0.614 | 0.1649 |
| Newly affected in 60 min | No sensors | 0.342 | 0.230 | 0.0709 |

- **Latest reading** believes the newest valid reading of each cell, then applies the same spread law.
- **No sensors** runs the spread law from the ignition point and ignores every reading.

## By checkpoint

| Step | Target | AP | Log loss | Actual cells | Expected cells |
|---:|---|---:|---:|---:|---:|
| 18 | Burning now | 0.600 | 0.044 | 94 | 121 |
| 18 | Affected so far | 0.917 | 0.038 | 170 | 205 |
| 18 | Newly affected in 30 min | 0.383 | 0.047 | 73 | 100 |
| 18 | Newly affected in 60 min | 0.596 | 0.077 | 172 | 215 |
| 30 | Burning now | 0.583 | 0.099 | 209 | 266 |
| 30 | Affected so far | 0.957 | 0.088 | 569 | 668 |
| 30 | Newly affected in 30 min | 0.283 | 0.100 | 127 | 167 |
| 30 | Newly affected in 60 min | 0.491 | 0.155 | 275 | 346 |
| 42 | Burning now | 0.668 | 0.139 | 338 | 347 |
| 42 | Affected so far | 0.980 | 0.115 | 1,211 | 1,260 |
| 42 | Newly affected in 30 min | 0.433 | 0.135 | 229 | 210 |
| 42 | Newly affected in 60 min | 0.497 | 0.213 | 415 | 449 |
| 54 | Burning now | 0.629 | 0.174 | 404 | 485 |
| 54 | Affected so far | 0.989 | 0.148 | 2,060 | 2,185 |
| 54 | Newly affected in 30 min | 0.290 | 0.153 | 226 | 254 |
| 54 | Newly affected in 60 min | 0.508 | 0.217 | 422 | 497 |
| 66 | Burning now | 0.618 | 0.169 | 398 | 395 |
| 66 | Affected so far | 0.995 | 0.133 | 2,920 | 2,976 |
| 66 | Newly affected in 30 min | 0.420 | 0.132 | 242 | 176 |
| 66 | Newly affected in 60 min | 0.655 | 0.155 | 409 | 307 |

## Containment, scored from the true fire

Plans were made from the reconstruction alone, then tested on 400 possible continuations of the real CAL01 state. Figures are cells spared within two hours of each checkpoint.

| Step | No response, new cells | Nearest fire | Highest risk | Uncertainty-aware |
|---:|---:|---:|---:|---:|
| 18 | 431 | 74 | 43 | 80 |
| 30 | 658 | 32 | 73 | 103 |
| 42 | 940 | 28 | 108 | 135 |
| 54 | 916 | 16 | 38 | 102 |
| 66 | 566 | 13 | 75 | 106 |
| Total | | **163** | **337** | **526** |

The supplied fire was never fought, so each checkpoint starts from the unfought fire. The totals add five separate tests; they do not describe one campaign.

## Synthetic twin fires

6 generated fires with known truth, observed through the real packet schedules. They follow this model's own assumptions, so they test the algorithm, not whether the assumptions are right.

| Target | AP | Expected cells / actual cells |
|---|---:|---:|
| Burning now | 0.697 | 1.03 |
| Affected so far | 0.979 | 1.02 |
| Newly affected in 30 min | 0.439 | 0.99 |
| Newly affected in 60 min | 0.664 | 0.99 |

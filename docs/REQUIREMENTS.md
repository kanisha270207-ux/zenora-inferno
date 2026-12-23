# Requirement traceability

The first table comes from the official one-page brief, *PS 01*. The second covers the two earlier written briefs. **The official brief contains no judging rubric, score weights or submission format.** Ask the organisers for those.

## Official brief

| Requirement | Module | How it was checked | Status |
|---|---|---|---|
| Reconstruct the hidden state from incomplete, conflicting observations | `blazewatch/inference.py` | CAL01 truth, synthetic twins | Tested |
| Detect and manage unreliable sources | `blazewatch/data.py`, `inference.py` | Rejected packets counted; drift estimated per source | Tested |
| Cell-level probability of burning now and affected so far | `blazewatch/run.py` | `evaluation.md` | Tested |
| New spread within 30 and 60 minutes | `blazewatch/inference.py` | `evaluation.md` | Tested |
| Containment under uncertainty and resource limits | `blazewatch/containment.py` | `test_plans_respect_every_unit`, scored from the true fire | Tested, on an assumed treatment rule |
| 64 × 64 grid, 100 m, 10 minutes | `blazewatch/data.py` | Terrain coordinates verified on load | Tested |
| CAL01 for development; both blind scenarios at every checkpoint | `reports/blazewatch` | `test_delivered_files_are_complete` | Tested |
| Only packets available by the checkpoint | `blazewatch/data.py` | `test_only_packets_that_had_arrived_are_used` | Tested |
| Units and constraints unchanged | `blazewatch/containment.py` | Compared with `resources.csv` | Tested |
| Core execution offline | `python -m app.cli blazewatch` | Run with networking disabled. Sign-in is local too | Tested |

## Earlier written briefs

Status: **Tested** means an automated test or a scripted browser run covers it. **Built** means it exists with a known gap.

| Requirement | Mandatory | Module | How it was checked | Status |
|---|---|---|---|---|
| 64 × 64 grid, 100 m cells, 10-minute steps | Yes, official | `simulation/` | `test_specification` | Tested |
| Reproducible seeds, burned area, cell states | Yes | `simulation/engine.py` | `test_simulation.py`, "Verify" in the app | Tested |
| Baseline, risk-priority and constraint-aware allocation | Yes | `optimisation/` | Constraint tests, brute-force check, benchmark | Tested |
| Identical initial conditions in comparisons | Yes | Shared random draws | `test_strategies`, `test_experiment` | Tested |
| Allocation explanations | Yes | `optimisation/`, `intelligence.py` | API and browser tests | Tested |
| Dataset upload, validation, cleaning, catalogue | Yes | `ingest.py`, `pipeline.py` | `test_data_ml.py`, `test_api.py` | Tested |
| Failed stages reported | Yes | `pipeline.py` | `test_failed_stage_is_reported…` | Tested |
| Random Forest, baselines, time-aware and geographic tests | Yes | `ml/training.py` | `test_data_ml.py`, model report | Tested |
| Real training data | Yes | FPA FOD, California | Row counts, leakage test | Tested |
| Live downloads: FIRMS, ERA5, DEM, WorldCover | Yes | `geospatial/` | Simulated replies only | Built |
| Counterfactual laboratory | Yes | `science.py`, Lab page | `test_experiment` | Tested |
| Copilot grounded in records, with fallback | Yes | `copilot.py` | Fallback fully; external model with simulated replies | Built |
| Interactive map | Yes | Fire map page | Browser run. Background tiles were blocked | Built |
| 13 navigation pages, responsive | Yes | `frontend/src/pages` | `scripts/browser_check.py`, and by eye at 390 px | Tested |
| Email registration, verification, reset | Yes | Auth pages | Browser run with the Firebase emulator | Tested |
| Built-in accounts, no keys needed | Added | `accounts.py`, Auth pages | `test_local_accounts.py`, browser run | Tested |
| Google sign-in | Optional | Auth pages, `security.py` | Token check, profile and linking tested. The pop-up itself was not | Built |
| Backend token verification | Yes | `security.py` | Signed, expired, forged and wrong-project tokens | Tested |
| Roles, no self-made administrators (not in open demo sign-in) | Yes | `security.py`, `team.py` | `test_auth.py` | Tested |
| PostgreSQL and SQLite | Yes | `database/` | Full suite on both | Tested |
| Docker deployment | Optional | `Dockerfile` | Not run | Built |
| Business model | Yes | `BUSINESS.md` | Assumptions labelled. No web research | Built |
| Existing ZENORA code preserved | Yes | | No existing code was supplied, so this is a new build | Not applicable |

The written brief asked for a dark theme with its own colours. The later message set a different palette, so that was used: a cream workspace, a deep-forest menu and a dark sign-in scene.

## Rubric mapping

The official brief has none. If the organisers share one, map it to: reconstruction accuracy, handling of bad data, forecast quality, containment, offline running, and presentation.

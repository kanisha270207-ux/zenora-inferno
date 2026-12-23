<img src="frontend/public/logo-full.png" alt="Zenora Inferno" width="300">

# ZENORA INFERNO

**Predict. Understand. Simulate. Optimise.**

**The problem.** When a wildfire spreads, sensors fail, drift and contradict each other just when crews need to know where the fire is and where to go next. Raw readings can be worse than no readings.

**What this does.** ZENORA INFERNO rebuilds the fire from unreliable sensors, forecasts the next 30 and 60 minutes, and plans where limited units should go. Around that core it learns ignition risk from real fire records, simulates spread, compares response strategies fairly, and explains every decision. It runs on one laptop, offline, with no API keys.

![Overview](docs/images/overview.png)

## Results

Every number here comes from a file in [reports](reports), and each can be recomputed with the command shown.

| Question | Result | Compared with | Data |
|---|---|---|---|
| Which cells will catch fire in the next hour? | Average precision **0.55** | 0.15 believing the latest reading, 0.34 with no sensors | Labelled benchmark fire |
| Which cells are burning now? | Average precision **0.62** | 0.09 latest reading, 0.37 no sensors | Labelled benchmark fire |
| Where should six units go? | **526 ha** spared over five checkpoints | 337 highest-risk rule, 163 nearest-fire rule | Simulated from the labelled fire |
| Does the optimiser help on new terrain? | **13% less** burned area, 31% less travel | Nearest-fire rule, 2,880 matched runs on 40 landscapes | Simulated |
| Can past records rank ignition risk? | ROC-AUC **0.855** on later years | 0.845 usual rate for place and season (gain +0.010, 95% interval +0.004 to +0.018) | Real: 122,500 California cell-weeks |

Average precision is 1 when every burning cell is ranked first. The labelled fire was also used to learn how the sensors behave, so its scores are slightly optimistic.

```bash
python start.py blazewatch --twins           # rows 1 to 3, about 25 minutes
python scripts/benchmark_strategies.py       # row 4, run it with the .venv Python
python start.py seed                         # row 5, on a copy without the starter folder and data/zenora_inferno.db
```

| BLAZEWATCH | INFERNO LAB |
|---|---|
| ![Blazewatch](docs/images/blazewatch.png) | ![Lab](docs/images/lab.png) |

**Limits.** The simulator is not calibrated against real fires, the benchmark is synthetic, and no fire agency has tested this. It is for research and learning and must not guide decisions in a real emergency. More in [docs/SCIENCE.md](docs/SCIENCE.md) and [docs/BLAZEWATCH.md](docs/BLAZEWATCH.md).

## Run it

No API keys and no settings.

1. Install Python 3.12, 3.13 or 3.14 from [python.org](https://www.python.org/downloads/).
2. Double-click `START_WINDOWS.bat`. On a Mac, right-click `START_MAC.command` and choose **Open**. On Linux, run `./start_linux.sh`.
3. Your browser opens. Type any email and password, pick a role, then choose **Sign in**.

The first start installs components for a few minutes and needs the internet. After that it works offline. The street map needs a connection; without one, the built-in outline map is shown.

This is an open demo sign-in: the password is neither checked nor stored, and people choose their own role. The same email brings back the same work. The app only listens on your own computer. Set `SIGN_IN=accounts` in `.env` for real passwords.

**Ready to use on the first start:** 9 datasets (5 from real US records, 4 simulated), 5 trained models, 6 landscapes, and example predictions, simulations and experiments. They come from [starter](starter). On every start the app checks them and rebuilds anything missing, which takes about two minutes.

### Try your own data

1. Sign in as Researcher or Administrator and open **Dataset Explorer**, then **Upload dataset**. Six example files are in [sample_datasets](sample_datasets).
2. Choose **View on map**, **Train a model** or **Simulate a fire here** on the dataset's page.
3. **Simulate a fire here** opens INFERNO ENGINE at the place of the fires, with their recorded weather. The terrain is generated and labelled synthetic.

### Optional extras

None of these is needed.

| Extra | How |
|---|---|
| Real passwords | Create `.env` with the line `SIGN_IN=accounts` |
| Google sign-in, for a public website | [docs/AUTHENTICATION.md](docs/AUTHENTICATION.md) |
| PostgreSQL and HTTPS hosting | [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) |
| Free-form copilot answers, live NASA downloads | Copy `.env.example` to `.env` and add a key |

## Work on the web app

```bash
cd frontend
npm ci
npm run dev        # http://localhost:5173, passes /api to port 8000
npm run build      # updates what port 8000 serves
```

## Tests

```bash
# first activate the .venv that the first start created:
#   Windows: .venv\Scripts\activate     Mac and Linux: source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend && python -m pytest            # set TEST_DATABASE_URL to run on PostgreSQL
cd ../frontend && npm ci && npm test

# with the app running: clicks every control on every page as all three roles
pip install playwright && playwright install chromium
python scripts/browser_check.py http://localhost:8000
```

141 backend tests (also run on PostgreSQL) and 14 interface tests.

## What is inside

| Module | What it does | Code |
|---|---|---|
| BLAZEWATCH | Rebuilds a hidden fire from failing sensors, forecasts and plans | `backend/app/blazewatch` |
| INFERNO ENGINE | Probabilistic fire spread, 100 m cells, ten-minute steps | `backend/app/simulation` |
| ZENORA OPTIMISE | Three ways to allocate resources, with reasons | `backend/app/optimisation` |
| INFERNO LAB | Paired experiments over matched seeds | `backend/app/services/science.py` |
| ZENORA INTELLIGENCE | Links prediction, simulation and allocation | `backend/app/services/intelligence.py` |
| ZENORA DATA | Upload, cleaning, provenance, download connectors | `backend/app/services/ingest.py`, `pipeline.py`, `backend/app/geospatial` |
| Risk models | Random Forest against simpler baselines | `backend/app/ml` |
| ZENORA AI COPILOT | Answers from stored records only | `backend/app/services/copilot.py` |
| Sign-in and roles | Open demo sign-in, built-in accounts or Firebase, with server sessions and roles | `backend/app/core/security.py`, `services/accounts.py` |

## Documents

- [Authentication and Firebase set-up](docs/AUTHENTICATION.md)
- [Production deployment](docs/DEPLOYMENT.md)
- [Architecture and pipeline diagrams](docs/ARCHITECTURE.md)
- [Science: simulator, optimiser and models](docs/SCIENCE.md)
- [Data sources](docs/DATA.md)
- [Database schema](docs/DATABASE.md)
- [Requirement traceability](docs/REQUIREMENTS.md)
- [Business model](docs/BUSINESS.md)
- [Demonstration guide](docs/DEMO.md)
- [Model evaluation](reports/model_evaluation.md) and [strategy benchmark](reports/strategy_benchmark.md)
- API: http://localhost:8000/api/docs, or [docs/openapi.json](docs/openapi.json)

<img src="frontend/public/logo-full.png" alt="Zenora Inferno" width="300">

# ZENORA INFERNO

**Predict. Understand. Simulate. Optimise.**

A wildfire research and decision-support platform. It learns ignition risk from recorded fires, simulates fire spread on a 64 × 64 grid, sends simulated resources to contain it, and explains every step.

It is for research and learning. It is not calibrated against real fires and must not guide decisions in a real emergency.

## Run it

No API keys and no settings.

1. Install Python 3.12, 3.13 or 3.14 from [python.org](https://www.python.org/downloads/).
2. Double-click `START_WINDOWS.bat`. On a Mac, right-click `START_MAC.command` and choose **Open**. On Linux, run `./start_linux.sh`.
3. Your browser opens. Type any email and password, pick a role, then choose **Sign in**.

The first start installs components for a few minutes and needs the internet. After that it works offline, apart from the background map.

This is an open demo sign-in: the password is neither checked nor stored, and people choose their own role. The same email brings back the same work. The app only listens on your own computer. Set `SIGN_IN=accounts` in `.env` for real passwords.

The database, the trained models and the finished competition results are already included.

### Optional extras

None of these is needed.

| Extra | How |
|---|---|
| Real passwords | Create `.env` with the line `SIGN_IN=accounts` |
| Google sign-in, for a public website | [docs/AUTHENTICATION.md](docs/AUTHENTICATION.md) |
| PostgreSQL and HTTPS hosting | [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) |
| Free-form copilot answers, live NASA downloads | Copy `.env.example` to `.env` and add a key |

## BLAZEWATCH

Blazewatch has its own page in the app and one offline command:

```bash
python start.py blazewatch
```

Results are already in [reports/blazewatch](reports/blazewatch). Method and limits: [docs/BLAZEWATCH.md](docs/BLAZEWATCH.md).

## Work on the web app

```bash
cd frontend
npm ci
npm run dev        # http://localhost:5173, passes /api to port 8000
npm run build      # updates what port 8000 serves
```

## Tests

```bash
# inside the .venv that the first start created
pip install -r backend/requirements-dev.txt
cd backend && python -m pytest            # set TEST_DATABASE_URL to run on PostgreSQL
cd ../frontend && npm test
```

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
| Sign-in and roles | Firebase, server sessions, four account types | `backend/app/core/security.py`, `services/accounts.py` |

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

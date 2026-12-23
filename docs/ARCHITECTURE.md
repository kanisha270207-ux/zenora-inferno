# Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[React + TypeScript<br/>Leaflet, Plotly.js]
    FB[Firebase Auth SDK]
  end
  Google[(Firebase Authentication)]
  subgraph Server[FastAPI process]
    SEC[Sessions and roles]
    API[API routers]
    SVC[Services]
    SIM[INFERNO ENGINE]
    OPT[ZENORA OPTIMISE]
    ML[Risk models]
    DATA[ZENORA DATA]
    COP[AI COPILOT]
  end
  DB[(PostgreSQL or SQLite)]
  FILES[(data/ and models/)]
  EXT[NASA FIRMS, Open-Meteo ERA5,<br/>Copernicus DEM, WorldCover]
  LLM[Anthropic API, optional]
  FB <--> Google
  UI -->|session cookie| SEC --> API --> SVC
  SVC --> SIM & OPT & ML & DATA & COP
  OPT <--> SIM
  SVC --> DB
  DATA --> FILES & EXT
  ML --> FILES
  COP -.-> LLM
```

| Folder | Holds |
|---|---|
| `api/` | Routes and status codes only |
| `services/` | Rules that join modules |
| `simulation/`, `optimisation/`, `ml/` | Pure science code, with no database or web imports |
| `geospatial/` | Source connectors and rasters |
| `models/`, `schemas/` | Database tables and request validation |

## Data pipeline

```mermaid
flowchart TD
  R[Raw file, read-only, SHA-256] --> V[Validation: type, contents, checksum]
  V --> C[Cleaning: coordinates, dates, ranges, duplicates]
  C --> F[Feature engineering: season, fuel moisture]
  F --> S[Storage: processed file and database records]
  S --> T[Model training and later-dates test]
  T --> P[Risk prediction]
  P --> Q[Fire simulation]
  Q --> O[Resource optimisation]
  O --> D[Dashboard]
  V & C & F & S & T & P & Q & O -. failure .-> X[Stage marked failed, later stages marked skipped]
```

Every stage records its status, times, input, output, warnings and error in `processing_jobs`.

## Choices worth knowing

- **Common random numbers.** Each random draw depends only on seed, step, direction and cell. Two runs with one seed differ only because of the settings.
- **Compact results.** A run stores when each cell ignited, stopped burning or was treated. The browser rebuilds any step from that.
- **Models are opened only if their checksum matches,** because model files can run code.
- **Pause and resume control playback.** The server computes a run in well under a second, so the clock you pause is the replay's.

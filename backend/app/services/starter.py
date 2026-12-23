"""The ready-made content every copy of the app starts with, and the checks that put it back if it is missing.

An app opened without its database used to look broken: every list was empty. Now, on every start:

1. `install()` copies the files in starter/ that are not there yet. A database with no content is replaced by the ready one.
2. `ensure()` checks that the shared records exist and that each shared model really opens. If not, `build()` recreates
   them from data/raw/bundled in the background, while the app stays usable. Nothing a person made is changed.
"""

import logging
import shutil
import sqlite3
import tempfile
import threading
from pathlib import Path

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import ROOT, get_settings
from app.database.session import SessionLocal, is_sqlite, url
from app.geospatial.sources import SOURCES
from app.ml import training
from app.models.tables import (
    Dataset,
    DatasetSource,
    Experiment,
    Landscape,
    ModelVersion,
    Prediction,
    Report,
    Resource,
    Simulation,
)
from app.optimisation.allocation import KINDS

log = logging.getLogger("zenora.starter")
STARTER = ROOT / "starter"
BUNDLED = ROOT / "data" / "raw" / "bundled"
state = {"data": "ready"}  # ready | preparing | failed

FLEET = [
    ("Crew North", "crew", 8, 12),
    ("Crew South", "crew", 56, 10),
    ("Engine East", "engine", 34, 58),
    ("Engine West", "engine", 40, 4),
    ("Dozer 1", "dozer", 58, 50),
    ("Aircraft 1", "aircraft", 2, 60),
]
CAL_FIRES, CAL_WEEKS = (
    "California fires of 100 acres or more, 1992-2015",
    "California weekly fire history by 0.5° cell, 2004-2015",
)
ORE_WEEKS, FLO_WEEKS = (
    "Oregon weekly fire history by 0.5° cell, 2004-2015",
    "Florida weekly fire history by 0.5° cell, 2004-2015",
)
SYNTH, INDIA = "Synthetic ignition dataset, seed 7", "Simulated South India weather and fires"
DATASETS = [  # name, file (None is generated), provenance
    (CAL_FIRES, "fpa_fod_california_100ac.csv", "observed"),
    ("US fires of 5,000 acres or more outside California, 1992-2015", "us_large_fires_1992_2015.csv.gz", "observed"),
    (CAL_WEEKS, "california_cell_weeks.csv.gz", "processed"),
    (ORE_WEEKS, "oregon_cell_weeks.csv.gz", "processed"),
    (FLO_WEEKS, "florida_cell_weeks.csv.gz", "processed"),
    ("Simulated South India fire locations", "simulated_south_india_fires.csv", "synthetic"),
    (INDIA, "simulated_south_india_weather.csv", "synthetic"),
    ("Simulated messy file, for the cleaning demo", "simulated_messy_file.csv", "synthetic"),
    (SYNTH, None, "synthetic"),
]
MODELS = [
    ("California fire history", CAL_WEEKS),
    ("Oregon fire history", ORE_WEEKS),
    ("Florida fire history", FLO_WEEKS),
    ("South India weather (simulated)", INDIA),
    ("Synthetic landscape risk", SYNTH),
]
LANDSCAPES = [
    ("Sierra foothills (synthetic terrain)", 38.60, -120.45, 11),
    ("Western Ghats (synthetic terrain)", 11.55, 76.55, 21),
    ("Nilgiri Hills (synthetic terrain)", 11.38, 76.75, 33),
    ("Himalayan foothills (synthetic terrain)", 30.10, 78.60, 47),
    ("Oregon Cascades (synthetic terrain)", 44.05, -121.95, 58),
    ("Arizona White Mountains (synthetic terrain)", 33.80, -109.30, 64),
]


# ---------------------------------------------------------------- files
def _is_empty(path: Path) -> bool:
    """True when a database holds no accounts and no landscapes, so nothing is lost by replacing it."""
    try:
        with sqlite3.connect(path) as c:
            tables = {r[0] for r in c.execute("select name from sqlite_master where type='table'")}
            return not any(
                t in tables and c.execute(f"select 1 from {t} limit 1").fetchone() for t in ("users", "landscapes")
            )
    except sqlite3.DatabaseError:
        return False


def install() -> None:
    """Runs before the database is opened."""
    s = get_settings()
    if not STARTER.is_dir() or s.app_env == "test":
        return
    for source, target in ((STARTER / "data", s.data_dir), (STARTER / "models", s.model_dir)):
        for f in source.rglob("*"):
            to = target / f.relative_to(source)
            if f.is_file() and not to.exists():
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f, to)
    ready = STARTER / "zenora_inferno.db"
    if is_sqlite and ":memory:" not in url and ready.is_file():
        db = Path(url.removeprefix("sqlite:///"))
        if not db.exists() or _is_empty(db):
            for old in (db, Path(f"{db}-wal"), Path(f"{db}-shm")):
                old.unlink(missing_ok=True)
            shutil.copyfile(ready, db)


# ---------------------------------------------------------------- checks
def opens(m: ModelVersion) -> bool:
    """A model counts only if its file is there, unchanged, and makes a prediction with the installed libraries."""
    from app.services import ingest

    try:
        bundle = training.load(ingest.resolve(m.artifact_path), m.artifact_sha256)
        row = {f: bundle["medians"][f] for f in bundle["features"] if not f.startswith("vegetation: ")}
        training.predict(bundle, pd.DataFrame([{**row, "vegetation_type": "Grassland"}]))
        return True
    except Exception as exc:
        log.warning("Model %s cannot be used and will be trained again: %s", m.name, exc)
        return False


def missing(db: Session) -> list[str]:
    has = lambda model, column, name: db.scalar(select(model.id).where(model.name == name, column.is_(None)).limit(1))
    out = [f"dataset {n}" for n, *_ in DATASETS if not has(Dataset, Dataset.owner_id, n)]
    out += [f"landscape {n}" for n, *_ in LANDSCAPES if not has(Landscape, Landscape.owner_id, n)]
    for name, _ in MODELS:
        m = db.scalar(select(ModelVersion).where(ModelVersion.name == name, ModelVersion.owner_id.is_(None)).limit(1))
        if not m or not opens(m):
            out.append(f"model {name}")
    count = lambda model, column: db.scalar(select(func.count()).select_from(model).where(column.is_(None)))
    for model, column in (
        (Resource, Resource.owner_id),
        (Simulation, Simulation.user_id),
        (Prediction, Prediction.user_id),
        (Experiment, Experiment.user_id),
    ):
        if not count(model, column):
            out.append(model.__tablename__)
    return out


def ensure() -> None:
    if get_settings().app_env == "test":
        return
    with SessionLocal() as db:
        gaps = missing(db)
    if not gaps:
        return
    log.warning("Adding the starter content that is missing: %s", ", ".join(gaps))
    state["data"] = "preparing"
    threading.Thread(target=_repair, daemon=True).start()


def _repair() -> None:
    try:
        build(quiet=True)
        state["data"] = "ready"
    except Exception:
        log.exception("The starter content could not be prepared")
        state["data"] = "failed"


# ---------------------------------------------------------------- building
def build(quiet: bool = False) -> None:
    """Creates whatever is missing. Safe to run again at any time."""
    say = (lambda *_: None) if quiet else print
    with SessionLocal() as db:
        for s in SOURCES:
            db.merge(DatasetSource(**s))
        db.commit()
        _datasets(db, say)
        _models(db, say)
        _landscapes(db, say)
        _examples(db, say)
    say("Setup complete")


def _datasets(db: Session, say) -> None:
    from app.ml.synthetic import generate
    from app.services import pipeline

    fpa = next(s for s in SOURCES if s["key"] == "fpa_fod")
    with tempfile.TemporaryDirectory() as tmp:
        for name, file, provenance in reversed(DATASETS):  # lists show the newest first
            if db.scalar(select(Dataset.id).where(Dataset.name == name, Dataset.owner_id.is_(None))):
                continue
            path = BUNDLED / file if file else Path(tmp) / "synthetic_ignitions_seed7.csv"
            if not file:
                generate(seed=7).to_csv(path, index=False)
            if provenance == "synthetic":
                meta = dict(source_key="synthetic", provider="ZENORA INFERNO", licence="Same as this project")
            else:
                meta = dict(
                    source_key="fpa_fod", provider=fpa["provider"], source_url=fpa["url"], licence=fpa["licence"]
                )
            ds = pipeline.register(db, path, path.name, name=name, provenance=provenance, **meta)
            say("Dataset", "ready: " if pipeline.process_dataset(db, ds) else "FAILED:", name)


def _models(db: Session, say) -> None:
    from app.services import science

    for name, dataset in reversed(MODELS):  # lists show the newest first
        m = db.scalar(select(ModelVersion).where(ModelVersion.name == name, ModelVersion.owner_id.is_(None)).limit(1))
        if m and opens(m):
            continue
        ds = db.scalar(select(Dataset).where(Dataset.name == dataset, Dataset.owner_id.is_(None)))
        new = science.train_model(db, ds, None, name)
        if m:  # keep the record, because predictions point to it, and give it the new file
            for k in ("artifact_path", "artifact_sha256", "metrics", "features", "params", "dataset_sha256"):
                setattr(m, k, getattr(new, k))
            db.delete(new)
            db.commit()
            new = m
        say(f"Model trained: {name}, ROC-AUC on later dates {new.metrics['models']['Random Forest']['roc_auc']}")


def _landscapes(db: Session, say) -> None:
    from app.schemas.requests import LandscapeIn
    from app.services import science

    for name, lat, lon, seed in LANDSCAPES:
        if not db.scalar(select(Landscape.id).where(Landscape.name == name, Landscape.owner_id.is_(None))):
            science.create_landscape(db, LandscapeIn(name=name, latitude=lat, longitude=lon, seed=seed), None)
            say("Landscape ready: ", name)
    if not db.scalar(select(Resource.id).where(Resource.owner_id.is_(None)).limit(1)):
        db.add_all(
            Resource(name=n, kind=k, row=r, col=c, capacity=KINDS[k][0], speed=KINDS[k][1]) for n, k, r, c in FLEET
        )
        db.commit()


def _examples(db: Session, say) -> None:
    """Shared example results. All are computed here by the app itself."""
    from app.api.data import default_ignition
    from app.schemas.requests import ExperimentIn, PredictIn, ScenarioIn, SimulationIn, WeatherIn
    from app.services import reports, science

    shared = lambda model, name: db.scalar(
        select(model).where(model.name == name, model.owner_id.is_(None)).order_by(model.created_at).limit(1)
    )
    lands = [shared(Landscape, n) for n, *_ in LANDSCAPES]
    start = lambda land: [default_ignition(land)]
    if not db.scalar(select(Simulation.id).where(Simulation.user_id.is_(None)).limit(1)):
        science.run_simulation(
            db,
            SimulationIn(
                landscape_id=lands[0].id, name="Reference run, no resources", ignitions=start(lands[0]), seed=42
            ),
            None,
        )
        weathers = [WeatherIn(), WeatherIn(temperature=36, relative_humidity=18, wind_speed=28, wind_direction=250)]
        for i, land in enumerate(lands):
            science.run_simulation(
                db,
                SimulationIn(
                    landscape_id=land.id,
                    name=f"Example: {land.name.split(' (')[0]}, constraint-aware response",
                    ignitions=start(land),
                    seed=42,
                    strategy="constraint_aware",
                    weather=weathers[i % 2],
                ),
                None,
            )
        say("Example simulations ready")
    if not db.scalar(select(Prediction.id).where(Prediction.user_id.is_(None)).limit(1)):
        grid, hot = shared(ModelVersion, "Synthetic landscape risk"), shared(ModelVersion, MODELS[3][0])
        for land in lands:
            for m in (hot, grid):
                body = PredictIn(model_id=m.id, scope="landscape", landscape_id=land.id, on_date="2026-03-25")
                science.run_prediction(db, body, None)
        for name, dataset in reversed(MODELS[:3]):
            body = PredictIn(
                model_id=shared(ModelVersion, name).id,
                scope="region",
                dataset_id=shared(Dataset, dataset).id,
                on_date="2015-08-02",
            )
            science.run_prediction(db, body, None)
        say("Example predictions ready")
    if not db.scalar(select(Experiment.id).where(Experiment.user_id.is_(None)).limit(1)):
        nearest = dict(strategy="baseline")
        plans = [
            (
                "Example: does stronger wind beat the crews?",
                lands[4],
                [
                    ScenarioIn(name=f"Wind {v} km/h", strategy="constraint_aware", weather=WeatherIn(wind_speed=v))
                    for v in (10, 25, 45)
                ],
            ),
            (
                "Example: how much does a faster dispatch help?",
                lands[1],
                [ScenarioIn(name=f"Dispatch after {d * 10} min", response_delay=d, **nearest) for d in (12, 6, 3)],
            ),
            (
                "Example: which strategy limits the fire best?",
                lands[0],
                [
                    ScenarioIn(name=science.STRATEGY_NAMES[x], strategy=x)
                    for x in ("baseline", "risk_priority", "constraint_aware", "none")
                ],
            ),
        ]
        for name, land, scenarios in plans:
            body = ExperimentIn(landscape_id=land.id, name=name, ignitions=start(land), runs=20, scenarios=scenarios)
            last = science.run_experiment(db, body, None)
        sim = db.scalar(select(Simulation).where(Simulation.user_id.is_(None)).order_by(Simulation.created_at.desc()))
        for kind, row, make in (
            ("experiment", last, reports.experiment),
            ("simulation", sim, reports.simulation),
            ("model", shared(ModelVersion, "California fire history"), reports.model),
        ):
            title, text = make(db, row)
            db.add(Report(title=title, subject=kind, subject_id=row.id, markdown=text))
        db.commit()
        say("Example experiments and reports ready")

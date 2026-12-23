import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import api_error, audit, compute_slot, current_user, require
from app.database.session import get_db
from app.geospatial import sources
from app.models.tables import Dataset, DatasetSource, FireRecord, Landscape, ModelVersion, ProcessingJob, User, new_id
from app.schemas.requests import FirmsIn, LandscapeIn, PipelineIn, PredictIn, SimulationIn, WeatherIn, WeatherJoinIn
from app.services import ingest, pipeline, science
from app.services.access import fetch, own, visible

router = APIRouter(tags=["Data and pipeline"])
writer = require("data.write")


def job(j: ProcessingJob) -> dict:
    return {
        k: getattr(j, k)
        for k in (
            "id",
            "run_id",
            "dataset_id",
            "position",
            "stage",
            "status",
            "started_at",
            "finished_at",
            "input_ref",
            "output_ref",
            "warnings",
            "error",
            "details",
        )
    }


def dataset(d: Dataset) -> dict:
    return {
        k: getattr(d, k)
        for k in (
            "id",
            "source_key",
            "name",
            "provider",
            "source_url",
            "licence",
            "provenance",
            "kind",
            "file_format",
            "status",
            "row_count",
            "variables",
            "bounds",
            "start_date",
            "end_date",
            "quality",
            "created_at",
            "raw_sha256",
            "processed_sha256",
        )
    } | {"shared": d.owner_id is None, "raw_name": Path(d.raw_path).name}


@router.get("/sources")
def list_sources(user: User = Depends(current_user), db: Session = Depends(get_db)):
    ready = {"firms": bool(get_settings().firms_map_key)}
    return [
        {c.key: getattr(s, c.key) for c in DatasetSource.__table__.columns} | {"ready": ready.get(s.key, True)}
        for s in db.scalars(select(DatasetSource).order_by(DatasetSource.name))
    ]


@router.get("/datasets")
def list_datasets(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [
        dataset(d)
        for d in db.scalars(select(Dataset).where(visible(Dataset, user)).order_by(Dataset.created_at.desc()))
    ]


@router.get("/datasets/{id_}")
def get_dataset(id_: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = fetch(db, Dataset, id_, user, "dataset")
    jobs = db.scalars(select(ProcessingJob).where(ProcessingJob.dataset_id == d.id)).all()
    latest = {}
    for j in jobs:
        latest[j.run_id] = max(latest.get(j.run_id, j.created_at), j.created_at)
    jobs.sort(key=lambda j: (-latest[j.run_id].timestamp(), j.position))  # newest run first, stages in order
    sample = []
    if d.status == "ready" and d.kind != "raster":
        head = pd.read_csv(ingest.resolve(d.processed_path), nrows=8)
        sample = head.astype(object).where(head.notna(), None).to_dict("records")
    return {**dataset(d), "history": [job(j) for j in jobs], "sample": sample}


@router.post("/datasets", status_code=201, dependencies=[Depends(compute_slot)])
def upload(
    file: UploadFile = File(...),
    name: str = Form(..., min_length=1, max_length=200),
    provider: str = Form("", max_length=200),
    source_url: str = Form("", max_length=500),
    licence: str = Form("Not stated", max_length=1000),
    provenance: str = Form("observed", pattern="^(observed|processed|synthetic)$"),
    user: User = Depends(writer),
    db: Session = Depends(get_db),
):
    limit = get_settings().max_upload_mb * 1_000_000
    filename = ingest.safe_name(file.filename or "upload")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / filename
        size = 0
        with path.open("wb") as out:
            while chunk := file.file.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    raise api_error(413, "too_large", f"The file is larger than {get_settings().max_upload_mb} MB.")
                out.write(chunk)
        try:
            ingest.detect_format(path)
        except ingest.DatasetError as exc:
            raise api_error(422, "bad_file", str(exc))
        d = pipeline.register(
            db,
            path,
            filename,
            owner_id=user.id,
            name=name.strip(),
            provider=provider,
            source_url=source_url if source_url.startswith(("http://", "https://")) else "",
            licence=licence,
            provenance=provenance,
        )
    pipeline.process_dataset(db, d, user.id)
    audit(db, user, "dataset.uploaded", d.id)
    db.commit()
    return get_dataset(d.id, user, db)


@router.post("/datasets/{id_}/process", dependencies=[Depends(compute_slot)])
def reprocess(id_: str, user: User = Depends(writer), db: Session = Depends(get_db)):
    d = own(fetch(db, Dataset, id_, user, "dataset"), user)
    pipeline.process_dataset(db, d, user.id)
    return get_dataset(d.id, user, db)


@router.delete("/datasets/{id_}", status_code=204)
def remove(id_: str, user: User = Depends(writer), db: Session = Depends(get_db)):
    d = own(fetch(db, Dataset, id_, user, "dataset"), user)
    if db.scalar(select(func.count(ModelVersion.id)).where(ModelVersion.dataset_id == d.id)):
        raise api_error(409, "in_use", "A trained model depends on this dataset, so it is kept for reproducibility.")
    files = {ingest.resolve(p) for p in (d.raw_path, d.processed_path) if p}
    db.delete(d)
    audit(db, user, "dataset.deleted", id_)
    db.commit()
    for f in files:
        if f.exists():
            f.chmod(0o644)  # Windows refuses to delete read-only files
            f.unlink()


@router.get("/datasets/{id_}/download")
def download(id_: str, user: User = Depends(require("export")), db: Session = Depends(get_db)):
    d = fetch(db, Dataset, id_, user, "dataset")
    if d.status != "ready":
        raise api_error(409, "not_ready", "This dataset has not been processed.")
    path = ingest.resolve(d.processed_path)
    return FileResponse(
        path,
        filename=ingest.safe_name(d.name)
        + "".join(path.suffixes[-2:] if path.name.endswith(".csv.gz") else path.suffixes[-1:]),
    )


def _from_source(db, user, frame_or_bytes, filename, **meta) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / filename
        if isinstance(frame_or_bytes, bytes):
            path.write_bytes(frame_or_bytes)
        else:
            frame_or_bytes.to_csv(path, index=False)
        s = db.get(DatasetSource, meta["source_key"])
        d = pipeline.register(
            db, path, filename, owner_id=user.id, provider=s.provider, source_url=s.url, licence=s.licence, **meta
        )
    pipeline.process_dataset(db, d, user.id)
    return get_dataset(d.id, user, db)


@router.post("/datasets/acquire/firms", status_code=201, dependencies=[Depends(compute_slot)])
def acquire_firms(body: FirmsIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    try:
        raw = sources.fetch_firms((body.west, body.south, body.east, body.north), body.product, body.start, body.days)
    except sources.SourceError as exc:
        raise api_error(502, "source_failed", str(exc))
    return _from_source(
        db,
        user,
        raw,
        f"firms_{body.product}_{body.start}.csv",
        source_key="firms",
        name=f"FIRMS {body.product.replace('_', ' ')}, {body.start}, {body.days} days",
        provenance="observed",
    )


@router.post("/datasets/acquire/weather", status_code=201, dependencies=[Depends(compute_slot)])
def acquire_weather(body: WeatherJoinIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    """Builds a labelled training table: recorded fires plus pseudo-absences, each joined to ERA5 weather for its day."""
    d = fetch(db, Dataset, body.dataset_id, user, "dataset")
    if d.kind != "fire_points" or d.status != "ready":
        raise api_error(422, "not_fire_points", "Choose a processed dataset of fire locations.")
    fires = ingest.load_processed(d)
    if "date" not in fires or fires.date.notna().sum() < 30:
        raise api_error(422, "no_dates", "At least 30 fires need dates.")
    try:
        table = sources.fetch_weather(sources.sample_with_absences(fires, body.fires, body.seed))
    except sources.SourceError as exc:
        raise api_error(502, "source_failed", str(exc))
    return _from_source(
        db,
        user,
        table,
        "fires_with_era5.csv",
        source_key="era5",
        name=f"{d.name[:140]} with ERA5 weather",
        provenance="processed",
    )


@router.post("/datasets/{id_}/scenario", status_code=201)
def scenario(id_: str, user: User = Depends(require("simulate")), db: Session = Depends(get_db)):
    """A simulation set-up from a dataset: a grid where its fires were, and their typical weather if it was recorded."""
    d = fetch(db, Dataset, id_, user, "dataset")
    if d.status != "ready" or d.kind == "raster":
        raise api_error(422, "not_usable", "Choose a processed dataset with locations.")
    df = ingest.load_processed(d).dropna(subset=["latitude", "longitude"])
    burned = df[df.fire == 1] if "fire" in df and (df.fire == 1).any() else df
    if "size_ha" in burned and burned.size_ha.notna().any():
        spot = burned.loc[burned.size_ha.idxmax()]
    else:  # the place with the most fires
        cell = (
            (burned.latitude // 0.25).astype(int).astype(str) + "/" + (burned.longitude // 0.25).astype(int).astype(str)
        )
        spot = burned[cell == cell.mode()[0]].iloc[0]
    lat, lon = float(np.clip(spot.latitude, -80, 80)), float(spot.longitude)
    seed = int(d.raw_sha256[:6], 16)
    name = f"Near {d.name[:100]} ({lat:.2f}, {lon:.2f})"
    land = db.scalar(select(Landscape).where(Landscape.owner_id == user.id, Landscape.name == name).limit(1))
    land = land or science.create_landscape(db, LandscapeIn(name=name, latitude=lat, longitude=lon, seed=seed), user)
    limits = {
        "temperature": (-10, 55),
        "relative_humidity": (1, 100),
        "wind_speed": (0, 100),
        "wind_direction": (0, 360),
        "rainfall": (0, 100),
    }
    weather = WeatherIn().model_dump()
    recorded = [k for k in limits if k in burned and burned[k].notna().any()]
    for k in recorded:
        weather[k] = round(float(np.clip(burned[k].median(), *limits[k])), 1)
    return {"landscape_id": land.id, "weather": weather, "weather_from_data": recorded}


@router.get("/fires")
def fires(
    dataset_id: str | None = None,
    year_from: int | None = Query(None, ge=1900, le=2200),
    year_to: int | None = Query(None, ge=1900, le=2200),
    limit: int = Query(5000, ge=1, le=10000),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    from datetime import date

    q = select(FireRecord, Dataset.provenance).join(Dataset).where(visible(Dataset, user))
    if dataset_id:
        q = q.where(FireRecord.dataset_id == dataset_id)
    if year_from:
        q = q.where(FireRecord.occurred_on >= date(year_from, 1, 1))
    if year_to:
        q = q.where(FireRecord.occurred_on <= date(year_to, 12, 31))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.execute(q.order_by(FireRecord.size_ha.desc().nulls_last(), FireRecord.id).limit(limit)).all()
    return {
        "total": total,
        "returned": len(rows),
        "fires": [
            {
                "latitude": f.latitude,
                "longitude": f.longitude,
                "date": f.occurred_on,
                "size_ha": f.size_ha,
                "name": (f.attributes or {}).get("fire_name"),
                "cause": (f.attributes or {}).get("cause"),
                "provenance": p,
            }
            for f, p in rows
        ],
    }


@router.get("/pipeline/runs")
def runs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    jobs = db.scalars(
        select(ProcessingJob).where(visible(ProcessingJob, user)).order_by(ProcessingJob.created_at.desc()).limit(200)
    ).all()
    grouped: dict[str, list] = {}
    for j in jobs:
        grouped.setdefault(j.run_id, []).append(job(j))
    return [{"run_id": k, "stages": sorted(v, key=lambda x: x["position"])} for k, v in list(grouped.items())[:20]]


@router.post("/pipeline/run", dependencies=[Depends(compute_slot), Depends(require("model.train"))])
def full_run(body: PipelineIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    """Raw file to optimised simulation in one tracked run."""
    d = fetch(db, Dataset, body.dataset_id, user, "dataset")
    land = fetch(db, Landscape, body.landscape_id, user, "landscape")
    box = {}

    def train(s):
        m = box["model"] = science.train_model(db, d, user, "Pipeline model", {"n_estimators": 100}, body.seed)
        rf = m.metrics["models"]["Random Forest"]
        s.done(
            f"{m.name} v{m.version}",
            ["Trained on synthetic data"] if m.data_provenance == "synthetic" else [],
            model_id=m.id,
            roc_auc=rf["roc_auc"],
        )

    def predict(s):
        p = box["pred"] = science.run_prediction(
            db, PredictIn(model_id=box["model"].id, scope="landscape", landscape_id=land.id), user
        )
        s.done(f"Risk map for {p.summary['places']:,} cells", prediction_id=p.id)

    def simulate(strategy):
        def go(s):
            sim = science.run_simulation(
                db,
                SimulationIn(
                    landscape_id=land.id,
                    name=f"Pipeline: {science.STRATEGY_NAMES[strategy]}",
                    ignitions=[default_ignition(land)],
                    seed=body.seed,
                    strategy=strategy,
                    prediction_id=box["pred"].id,
                ),
                user,
            )
            s.done(f"{sim.metrics['burned_area_ha']:,.0f} ha burned", simulation_id=sim.id)

        return go

    def dashboard(s):
        from app.api.insight import overview

        o = overview(user, db)
        s.done("Overview figures refreshed", simulations=o["counts"]["simulations"], models=o["counts"]["models"])

    stages = (
        pipeline.dataset_stages(db, d)
        if d.owner_id == user.id
        else [
            (
                "Data check",
                d.processed_path or "",
                lambda s: s.done(f"{len(ingest.load_processed(d)):,} processed rows, checksum matches"),
            )
        ]
    )
    stages += [
        ("Model training", d.name, train),
        ("Risk prediction", land.name, predict),
        ("Fire simulation", land.name, simulate("none")),
        ("Resource optimisation", land.name, simulate("constraint_aware")),
        ("Dashboard", "Stored results", dashboard),
    ]
    run_id, ok = pipeline.run_stages(db, stages, user_id=user.id, run_id=new_id())
    jobs = db.scalars(select(ProcessingJob).where(ProcessingJob.run_id == run_id).order_by(ProcessingJob.position))
    return {"run_id": run_id, "succeeded": ok, "stages": [job(j) for j in jobs]}


def default_ignition(land: Landscape) -> tuple[int, int]:
    """The burnable, non-moist cell closest to (30, 30)."""
    import numpy as np

    from app.simulation.landscape import LandscapeGrid

    g = LandscapeGrid.from_bytes(land.arrays)
    ok = np.argwhere((g.vegetation > 0) & (g.vegetation != 4) & (g.assets == 0))
    if not len(ok):
        raise ValueError("This landscape has nothing that can burn.")
    r, c = ok[np.argmin(np.hypot(*(ok - 30).T))]
    return int(r), int(c)

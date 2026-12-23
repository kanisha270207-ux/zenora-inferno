"""Runs tracked pipeline stages. A failed stage is recorded as failed and every later stage as skipped."""

import logging
import shutil
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.geospatial.sources import SourceError
from app.ml.features import engineer
from app.ml.training import TrainingError
from app.models.tables import Dataset, ProcessingJob, new_id, now
from app.services import ingest
from app.services.ingest import DatasetError

log = logging.getLogger("zenora.pipeline")
EXPECTED = (DatasetError, TrainingError, SourceError, ValueError)


class Stage:
    def __init__(self, job):
        self.job = job

    def done(self, output: str = "", warnings=(), **details):
        self.job.output_ref, self.job.warnings, self.job.details = output[:500], list(warnings), details


def run_stages(
    db: Session, stages: list[tuple[str, str, callable]], *, user_id=None, dataset_id=None, run_id=None
) -> tuple[str, bool]:
    """stages: (name, input reference, function taking a Stage). Commits after every stage so progress is visible."""
    run_id = run_id or new_id()
    jobs = [
        ProcessingJob(run_id=run_id, user_id=user_id, dataset_id=dataset_id, position=i, stage=n, input_ref=ref[:500])
        for i, (n, ref, _) in enumerate(stages)
    ]
    db.add_all(jobs)
    db.commit()
    ok = True
    for job, (name, _, fn) in zip(jobs, stages):
        if not ok:
            job.status = "skipped"
            continue
        job.status, job.started_at = "running", now()
        db.commit()
        try:
            fn(Stage(job))
            job.status, job.finished_at = "succeeded", now()
            db.commit()
        except Exception as exc:
            db.rollback()
            ok = False
            if isinstance(exc, HTTPException):
                message = exc.detail["message"] if isinstance(exc.detail, dict) else str(exc.detail)
            elif isinstance(exc, EXPECTED):
                message = str(exc)
            else:
                log.exception("Stage failed", extra={"fields": {"stage": name, "run_id": run_id}})
                message = f"Unexpected error in this stage. Quote run {run_id[:8]} when reporting it."
            job = db.get(ProcessingJob, job.id)
            job.status, job.error, job.finished_at = "failed", message, now()
            db.commit()
    db.commit()
    return run_id, ok


def register(db: Session, source: Path, filename: str, *, move=False, **meta) -> Dataset:
    ds = Dataset(id=new_id(), raw_path="", raw_sha256="", **meta)
    folder = get_settings().data_dir / "raw" / ds.id
    folder.mkdir(parents=True)
    target = folder / ingest.safe_name(filename)
    (shutil.move if move else shutil.copyfile)(source, target)
    target.chmod(0o444)  # raw data is read-only from here on
    ds.raw_path, ds.raw_sha256 = ingest.rel(target), ingest.sha256(target)
    db.add(ds)
    db.commit()
    return ds


def dataset_stages(db: Session, ds: Dataset) -> list:
    box = {}
    raw = ingest.resolve(ds.raw_path)

    def validate(s: Stage):
        if ingest.sha256(raw) != ds.raw_sha256:
            raise DatasetError("The raw file no longer matches its recorded checksum.")
        ds.file_format = ingest.detect_format(raw)
        if ds.file_format == "GeoTIFF":
            box["raster"] = ingest.inspect_raster(raw)
            return s.done("GeoTIFF readable", crs=box["raster"]["crs"], size=box["raster"]["size"])
        df, renamed = ingest.standardise(ingest.read_table(raw, ds.file_format))
        box["df"] = df
        s.done(f"{len(df):,} rows, {len(df.columns)} columns", renamed=renamed)

    def clean(s: Stage):
        if "raster" in box:
            ds.quality = {
                "status": "Good" if box["raster"]["variables"][0]["missing_share"] < 0.2 else "Usable with gaps",
                "issues": [],
                "rows_in": box["raster"]["rows"],
                "rows_out": box["raster"]["rows"],
                "missing_share": {},
            }
            return s.done("No cleaning needed for a raster")
        box["df"], ds.quality = ingest.clean(box["df"])
        q = ds.quality
        s.done(
            f"{q['rows_out']:,} of {q['rows_in']:,} rows kept",
            [f"{i['check']}: {i['rows']:,} rows. {i['action']}." for i in q["issues"]],
        )

    def features(s: Stage):
        if "raster" in box:
            ds.kind = "raster"
            return s.done("Slope is calculated when a landscape is built from this raster")
        ds.kind = ingest.classify(box["df"])
        box["df"], notes = engineer(box["df"])
        s.done("; ".join(notes) or "No derived columns needed", kind=ds.kind)

    def store(s: Stage):
        if "raster" in box:
            r = box["raster"]
            ds.bounds, ds.row_count, ds.variables = r["bounds"], r["rows"], r["variables"]
            ds.processed_path, ds.processed_sha256 = ds.raw_path, ds.raw_sha256
            loaded = {}
        else:
            loaded = ingest.store(db, ds, box["df"])
        ds.status = "ready"
        s.done(ds.processed_path, **loaded)

    return [
        ("Validation", ds.raw_path, validate),
        ("Cleaning", ds.raw_path, clean),
        ("Feature engineering", "Cleaned table", features),
        ("Storage", "Engineered table", store),
    ]


def process_dataset(db: Session, ds: Dataset, user_id=None) -> bool:
    _, ok = run_stages(db, dataset_stages(db, ds), user_id=user_id, dataset_id=ds.id)
    if not ok:
        ds.status = "failed"
        db.commit()
    return ok

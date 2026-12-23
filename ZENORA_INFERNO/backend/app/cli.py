"""Command line tools. Run from the backend folder: python -m app.cli <command>"""
import argparse
import logging
import tempfile
from pathlib import Path

from sqlalchemy import select

from app.core.config import ROOT
from app.database.migrate import upgrade
from app.database.session import SessionLocal
from app.geospatial.sources import SOURCES
from app.models.tables import Dataset, DatasetSource, Landscape, ModelVersion, Resource, Simulation, User
from app.optimisation.allocation import KINDS

FLEET = [("Crew North", "crew", 8, 12), ("Crew South", "crew", 56, 10), ("Engine East", "engine", 34, 58), ("Engine West", "engine", 40, 4), ("Dozer 1", "dozer", 58, 50), ("Aircraft 1", "aircraft", 2, 60)]


def seed() -> None:
    from app.api.data import default_ignition
    from app.ml.synthetic import generate
    from app.schemas.requests import LandscapeIn, SimulationIn
    from app.services import pipeline, science
    upgrade()
    raw = ROOT / "data" / "raw" / "bundled"
    with SessionLocal() as db:
        for s in SOURCES:
            db.merge(DatasetSource(**s))
        db.commit()
        fpa = next(s for s in SOURCES if s["key"] == "fpa_fod")
        have = set(db.scalars(select(Dataset.name).where(Dataset.owner_id.is_(None))))
        meta = dict(source_key="fpa_fod", provider=fpa["provider"], source_url=fpa["url"], licence=fpa["licence"])
        jobs = [("California fires of 100 acres or more, 1992-2015", raw / "fpa_fod_california_100ac.csv", dict(meta, provenance="observed")),
                ("California weekly fire history by 0.5° cell, 2004-2015", raw / "california_cell_weeks.csv.gz", dict(meta, provenance="processed"))]
        with tempfile.TemporaryDirectory() as tmp:
            synth = Path(tmp) / "synthetic_ignitions_seed7.csv"
            generate(seed=7).to_csv(synth, index=False)
            jobs.append(("Synthetic ignition dataset, seed 7", synth, dict(source_key="synthetic", provider="ZENORA INFERNO", licence="Same as this project", provenance="synthetic")))
            for name, path, m in jobs:
                if name in have:
                    continue
                ds = pipeline.register(db, path, path.name, name=name, **m)
                print("Dataset", "ready: " if pipeline.process_dataset(db, ds) else "FAILED:", name)
        for ds_name, model_name in ((jobs[1][0], "California fire history"), (jobs[2][0], "Synthetic landscape risk")):
            if not db.scalar(select(ModelVersion.id).where(ModelVersion.name == model_name, ModelVersion.owner_id.is_(None))):
                ds = db.scalar(select(Dataset).where(Dataset.name == ds_name, Dataset.owner_id.is_(None)))
                m = science.train_model(db, ds, None, model_name)
                print(f"Model trained: {model_name}, ROC-AUC on later dates {m.metrics['models']['Random Forest']['roc_auc']}")
        if not db.scalar(select(Landscape.id).where(Landscape.owner_id.is_(None))):
            for name, lat, lon, s in (("Sierra foothills (synthetic terrain)", 38.60, -120.45, 11), ("Western Ghats (synthetic terrain)", 11.55, 76.55, 21)):
                science.create_landscape(db, LandscapeIn(name=name, latitude=lat, longitude=lon, seed=s), None)
            print("Landscapes created")
        if not db.scalar(select(Resource.id).where(Resource.owner_id.is_(None))):
            db.add_all(Resource(name=n, kind=k, row=r, col=c, capacity=KINDS[k][0], speed=KINDS[k][1]) for n, k, r, c in FLEET)
            db.commit()
        if not db.scalar(select(Simulation.id).where(Simulation.user_id.is_(None))):
            land = db.scalar(select(Landscape).where(Landscape.owner_id.is_(None)).order_by(Landscape.created_at))
            science.run_simulation(db, SimulationIn(landscape_id=land.id, name="Reference run, no resources", ignitions=[default_ignition(land)], seed=42), None)
            print("Reference simulation stored")
    print("Setup complete")


def make_admin(email: str) -> None:
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email.strip().lower()))
        if not u:
            raise SystemExit("No account has that email. The person must sign in once first.")
        u.account_type, u.onboarded = "administrator", True
        db.commit()
    print(f"{email} is now an administrator")


def reset_password(email: str) -> None:
    import secrets

    from sqlalchemy import update

    from app.core.security import hash_password
    from app.models.tables import UserSession, now
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email.strip().lower()))
        if not u or not u.firebase_uid.startswith("local:"):
            raise SystemExit("No built-in account has that email.")
        new = secrets.token_urlsafe(9) + "-7a"
        u.password_hash = hash_password(new)
        db.execute(update(UserSession).where(UserSession.user_id == u.id).values(revoked_at=now()))
        db.commit()
    print(f"New password for {email}: {new}\nSign in with it, then change it in Settings.")


if __name__ == "__main__":
    logging.basicConfig(level="WARNING")
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("seed", help="create the database, load bundled data and train the starter models")
    sub.add_parser("migrate", help="apply database migrations")
    a = sub.add_parser("make-admin", help="give an existing account administrator access")
    a.add_argument("email")
    r = sub.add_parser("reset-password", help="give a built-in account a new random password")
    r.add_argument("email")
    b = sub.add_parser("blazewatch", help="reconstruct, forecast and plan for the Blazewatch fires, offline")
    b.add_argument("--scenario", choices=["CAL01", "BLIND01", "BLIND02"], help="run only one")
    b.add_argument("--quick", action="store_true", help="fewer samples: about two minutes per scenario")
    b.add_argument("--twins", action="store_true", help="also test on synthetic fires with known truth")
    args = p.parse_args()
    if args.command == "blazewatch":
        from app.blazewatch.run import main
        main(args.scenario, args.quick, args.twins)
    else:
        {"seed": seed, "migrate": upgrade, "reset-password": lambda: reset_password(args.email)}.get(args.command, lambda: make_admin(args.email))()

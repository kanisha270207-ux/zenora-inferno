from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import api_error, audit, compute_slot, current_user, require
from app.database.session import get_db
from app.geospatial.sources import SourceError
from app.ml.training import TrainingError
from app.models.tables import Dataset, Experiment, Landscape, ModelVersion, Prediction, Resource, Simulation, User
from app.optimisation.allocation import KINDS
from app.schemas.requests import ExperimentIn, LandscapeIn, PredictIn, ResourceIn, ShareIn, SimulationIn, TrainIn
from app.services import intelligence, science
from app.services.access import fetch, own, visible
from app.services.ingest import DatasetError

router = APIRouter()
LAND, MODEL, SIM, OPT, LAB = (
    dict(tags=[t]) for t in ("Landscapes", "Models and predictions", "INFERNO ENGINE", "ZENORA OPTIMISE", "INFERNO LAB")
)


# ---- landscapes
@router.get("/landscapes", **LAND)
def landscapes(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [
        science.landscape_summary(r)
        for r in db.scalars(select(Landscape).where(visible(Landscape, user)).order_by(Landscape.created_at))
    ]


@router.get("/landscapes/{id_}", **LAND)
def landscape(id_: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from app.api.data import default_ignition

    row = fetch(db, Landscape, id_, user, "landscape")
    return science.landscape_detail(row) | {"suggested_ignition": default_ignition(row)}


@router.post("/landscapes", status_code=201, **LAND)
def new_landscape(body: LandscapeIn, user: User = Depends(require("simulate")), db: Session = Depends(get_db)):
    try:
        return science.landscape_summary(science.create_landscape(db, body, user))
    except SourceError as exc:
        raise api_error(502, "source_failed", str(exc))


@router.delete("/landscapes/{id_}", status_code=204, **LAND)
def delete_landscape(id_: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(own(fetch(db, Landscape, id_, user, "landscape"), user))
    db.commit()


# ---- models and predictions
@router.get("/models", **MODEL)
def models(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [
        science.model_detail(db, m)
        for m in db.scalars(
            select(ModelVersion).where(visible(ModelVersion, user)).order_by(ModelVersion.created_at.desc())
        )
    ]


@router.post("/models", status_code=201, dependencies=[Depends(compute_slot)], **MODEL)
def train(body: TrainIn, user: User = Depends(require("model.train")), db: Session = Depends(get_db)):
    d = fetch(db, Dataset, body.dataset_id, user, "dataset")
    try:
        m = science.train_model(
            db,
            d,
            user,
            body.name,
            body.model_dump(include={"n_estimators", "max_depth", "min_samples_leaf"}),
            body.seed,
        )
    except (TrainingError, DatasetError) as exc:
        raise api_error(422, "cannot_train", str(exc))
    audit(db, user, "model.trained", m.id)
    db.commit()
    return science.model_detail(db, m)


def _prediction(db, p: Prediction, full=True) -> dict:
    m = db.get(ModelVersion, p.model_id)
    d = {
        "id": p.id,
        "scope": p.scope,
        "landscape_id": p.landscape_id,
        "dataset_id": p.dataset_id,
        "inputs": p.inputs,
        "summary": p.summary,
        "created_at": p.created_at,
        "model": {"id": m.id, "name": m.name, "version": m.version, "data_provenance": m.data_provenance},
    }
    return d | {"result": p.result, "limitations": science.limitations(m)} if full else d


@router.get("/predictions", **MODEL)
def predictions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [
        _prediction(db, p, False)
        for p in db.scalars(
            select(Prediction).where(visible(Prediction, user)).order_by(Prediction.created_at.desc()).limit(50)
        )
    ]


@router.get("/predictions/{id_}", **MODEL)
def prediction(id_: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _prediction(db, fetch(db, Prediction, id_, user, "prediction"))


@router.post("/predictions", status_code=201, dependencies=[Depends(compute_slot)], **MODEL)
def predict(body: PredictIn, user: User = Depends(require("simulate")), db: Session = Depends(get_db)):
    try:
        return _prediction(db, science.run_prediction(db, body, user))
    except DatasetError as exc:
        raise api_error(422, "bad_dataset", str(exc))


# ---- simulation
@router.get("/simulations", **SIM)
def simulations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [
        science.simulation_summary(s)
        for s in db.scalars(
            select(Simulation).where(visible(Simulation, user)).order_by(Simulation.created_at.desc()).limit(100)
        )
    ]


@router.post("/simulations", status_code=201, dependencies=[Depends(compute_slot)], **SIM)
def simulate(body: SimulationIn, user: User = Depends(require("simulate")), db: Session = Depends(get_db)):
    return science.simulation_detail(db, science.run_simulation(db, body, user))


@router.get("/simulations/{id_}", **SIM)
def simulation(id_: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return science.simulation_detail(db, fetch(db, Simulation, id_, user, "simulation"))


@router.post("/simulations/{id_}/verify", dependencies=[Depends(compute_slot)], **SIM)
def verify(id_: str, user: User = Depends(require("simulate")), db: Session = Depends(get_db)):
    """Runs the stored configuration again and checks that every cell matches."""
    import numpy as np

    from app.models.tables import SimulationOutput
    from app.optimisation.allocation import simulate as run
    from app.simulation import landscape as ls
    from app.simulation.engine import ENGINE_VERSION, Engine, Weather

    s = fetch(db, Simulation, id_, user, "simulation")
    c = s.configuration
    p, grid = c.parameters, ls.LandscapeGrid.from_bytes(db.get(Landscape, c.landscape_id).arrays)
    res, _ = run(
        Engine(grid, Weather(**p["weather"]), p["base_probability"]),
        [tuple(i) for i in p["ignitions"]],
        s.seed,
        p["max_steps"],
        c.strategy,
        c.resources,
        science.risk_grid_raw(db, c.prediction_id),
        p["response_delay"],
    )
    old = ls.unpack(db.get(SimulationOutput, s.id).arrays)
    same = all(np.array_equal(old[k], getattr(res, k)) for k in old)
    return {"identical": same, "engine_then": s.engine_version, "engine_now": ENGINE_VERSION, "cells_compared": 64 * 64}


@router.get("/simulations/{id_}/brief", tags=["ZENORA INTELLIGENCE"])
def brief(id_: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return intelligence.brief(db, fetch(db, Simulation, id_, user, "simulation"))


@router.delete("/simulations/{id_}", status_code=204, **SIM)
def delete_simulation(id_: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = own(fetch(db, Simulation, id_, user, "simulation"), user)
    db.delete(s.configuration)
    db.commit()


# ---- resources
def _resource(r: Resource) -> dict:
    return {k: getattr(r, k) for k in ("id", "name", "kind", "row", "col", "capacity", "speed", "available")} | {
        "shared": r.owner_id is None
    }


@router.get("/resources", **OPT)
def resources(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [_resource(r) for r in db.scalars(select(Resource).where(visible(Resource, user)).order_by(Resource.name))]


@router.post("/resources", status_code=201, **OPT)
def add_resource(body: ResourceIn, user: User = Depends(require("simulate")), db: Session = Depends(get_db)):
    if len(db.scalars(select(Resource.id).where(Resource.owner_id == user.id)).all()) >= 30:
        raise api_error(409, "limit", "You can keep up to 30 of your own resources.")
    cap, speed, *_ = KINDS[body.kind]
    r = Resource(
        owner_id=user.id,
        **body.model_dump(exclude={"capacity", "speed"}),
        capacity=body.capacity or cap,
        speed=body.speed or speed,
    )
    db.add(r)
    db.commit()
    return _resource(r)


@router.patch("/resources/{id_}", **OPT)
def edit_resource(id_: str, body: ResourceIn, user: User = Depends(require("simulate")), db: Session = Depends(get_db)):
    r = own(fetch(db, Resource, id_, user, "resource"), user)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(r, k, v)
    db.commit()
    return _resource(r)


@router.delete("/resources/{id_}", status_code=204, **OPT)
def delete_resource(id_: str, user: User = Depends(require("simulate")), db: Session = Depends(get_db)):
    db.delete(own(fetch(db, Resource, id_, user, "resource"), user))
    db.commit()


# ---- experiments
@router.get("/experiments", **LAB)
def experiments(user: User = Depends(require("experiment")), db: Session = Depends(get_db)):
    return [
        science.experiment_summary(e)
        for e in db.scalars(
            select(Experiment).where(visible(Experiment, user)).order_by(Experiment.created_at.desc()).limit(100)
        )
    ]


@router.post("/experiments", status_code=201, dependencies=[Depends(compute_slot)], **LAB)
def run_experiment(body: ExperimentIn, user: User = Depends(require("experiment")), db: Session = Depends(get_db)):
    e = science.run_experiment(db, body, user)
    audit(db, user, "experiment.run", e.id)
    db.commit()
    return experiment(e.id, user, db)


@router.get("/experiments/{id_}", **LAB)
def experiment(id_: str, user: User = Depends(require("experiment")), db: Session = Depends(get_db)):
    e = fetch(db, Experiment, id_, user, "experiment")
    return science.experiment_summary(e) | {"configuration": e.configuration, "results": e.results}


@router.put("/experiments/{id_}/sharing", **LAB)
def share(id_: str, body: ShareIn, user: User = Depends(require("team")), db: Session = Depends(get_db)):
    e = fetch(db, Experiment, id_, user, "experiment")
    if e.user_id != user.id:
        raise api_error(403, "not_owner", "Only the person who ran an experiment can share it.")
    if not user.organisation_id:
        raise api_error(409, "no_organisation", "Join or create an organisation first.")
    e.organisation_id = user.organisation_id if body.shared else None
    db.commit()
    return science.experiment_summary(e)


@router.delete("/experiments/{id_}", status_code=204, **LAB)
def delete_experiment(id_: str, user: User = Depends(require("experiment")), db: Session = Depends(get_db)):
    db.delete(own(fetch(db, Experiment, id_, user, "experiment"), user))
    db.commit()

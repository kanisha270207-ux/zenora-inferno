import csv
import io

import numpy as np
from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import can, current_user, require
from app.database.session import get_db
from app.models.tables import (
    Conversation,
    Dataset,
    Experiment,
    FireRecord,
    Landscape,
    Message,
    ModelVersion,
    Prediction,
    Report,
    Simulation,
    User,
)
from app.schemas.requests import AskIn, ReportIn
from app.services import copilot, reports, science
from app.services.access import fetch, own, visible
from app.simulation import landscape as ls

router = APIRouter()


@router.get("/dashboard", tags=["Dashboard"])
def overview(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Every figure is counted or read from stored records at request time."""
    count = lambda m, *w: db.scalar(select(func.count()).select_from(m).where(visible(m, user), *w))
    datasets = db.scalars(select(Dataset).where(visible(Dataset, user))).all()
    ready = [d for d in datasets if d.status == "ready"]
    fires = db.execute(
        select(
            func.count(FireRecord.id),
            func.sum(FireRecord.size_ha),
            func.min(FireRecord.occurred_on),
            func.max(FireRecord.occurred_on),
        )
        .join(Dataset)
        .where(visible(Dataset, user), Dataset.provenance != "synthetic")
    ).one()
    dates = db.execute(
        select(FireRecord.occurred_on, FireRecord.size_ha)
        .join(Dataset)
        .where(visible(Dataset, user), Dataset.provenance != "synthetic", FireRecord.occurred_on.is_not(None))
    ).all()
    by_year: dict[int, list] = {}
    for d, h in dates:
        e = by_year.setdefault(d.year, [0, 0.0])
        e[0] += 1
        e[1] += h or 0
    sims = db.scalars(
        select(Simulation).where(visible(Simulation, user)).order_by(Simulation.created_at.desc()).limit(6)
    ).all()
    exps = (
        db.scalars(
            select(Experiment).where(visible(Experiment, user)).order_by(Experiment.created_at.desc()).limit(5)
        ).all()
        if can(user, "experiment")
        else []
    )
    models = db.scalars(
        select(ModelVersion).where(visible(ModelVersion, user)).order_by(ModelVersion.created_at.desc()).limit(4)
    ).all()
    preds = db.scalars(
        select(Prediction).where(visible(Prediction, user)).order_by(Prediction.created_at.desc()).limit(1)
    ).all()
    lands = db.scalars(select(Landscape).where(visible(Landscape, user))).all()
    p = preds[0] if preds else None
    return {
        "counts": {
            "datasets": len(datasets),
            "datasets_ready": len(ready),
            "datasets_failed": sum(d.status == "failed" for d in datasets),
            "models": count(ModelVersion),
            "simulations": count(Simulation),
            "experiments": count(Experiment) if can(user, "experiment") else None,
            "predictions": count(Prediction),
            "landscapes": len(lands),
        },
        "simulation_area_ha": ls.GRID**2 * ls.CELL_HA * len(lands),
        "landscapes": [science.landscape_summary(x) for x in lands],
        "recorded_fires": {
            "count": fires[0],
            "area_ha": fires[1],
            "from": fires[2],
            "to": fires[3],
            "by_year": [{"year": y, "count": v[0], "area_ha": round(v[1])} for y, v in sorted(by_year.items())],
        },
        "latest_prediction": {"id": p.id, "scope": p.scope, "summary": p.summary, "created_at": p.created_at}
        if p
        else None,
        "simulations": [science.simulation_summary(s) for s in sims],
        "experiments": [science.experiment_summary(e) for e in exps],
        "models": [
            {
                "id": m.id,
                "name": m.name,
                "version": m.version,
                "data_provenance": m.data_provenance,
                "roc_auc": m.metrics["models"]["Random Forest"]["roc_auc"],
                "created_at": m.created_at,
            }
            for m in models
        ],
    }


@router.get("/login-scene", tags=["Dashboard"])
def login_scene(db: Session = Depends(get_db)):
    """Public. Ignition times of one stored system run, drawn behind the sign-in form. No user data."""
    from app.models.tables import SimulationOutput

    s = db.scalar(select(Simulation).where(Simulation.user_id.is_(None)).order_by(Simulation.created_at).limit(1))
    if not s:
        return None
    land = db.get(Landscape, s.configuration.landscape_id)
    a = ls.unpack(db.get(SimulationOutput, s.id).arrays)
    return {
        "ignited": a["ignited"].tolist(),
        "elevation": ls.LandscapeGrid.from_bytes(land.arrays).elevation.round(0).tolist(),
        "steps": s.metrics["simulated_minutes"] // 10,
        "seed": s.seed,
        "burned_area_ha": s.metrics["burned_area_ha"],
    }


# ---- reports and exports
def _report(r: Report, full=False):
    return {
        "id": r.id,
        "title": r.title,
        "subject": r.subject,
        "subject_id": r.subject_id,
        "created_at": r.created_at,
        "shared_with_team": r.organisation_id is not None,
    } | ({"markdown": r.markdown} if full else {})


@router.get("/reports", tags=["Reports and exports"])
def list_reports(user: User = Depends(require("analytics")), db: Session = Depends(get_db)):
    return [
        _report(r)
        for r in db.scalars(select(Report).where(visible(Report, user)).order_by(Report.created_at.desc()).limit(100))
    ]


@router.post("/reports", status_code=201, tags=["Reports and exports"])
def make_report(body: ReportIn, user: User = Depends(require("analytics")), db: Session = Depends(get_db)):
    model, make = {
        "simulation": (Simulation, reports.simulation),
        "experiment": (Experiment, reports.experiment),
        "model": (ModelVersion, reports.model),
    }[body.subject]
    row = fetch(db, model, body.subject_id, user, body.subject)
    title, text = make(db, row)
    r = Report(
        user_id=user.id,
        title=title[:200],
        subject=body.subject,
        subject_id=row.id,
        markdown=text,
        organisation_id=getattr(row, "organisation_id", None),
    )
    db.add(r)
    db.commit()
    return _report(r, True)


@router.get("/reports/{id_}", tags=["Reports and exports"])
def get_report(id_: str, user: User = Depends(require("analytics")), db: Session = Depends(get_db)):
    return _report(fetch(db, Report, id_, user, "report"), True)


@router.delete("/reports/{id_}", status_code=204, tags=["Reports and exports"])
def delete_report(id_: str, user: User = Depends(require("analytics")), db: Session = Depends(get_db)):
    db.delete(own(fetch(db, Report, id_, user, "report"), user))
    db.commit()


def _csv(rows: list[list], name: str) -> Response:
    buf = io.StringIO()
    w = csv.writer(buf)
    for r in rows:  # a leading =, +, - or @ would run as a formula in a spreadsheet
        w.writerow(["'" + c if isinstance(c, str) and c[:1] in "=+-@\t\r" else c for c in r])
    return Response(
        buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )


@router.get("/exports/experiments/{id_}.csv", tags=["Reports and exports"])
def export_experiment(id_: str, user: User = Depends(require("export")), db: Session = Depends(get_db)):
    e = fetch(db, Experiment, id_, user, "experiment")
    keys = list(e.results["measures"])
    rows = [["scenario", "strategy", "seed", *keys]]
    for s in e.results["scenarios"]:
        rows += [
            [s["name"], s["strategy"], seed, *(s["per_seed"][k][i] for k in keys)]
            for i, seed in enumerate(e.results["seeds"])
        ]
    return _csv(rows, f"experiment_{e.id[:8]}.csv")


@router.get("/exports/simulations/{id_}.csv", tags=["Reports and exports"])
def export_simulation(id_: str, user: User = Depends(require("export")), db: Session = Depends(get_db)):
    from app.models.tables import SimulationOutput

    s = fetch(db, Simulation, id_, user, "simulation")
    a = ls.unpack(db.get(SimulationOutput, s.id).arrays)
    land = db.get(Landscape, s.configuration.landscape_id)
    r, c = np.indices((64, 64))
    lat, lon = ls.cell_to_latlon(land.latitude, land.longitude, r, c)
    rows = [["row", "column", "latitude", "longitude", "ignited_step", "ended_step", "extinguished", "fireline_step"]]
    rows += [
        [
            i,
            j,
            round(float(lat[i, j]), 6),
            round(float(lon[i, j]), 6),
            int(a["ignited"][i, j]),
            int(a["ended"][i, j]),
            int(a["extinguished"][i, j]),
            int(a["fireline"][i, j]),
        ]
        for i in range(64)
        for j in range(64)
    ]
    return _csv(rows, f"simulation_{s.id[:8]}.csv")


# ---- copilot
@router.get("/copilot/status", tags=["ZENORA AI COPILOT"])
def status(user: User = Depends(current_user)):
    s = get_settings()
    return {
        "external": bool(s.anthropic_api_key),
        "engine": s.copilot_model if s.anthropic_api_key else "Built-in answers",
    }


@router.get("/copilot/conversations", tags=["ZENORA AI COPILOT"])
def conversations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [
        {"id": c.id, "title": c.title, "created_at": c.created_at}
        for c in db.scalars(
            select(Conversation)
            .where(Conversation.user_id == user.id)
            .order_by(Conversation.created_at.desc())
            .limit(50)
        )
    ]


def _messages(db, id_):
    return [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "evidence": m.evidence,
            "engine": m.engine,
            "created_at": m.created_at,
        }
        for m in db.scalars(select(Message).where(Message.conversation_id == id_).order_by(Message.id))
    ]


def _conversation(db, id_, user):
    from app.core.security import api_error

    c = db.get(Conversation, id_)
    if not c or c.user_id != user.id:
        raise api_error(404, "not_found", "That conversation was not found.")
    return c


@router.get("/copilot/conversations/{id_}", tags=["ZENORA AI COPILOT"])
def conversation(id_: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _conversation(db, id_, user)
    return {"id": c.id, "title": c.title, "messages": _messages(db, c.id)}


@router.delete("/copilot/conversations/{id_}", status_code=204, tags=["ZENORA AI COPILOT"])
def delete_conversation(id_: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_conversation(db, id_, user))
    db.commit()


@router.post("/copilot/ask", tags=["ZENORA AI COPILOT"])
def ask(body: AskIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = (
        _conversation(db, body.conversation_id, user)
        if body.conversation_id
        else Conversation(user_id=user.id, title=body.question[:80])
    )
    history = (
        [{"role": m["role"], "content": m["content"]} for m in _messages(db, c.id)] if body.conversation_id else []
    )
    a = copilot.answer(
        db, user, body.question, body.model_dump(include={"simulation_id", "experiment_id", "prediction_id"}), history
    )
    db.add(c)
    db.flush()
    db.add(Message(conversation_id=c.id, role="user", content=body.question))
    db.flush()
    db.add(Message(conversation_id=c.id, role="assistant", **a))
    db.commit()
    return {"conversation_id": c.id, "messages": _messages(db, c.id)}

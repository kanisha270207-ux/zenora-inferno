"""Serves the stored results of `python -m app.cli blazewatch`. Nothing is computed on request."""

import pandas as pd
from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, Response

from app.blazewatch.data import FOLDER, table, terrain
from app.blazewatch.run import NAMES, OUT, checkpoints, scenarios
from app.core.security import api_error, current_user, require
from app.models.tables import User

router = APIRouter(prefix="/blazewatch", tags=["BLAZEWATCH"])
INPUTS = {
    "scenario_catalog.csv": "The three scenarios and the first ignition cell",
    "checkpoints.csv": "When each forecast is due",
    "terrain.csv": "Elevation, fuel, moisture and land cover",
    "thermal_packets.csv": "Heat readings from four sources",
    "weather_packets.csv": "Station weather during the fires",
    "weather.csv": "Typical weather for each hour of the day",
    "sensor_sources.csv": "What each sensor is",
    "historical_transitions.csv": "Past cases of fire crossing, or not crossing, between cells",
    "resources.csv": "The six units",
    "calibration_truth.csv": "Answers for CAL01",
}
FILES = ("blind_forecasts.csv", "containment_plan.csv", "evaluation.md")


@router.get("")
def overview(user: User = Depends(current_user)):
    split = dict(zip(table("scenario_catalog").scenario_id, table("scenario_catalog").split))
    ready = [
        dict(id=s, split=split[s], checkpoints=[k for k in checkpoints(s) if (OUT / f"{s}_{k}.json").exists()])
        for s in scenarios()
    ]
    f, summary = OUT / "evaluation_CAL01.csv", []
    if f.exists():
        g = (
            pd.read_csv(f)
            .groupby(["target", "method"], sort=False)[["ap", "log_loss", "brier"]]
            .mean()
            .round(3)
            .reset_index()
        )
        summary = [dict(r, label=NAMES[r["target"]]) for r in g.to_dict("records")]
    t = terrain()
    return dict(
        scenarios=ready,
        evaluation=summary,
        inputs=[
            dict(name=n, about=a, rows=len(table(n[:-4])) if n.endswith(".csv") else None) for n, a in INPUTS.items()
        ],
        files=[x for x in FILES if (OUT / x).exists()],
        terrain=dict(
            burnable=t.burnable.astype(int).tolist(),
            elevation=t.elevation.round().astype(int).tolist(),
            cover=t.cover.tolist(),
            issues=t.issues,
        ),
    )


@router.get("/files/{name}")
def download(name: str, user: User = Depends(require("export"))):
    if name not in FILES or not (OUT / name).exists():
        raise api_error(404, "not_found", "That file has not been produced yet.")
    return FileResponse(OUT / name, filename=name)


@router.get("/inputs/{name}")
def original(name: str, user: User = Depends(current_user)):
    if name not in INPUTS:
        raise api_error(404, "not_found", "That is not one of the source files.")
    return FileResponse(FOLDER / name, filename=name)


@router.get("/{scenario}/{cutoff}")
def checkpoint(scenario: str, cutoff: int, user: User = Depends(current_user)):
    if (
        scenario not in scenarios()
        or cutoff not in checkpoints(scenario)
        or not (OUT / f"{scenario}_{cutoff}.json").exists()
    ):
        raise api_error(
            404,
            "not_found",
            "There is no stored result for that checkpoint. Run python -m app.cli blazewatch on the server.",
        )
    return Response((OUT / f"{scenario}_{cutoff}.json").read_bytes(), media_type="application/json")

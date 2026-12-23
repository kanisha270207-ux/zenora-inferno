"""ZENORA INTELLIGENCE: ties prediction, simulation and allocation together, with the evidence and its limits."""

import numpy as np
from sqlalchemy.orm import Session

from app.ml.training import CATEGORIES
from app.models.tables import Landscape, ModelVersion, Prediction, Simulation
from app.optimisation import allocation as opt
from app.services import science
from app.simulation import landscape as ls
from app.simulation.engine import Engine, Weather


def brief(db: Session, sim: Simulation) -> dict:
    d = science.simulation_detail(db, sim)
    land = db.get(Landscape, sim.configuration.landscape_id)
    grid = ls.LandscapeGrid.from_bytes(land.arrays)
    ignited = np.array(d["arrays"]["ignited"])
    pred = db.get(Prediction, sim.configuration.prediction_id) if sim.configuration.prediction_id else None
    risk = np.array(pred.result["score"]).reshape(64, 64) if pred else None
    cats = np.array(pred.result["category"]).reshape(64, 64) if pred else None
    burned = opt.by_zone(ignited >= 0)
    visits: dict[int, list] = {}
    for a in d["allocations"]:
        visits.setdefault(a["zone"], []).append(a)
    engine = Engine(grid, Weather(**d["parameters"]["weather"]), d["parameters"]["base_probability"])
    spread = opt.by_zone(engine.p.mean(0), np.mean)
    regions = []
    for z in d["zones"]:
        i = z["zone"]
        reached = burned[i] > 0
        if not (z["priority"] and (z["assets"] or reached or i in visits)):
            continue
        reasons = []
        if z["assets"]:
            reasons.append(
                {"source": "Assumption", "text": f"{z['assets']} asset cells, each weighted 10 times an ordinary cell"}
            )
        if risk is not None:
            r, c = (i // 8) * 8, (i % 8) * 8
            box = cats[r : r + 8, c : c + 8]
            reasons.append(
                {
                    "source": "Prediction",
                    "text": f"{int((box >= 2).sum())} of 64 cells scored {CATEGORIES[2]} or {CATEGORIES[3]} ignition risk",
                }
            )
        if spread[i] > np.percentile(spread, 75):
            reasons.append(
                {
                    "source": "Simulation",
                    "text": "Fuel, slope and wind here give faster spread than three quarters of zones",
                }
            )
        if reached:
            reasons.append({"source": "Simulation", "text": f"Fire reached {int(burned[i])} of 64 cells in this run"})
        regions.append(
            {
                **z,
                "burned_cells": int(burned[i]),
                "resources_sent": sorted({a["agent"] for a in visits.get(i, [])}),
                "reasons": reasons,
            }
        )
    regions.sort(key=lambda r: (-r["burned_cells"], -r["value"]))
    m = d["metrics"]
    trade = []
    if m.get("reference_burned_area_ha") is not None:
        trade.append(
            f"{m['resource_hours']:g} resource hours and {m['travel_km']:g} km of travel went with {m['area_avoided_ha']:,.0f} ha less burned than the same fire with no resources."
        )
        if m["priority_coverage"] is not None:
            trade.append(
                f"{m['priority_coverage']:.0%} of the priority zones that fire threatened received a working resource."
            )
        else:
            trade.append("Fire did not threaten a priority zone, so coverage does not apply to this run.")
    if m["asset_cells_burned"]:
        trade.append(f"{m['asset_cells_burned']} of {m['asset_cells']} asset cells burned.")
    missing = []
    if not pred:
        missing.append(
            "No risk map was attached, so priorities use assets and vegetation only. Create one in the AI Prediction Centre and attach it to a run."
        )
    missing += [
        f"{k.replace('_', ' ').capitalize()} is synthetic ({v['source']})."
        for k, v in land.provenance.items()
        if v["kind"] == "synthetic"
    ]
    missing.append("Roads, water sources, crew safety, spotting and changing weather are not modelled.")
    model = db.get(ModelVersion, pred.model_id) if pred else None
    return {
        "simulation": science.simulation_summary(sim),
        "regions": regions[:12],
        "trade_offs": trade,
        "missing": missing,
        "uncertainty": [
            "This is one random run. Use INFERNO LAB to see the spread across many seeds.",
            "Spread probabilities are not calibrated against real fires.",
            *(
                [
                    f"The risk map's trees disagree by {pred.summary['mean_spread']:.2f} on average (10th to 90th percentile), and {pred.summary['outside_training_range']:.0%} of cells fall outside the range the model was trained on."
                ]
                if pred
                else []
            ),
        ],
        "evidence": [
            {"kind": "simulation", "id": sim.id, "label": f"{sim.name}, seed {sim.seed}"},
            *(
                [{"kind": "prediction", "id": pred.id, "label": f"Risk map from {model.name} v{model.version}"}]
                if pred
                else []
            ),
        ],
    }

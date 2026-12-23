"""Application services joining data, model, simulator and optimiser."""

from datetime import date

import numpy as np
import pandas as pd
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import api_error
from app.geospatial import rasters
from app.ml import training
from app.ml.features import LABEL
from app.ml.training import CATEGORIES
from app.models.tables import (
    Allocation,
    Dataset,
    Experiment,
    Landscape,
    ModelVersion,
    Prediction,
    Resource,
    Simulation,
    SimulationConfiguration,
    SimulationOutput,
    User,
    new_id,
)
from app.optimisation import allocation as opt
from app.schemas.requests import ExperimentIn, LandscapeIn, PredictIn, RunSettings, SimulationIn, WeatherIn
from app.services import ingest
from app.services.access import fetch
from app.simulation import landscape as ls
from app.simulation.engine import ENGINE_VERSION, STEP_MINUTES, Engine, Weather, fine_fuel_moisture

uid = lambda user: user.id if user else None


# ---------------------------------------------------------------- landscapes
def create_landscape(db: Session, body: LandscapeIn, user: User | None) -> Landscape:
    grid = ls.generate(body.seed)
    made = {"kind": "synthetic", "source": f"Generated, seed {body.seed}"}
    prov = {k: made for k in ("elevation", "vegetation", "vegetation_density", "assets")}
    if body.source != "synthetic":
        if body.source == "raster":
            ds = fetch(db, Dataset, body.dataset_id, user, "dataset")
            if ds.kind != "raster" or ds.status != "ready":
                raise api_error(422, "not_raster", "Choose a processed elevation GeoTIFF.")
            grid.elevation = rasters.sample(
                str(ingest.resolve(ds.processed_path)), body.latitude, body.longitude
            ).astype(float)
            prov["elevation"] = {"kind": "observed", "source": ds.name}
        else:
            grid.elevation = rasters.sample(
                rasters.copernicus_dem_url(body.latitude, body.longitude), body.latitude, body.longitude
            ).astype(float)
            classes = rasters.sample(
                rasters.worldcover_url(body.latitude, body.longitude),
                body.latitude,
                body.longitude,
                rasters.Resampling.mode,
            )
            grid.vegetation, grid.vegetation_density = rasters.vegetation_from_worldcover(classes)
            prov |= {
                "elevation": {"kind": "observed", "source": "Copernicus DEM GLO-30"},
                "vegetation": {"kind": "observed", "source": "ESA WorldCover 2021, regrouped into six fuel types"},
                "vegetation_density": {"kind": "synthetic", "source": "Typical value for each land-cover class"},
            }
        grid.assets = ls.synthetic_assets(np.random.default_rng(body.seed), grid.vegetation, grid.slope)
    row = Landscape(
        owner_id=uid(user),
        name=body.name,
        latitude=body.latitude,
        longitude=body.longitude,
        provenance=prov,
        seed=body.seed,
        arrays=grid.to_bytes(),
    )
    db.add(row)
    db.commit()
    return row


def landscape_detail(row: Landscape) -> dict:
    g = ls.LandscapeGrid.from_bytes(row.arrays)
    return {
        **landscape_summary(row),
        "elevation": g.elevation.round(0).tolist(),
        "slope": g.slope.round(1).tolist(),
        "vegetation": g.vegetation.tolist(),
        "vegetation_density": g.vegetation_density.round(2).tolist(),
        "assets": g.assets.tolist(),
        "vegetation_names": {str(k): v for k, v in ls.VEG_NAMES.items()},
    }


def landscape_summary(row: Landscape) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "latitude": row.latitude,
        "longitude": row.longitude,
        "bounds": ls.bounds(row.latitude, row.longitude),
        "provenance": row.provenance,
        "seed": row.seed,
        "area_ha": ls.GRID**2 * ls.CELL_HA,
        "shared": row.owner_id is None,
    }


# ---------------------------------------------------------------- models
def train_model(
    db: Session, ds: Dataset, user: User | None, name: str, params: dict | None = None, seed: int = 42
) -> ModelVersion:
    bundle, report = training.train(ingest.load_processed(ds), params, seed)
    id_ = new_id()
    path = get_settings().model_dir / f"{id_}.joblib"
    digest = training.save(bundle, path)
    owner = uid(user)
    last = db.scalar(
        select(func.max(ModelVersion.version)).where(
            ModelVersion.name == name, ModelVersion.owner_id == owner if owner else ModelVersion.owner_id.is_(None)
        )
    )
    row = ModelVersion(
        id=id_,
        owner_id=owner,
        dataset_id=ds.id,
        dataset_sha256=ds.processed_sha256,
        name=name,
        version=(last or 0) + 1,
        algorithm="Random Forest",
        features=bundle["features"],
        params={**training.DEFAULTS, **(params or {}), "seed": seed},
        metrics=report,
        data_provenance=ds.provenance,
        artifact_path=ingest.rel(path),
        artifact_sha256=digest,
    )
    db.add(row)
    db.commit()
    return row


def limitations(m: ModelVersion) -> list[str]:
    s = m.metrics["split"]
    out = [
        f"A score is an estimate from patterns in past data, not a forecast that a fire will happen. {s['test_fires']:,} fires in {s['test_rows']:,} later rows were used to test it."
    ]
    if m.data_provenance == "synthetic":
        out.insert(
            0,
            "Trained on synthetic data. Its metrics show how well the model recovers the rules used to generate that data. They say nothing about real fires.",
        )
    if not any(f in m.features for f in ("temperature", "relative_humidity", "wind_speed")):
        out.append(
            "This model has no weather or vegetation inputs. It learns only from where and when fires were reported before."
        )
    if any(f in m.features for f in ("fires_prev_4w", "seasonal_rate")):
        out.append("Reporting differs between agencies and years, so gaps in the record can look like low risk.")
        out.append(
            "In the unseen-places test, each place still brings its own past fire record. It does not show how the model does where no records exist."
        )
    rf, others = (
        m.metrics["models"]["Random Forest"],
        {k: v for k, v in m.metrics["models"].items() if k != "Random Forest"},
    )
    best = max(others, key=lambda k: others[k]["roc_auc"] or 0)
    gap = (rf["roc_auc"] or 0) - (others[best]["roc_auc"] or 0)
    if gap < 0.02:
        c = m.metrics.get("comparison")
        ci = (
            f", a difference of {c['roc_auc']['gain']:+.3f} with a 95% interval from {c['roc_auc']['low']:+.3f} to {c['roc_auc']['high']:+.3f}"
            if c
            else ""
        )
        out.append(
            f"The Random Forest is {'no better than' if gap <= 0 else 'only slightly better than'} the simpler “{best}” baseline (ROC-AUC {rf['roc_auc']:.3f} against {others[best]['roc_auc']:.3f}{ci})."
        )
    return out


def model_detail(db: Session, m: ModelVersion) -> dict:
    ds = db.get(Dataset, m.dataset_id)
    return {
        "id": m.id,
        "name": m.name,
        "version": m.version,
        "algorithm": m.algorithm,
        "features": m.features,
        "params": m.params,
        "metrics": m.metrics,
        "data_provenance": m.data_provenance,
        "dataset": {"id": ds.id, "name": ds.name},
        "dataset_sha256": m.dataset_sha256,
        "artifact_sha256": m.artifact_sha256,
        "created_at": m.created_at,
        "limitations": limitations(m),
        "scopes": scopes(m),
        "shared": m.owner_id is None,
    }


def scopes(m: ModelVersion) -> list[str]:
    return ["region"] if any(f in training_history() for f in m.features) else ["landscape", "region"]


def training_history():
    from app.ml.features import HISTORY

    return HISTORY


def landscape_rows(row: Landscape, w: WeatherIn, day: date) -> pd.DataFrame:
    g = ls.LandscapeGrid.from_bytes(row.arrays)
    n = ls.GRID**2
    temp = w.temperature - 6.5 * (g.elevation - g.elevation.mean()).ravel() / 1000
    angle = 2 * np.pi * day.timetuple().tm_yday / 365.25
    return pd.DataFrame(
        {
            "temperature": temp,
            "relative_humidity": np.full(n, w.relative_humidity),
            "wind_speed": np.full(n, w.wind_speed),
            "rainfall": np.full(n, w.rainfall),
            "vegetation_density": g.vegetation_density.ravel(),
            "vegetation_type": [ls.VEG_NAMES[int(v)] for v in g.vegetation.ravel()],
            "elevation": g.elevation.ravel(),
            "slope": g.slope.ravel(),
            "fuel_moisture": fine_fuel_moisture(temp, w.relative_humidity, w.rainfall),
            "season_sin": np.sin(angle),
            "season_cos": np.cos(angle),
        }
    )


def run_prediction(db: Session, body: PredictIn, user: User | None) -> Prediction:
    m = fetch(db, ModelVersion, body.model_id, user, "model")
    if body.scope not in scopes(m):
        raise api_error(
            422,
            "wrong_scope",
            "This model needs a record of past fires for each place, which a landscape grid does not have. Use it on a regional dataset.",
        )
    bundle = training.load(ingest.resolve(m.artifact_path), m.artifact_sha256)
    inputs = {"weather": body.weather.model_dump(), "model_sha256": m.artifact_sha256}
    if body.scope == "landscape":
        land = fetch(db, Landscape, body.landscape_id, user, "landscape")
        day = body.on_date or date.today()
        df = landscape_rows(land, body.weather, day)
        inputs |= {"date": str(day), "landscape_id": land.id}
        burnable = (df.vegetation_density > 0).to_numpy()
        place = {}
    else:
        ds = fetch(db, Dataset, body.dataset_id, user, "dataset")
        df = ingest.load_processed(ds)
        if "date" not in df or not {"latitude", "longitude"} <= set(df):
            raise api_error(422, "no_dates", "Regional prediction needs a dataset with dates and coordinates.")
        have = df.date.dropna()
        day = have[have <= body.on_date].max() if body.on_date else have.max()
        if pd.isna(day):
            raise api_error(
                422, "no_rows", f"This dataset has no rows on or before {body.on_date}. It starts on {have.min()}."
            )
        df = df[df.date == day].head(5000).reset_index(drop=True)
        inputs |= {"date": str(day), "dataset_id": ds.id, "dataset_sha256": ds.processed_sha256}
        burnable = np.ones(len(df), bool)
        place = {"latitude": df.latitude.tolist(), "longitude": df.longitude.tolist()}
        if LABEL in df:
            place["recorded"] = df[LABEL].fillna(-1).astype(int).tolist()
    try:
        r = training.predict(bundle, df)
    except KeyError as exc:
        raise api_error(
            422, "missing_feature", f"The model needs a “{exc.args[0]}” column, which this data does not have."
        )
    score, cat = np.where(burnable, r["score"], 0), np.where(burnable, r["category"], 0)
    top = np.argsort(-score, kind="stable")[: max(len(score) // 20, 1)]
    counts = {n: int(((cat == i) & burnable).sum()) for i, n in enumerate(CATEGORIES)}
    summary = {
        "date": inputs["date"],
        "places": int(burnable.sum()),
        "categories": counts,
        "mean_score": round(float(score[burnable].mean()), 5),
        "max_score": round(float(score.max()), 5),
        "mean_spread": round(float((r["high"] - r["low"])[burnable].mean()), 5),
        "outside_training_range": round(float(r["outside_training_range"][burnable].mean()), 4),
        "factors": training.contributions(bundle, df.iloc[top]),
        "factors_scope": "The highest-scoring 5% of places",
        "category_rates": m.metrics["categories"],
    }
    rd = lambda a: np.round(a, 4).tolist()
    result = {
        "score": rd(score),
        "low": rd(np.where(burnable, r["low"], 0)),
        "high": rd(np.where(burnable, r["high"], 0)),
        "category": cat.tolist(),
        **place,
    }
    row = Prediction(
        user_id=uid(user),
        model_id=m.id,
        scope=body.scope,
        landscape_id=body.landscape_id if body.scope == "landscape" else None,
        dataset_id=body.dataset_id if body.scope == "region" else None,
        inputs=inputs,
        summary=summary,
        result=result,
    )
    db.add(row)
    db.commit()
    return row


# ---------------------------------------------------------------- simulation
def fleet(db: Session, user: User | None, ids: list[str] | None) -> list[dict]:
    q = select(Resource).where(or_(Resource.owner_id.is_(None), Resource.owner_id == uid(user)))
    q = q.where(Resource.id.in_(ids)) if ids is not None else q.where(Resource.available)
    rows = db.scalars(q.order_by(Resource.owner_id, Resource.name, Resource.id)).all()
    if ids is not None and len(rows) != len(set(ids)):
        raise api_error(404, "not_found", "One of the chosen resources was not found.")
    return [
        dict(
            name=r.name,
            kind=r.kind,
            row=float(r.row),
            col=float(r.col),
            capacity=r.capacity,
            speed=r.speed,
            available=r.available,
        )
        for r in rows
    ]


def risk_grid(db: Session, prediction_id: str | None, landscape_id: str, user) -> np.ndarray | None:
    if not prediction_id:
        return None
    p = fetch(db, Prediction, prediction_id, user, "prediction")
    if p.landscape_id != landscape_id:
        raise api_error(422, "wrong_landscape", "That risk map was made for a different landscape.")
    s = np.array(p.result["score"]).reshape(ls.GRID, ls.GRID)
    return s / s.max() if s.max() > 0 else s


def _agents_for(db, user, run: RunSettings) -> list[dict]:
    if run.strategy == "none":
        return []
    agents = fleet(db, user, run.resource_ids)
    if not any(a["available"] for a in agents):
        raise api_error(422, "no_resources", "This strategy needs at least one available resource.")
    return agents


def run_simulation(db: Session, body: SimulationIn, user: User | None) -> Simulation:
    land = fetch(db, Landscape, body.landscape_id, user, "landscape")
    grid = ls.LandscapeGrid.from_bytes(land.arrays)
    risk = risk_grid(db, body.prediction_id, land.id, user)
    agents = _agents_for(db, user, body)
    try:
        engine = Engine(grid, Weather(**body.weather.model_dump()), body.base_probability)
        res, ctl = opt.simulate(
            engine, body.ignitions, body.seed, body.max_steps, body.strategy, agents, risk, body.response_delay
        )
    except ValueError as exc:
        raise api_error(422, "invalid_simulation", str(exc))
    reference = engine.run(body.ignitions, body.seed, body.max_steps) if ctl else None  # same seed, no resources
    m = opt.metrics(res, ctl, grid, reference.burned_area_ha if reference else None)
    if reference:
        m["reference_burned_area_ha"] = reference.burned_area_ha
    params = body.model_dump(include={"weather", "ignitions", "max_steps", "base_probability", "response_delay"})
    cfg = SimulationConfiguration(
        landscape_id=land.id,
        parameters=params,
        strategy=body.strategy,
        resources=agents,
        prediction_id=body.prediction_id,
    )
    db.add(cfg)
    db.flush()
    sim = Simulation(
        user_id=uid(user),
        configuration_id=cfg.id,
        name=body.name,
        seed=body.seed,
        engine_version=ENGINE_VERSION,
        metrics=m,
    )
    db.add(sim)
    db.flush()
    series = {
        "burning": res.burning_series,
        "burned": res.burned_series,
        "working": ctl.working_series if ctl else [0] * len(res.burning_series),
    }
    if reference:
        series["reference_burned"] = reference.burned_series
    db.add(
        SimulationOutput(
            simulation_id=sim.id,
            series=series,
            agent_tracks=ctl.tracks if ctl else [],
            arrays=ls.pack(
                dict(ignited=res.ignited, ended=res.ended, extinguished=res.extinguished, fireline=res.fireline)
            ),
        )
    )
    if ctl:
        db.add_all(
            Allocation(simulation_id=sim.id, step=d["step"], agent=d["agent"], zone=d["zone"], explanation=d)
            for d in ctl.decisions
        )
    db.commit()
    db.refresh(sim)
    return sim


def simulation_summary(s: Simulation) -> dict:
    c = s.configuration
    return {
        "id": s.id,
        "name": s.name,
        "shared": s.user_id is None,
        "seed": s.seed,
        "engine_version": s.engine_version,
        "strategy": c.strategy,
        "landscape_id": c.landscape_id,
        "parameters": c.parameters,
        "resources": c.resources,
        "prediction_id": c.prediction_id,
        "metrics": s.metrics,
        "created_at": s.created_at,
    }


def simulation_detail(db: Session, s: Simulation) -> dict:
    out = db.get(SimulationOutput, s.id)
    land = db.get(Landscape, s.configuration.landscape_id)
    grid = ls.LandscapeGrid.from_bytes(land.arrays)
    value = opt.cell_value(grid, risk_grid_raw(db, s.configuration.prediction_id))
    zones = opt.by_zone(value)
    top = opt.priority_zones(value)
    decisions = db.scalars(select(Allocation).where(Allocation.simulation_id == s.id).order_by(Allocation.id)).all()
    return {
        **simulation_summary(s),
        "step_minutes": STEP_MINUTES,
        "series": out.series,
        "agent_tracks": out.agent_tracks,
        "arrays": {k: v.tolist() for k, v in ls.unpack(out.arrays).items()},
        "allocations": [d.explanation for d in decisions],
        "zones": [
            {
                "zone": z,
                "label": opt.zone_label(z),
                "value": round(float(zones[z]), 1),
                "priority": z in top,
                "assets": int(opt.by_zone(grid.assets)[z]),
            }
            for z in range(len(zones))
        ],
    }


def risk_grid_raw(db, prediction_id):
    p = db.get(Prediction, prediction_id) if prediction_id else None
    if not p:
        return None
    s = np.array(p.result["score"]).reshape(ls.GRID, ls.GRID)
    return s / s.max() if s.max() > 0 else s


# ---------------------------------------------------------------- experiments
COMPARED = {
    "burned_area_ha": ("Burned area", "ha", -1),
    "containment_minutes": ("Time until nothing is burning", "min", -1),
    "asset_cells_burned": ("Asset cells burned", "cells", -1),
    "priority_coverage": ("Priority-region coverage", "share", 1),
    "resource_hours": ("Resource hours", "h", -1),
    "travel_km": ("Distance travelled", "km", -1),
    "resource_utilisation": ("Resource utilisation", "share", 1),
}


def paired(a: np.ndarray, b: np.ndarray, seed: int) -> dict | None:
    """Mean of b - a over matched seeds with a 95% bootstrap interval."""
    ok = ~(np.isnan(a) | np.isnan(b))
    d = (b - a)[ok]
    if len(d) < 5:
        return None
    boot = np.random.default_rng(seed).choice(d, (4000, len(d))).mean(1)
    lo, hi = np.quantile(boot, [0.025, 0.975])
    return {
        "mean": round(float(d.mean()), 3),
        "low": round(float(lo), 3),
        "high": round(float(hi), 3),
        "pairs": int(len(d)),
        "clear": bool(lo > 0 or hi < 0),
        "lower_in": int((d < 0).sum()),
        "higher_in": int((d > 0).sum()),
    }


def changed(a: dict, b: dict) -> list[str]:
    out = [
        f"{k.replace('_', ' ')} {a['weather'][k]:g} to {b['weather'][k]:g}"
        for k in a["weather"]
        if a["weather"][k] != b["weather"][k]
    ]
    if a["strategy"] != b["strategy"]:
        out.append(f"strategy {STRATEGY_NAMES[a['strategy']]} to {STRATEGY_NAMES[b['strategy']]}")
    if "none" not in (a["strategy"], b["strategy"]):
        if a["response_delay"] != b["response_delay"]:
            out.append(
                f"dispatch delay {a['response_delay'] * STEP_MINUTES} to {b['response_delay'] * STEP_MINUTES} min"
            )
        if a["resources"] != b["resources"]:
            out.append("the set of resources")
    return out


STRATEGY_NAMES = {
    "none": "No resources",
    "baseline": "Baseline (nearest fire)",
    "risk_priority": "Risk priority",
    "constraint_aware": "Constraint-aware",
}


def explain_difference(base: dict, s: dict) -> str:
    c, d = s["changed"], s["difference"].get("burned_area_ha")
    if not c:
        return (
            f"“{s['name']}” has the same settings as “{base['name']}”, so with matched seeds it gives the same results."
        )
    text = f"Changing {'; '.join(c)} "
    if d is None:
        return text + "could not be compared."
    if d["clear"]:
        text += f"{'reduced' if d['mean'] < 0 else 'increased'} burned area by {abs(d['mean']):,.0f} ha on average (95% interval {min(abs(d['low']), abs(d['high'])):,.0f} to {max(abs(d['low']), abs(d['high'])):,.0f} ha, {d['pairs']} matched pairs)."
    else:
        text += f"made no clear difference to burned area: {d['mean']:+,.0f} ha on average, with a 95% interval from {d['low']:+,.0f} to {d['high']:+,.0f} ha that includes zero."
    if len(c) > 1:
        text += " More than one setting changed, so the effect cannot be credited to any single one."
    return text


def run_experiment(db: Session, body: ExperimentIn, user: User | None) -> Experiment:
    land = fetch(db, Landscape, body.landscape_id, user, "landscape")
    grid = ls.LandscapeGrid.from_bytes(land.arrays)
    risk = risk_grid(db, body.prediction_id, land.id, user)
    seeds = list(range(body.first_seed, body.first_seed + body.runs))
    scenarios, configs = [], []
    for sc in body.scenarios:
        agents = _agents_for(db, user, sc)
        cfg = {**sc.model_dump(exclude={"resource_ids"}), "resources": agents}
        try:
            engine = Engine(grid, Weather(**sc.weather.model_dump()), body.base_probability)
            runs, prob = [], np.zeros((ls.GRID, ls.GRID))
            for seed in seeds:
                res, ctl = opt.simulate(
                    engine, body.ignitions, seed, body.max_steps, sc.strategy, agents, risk, sc.response_delay
                )
                runs.append(opt.metrics(res, ctl, grid))
                prob += res.ignited >= 0
        except ValueError as exc:
            raise api_error(422, "invalid_scenario", f"{sc.name}: {exc}")
        per = {k: [r[k] for r in runs] for k in COMPARED}
        stats = {}
        for k, v in per.items():
            a = np.array([np.nan if x is None else x for x in v], float)
            a = a[~np.isnan(a)]
            stats[k] = (
                {
                    "mean": round(float(a.mean()), 3),
                    "sd": round(float(a.std(ddof=1)), 3) if len(a) > 1 else 0.0,
                    "min": round(float(a.min()), 3),
                    "max": round(float(a.max()), 3),
                    "runs": int(len(a)),
                }
                if len(a)
                else None
            )
        scenarios.append(
            {
                "name": sc.name,
                "strategy": sc.strategy,
                "stats": stats,
                "per_seed": per,
                "contained_runs": sum(r["contained"] for r in runs),
                "burn_probability": (prob / len(seeds)).round(3).tolist(),
            }
        )
        configs.append(cfg)
    base = scenarios[0]
    f = lambda s, k: np.array([np.nan if x is None else x for x in s["per_seed"][k]], float)
    for s, c in zip(scenarios, configs):
        s["changed"] = changed(configs[0], c)
        s["difference"] = {} if s is base else {k: paired(f(base, k), f(s, k), body.first_seed) for k in COMPARED}
        s["explanation"] = (
            "The baseline every other scenario is compared with." if s is base else explain_difference(base, s)
        )
    row = Experiment(
        user_id=uid(user),
        landscape_id=land.id,
        name=body.name,
        notes=body.notes,
        engine_version=ENGINE_VERSION,
        configuration={**body.model_dump(exclude={"scenarios", "name", "notes"}), "scenarios": configs},
        results={
            "seeds": seeds,
            "scenarios": scenarios,
            "measures": {
                k: {"label": a, "unit": b, "better": "lower" if c < 0 else "higher"}
                for k, (a, b, c) in COMPARED.items()
            },
            "method": "Every scenario used the same landscape, ignitions and seeds. Runs that share a seed share every random draw, so a paired difference reflects the change in settings. Intervals are 95% bootstrap intervals over seeds. They cover random variation inside this simulator, not the gap between the simulator and real fires.",
        },
    )
    db.add(row)
    db.commit()
    return row


def experiment_summary(e: Experiment) -> dict:
    return {
        "id": e.id,
        "name": e.name,
        "notes": e.notes,
        "landscape_id": e.landscape_id,
        "engine_version": e.engine_version,
        "created_at": e.created_at,
        "user_id": e.user_id,
        "shared_with_team": e.organisation_id is not None,
        "runs": len(e.results["seeds"]),
        "seeds": [e.results["seeds"][0], e.results["seeds"][-1]],
        "scenarios": [
            {
                "name": s["name"],
                "strategy": s["strategy"],
                "burned_area_ha": s["stats"]["burned_area_ha"],
                "explanation": s["explanation"],
            }
            for s in e.results["scenarios"]
        ],
    }

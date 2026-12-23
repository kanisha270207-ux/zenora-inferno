"""Markdown reports built only from stored results."""

from sqlalchemy.orm import Session

from app.models.tables import Dataset, Experiment, Landscape, ModelVersion, Simulation
from app.services import science

FOOT = (
    "\n\n---\n\nZENORA INFERNO, engine {v}. Simulated results from an uncalibrated educational model. "
    "Not a fire forecast, and not for operational use.\n"
)
num = lambda v, d=1: "not applicable" if v is None else f"{v:,.{d}f}"


def _place(land: Landscape) -> str:
    rows = "\n".join(f"| {k.replace('_', ' ')} | {v['kind']} | {v['source']} |" for k, v in land.provenance.items())
    return f"**Landscape:** {land.name} ({land.latitude:.3f}, {land.longitude:.3f}), 64 × 64 cells of 100 m\n\n| Layer | Kind | Source |\n|---|---|---|\n{rows}\n"


def _weather(w):
    return f"{w['temperature']:g} °C, {w['relative_humidity']:g}% humidity, wind {w['wind_speed']:g} km/h from {w['wind_direction']:g}°, {w['rainfall']:g} mm rain"


def simulation(db: Session, s: Simulation) -> tuple[str, str]:
    d, m = science.simulation_summary(s), s.metrics
    land = db.get(Landscape, s.configuration.landscape_id)
    rows = [
        ("Burned area", f"{num(m['burned_area_ha'], 0)} ha"),
        (
            "Nothing burning after",
            f"{m['containment_minutes']} min" if m["contained"] else f"still burning at {m['simulated_minutes']} min",
        ),
        ("Asset cells burned", f"{m['asset_cells_burned']} of {m['asset_cells']}"),
    ]
    if d["strategy"] != "none":
        rows += [
            ("Burned area, same seed, no resources", f"{num(m['reference_burned_area_ha'], 0)} ha"),
            ("Resources used", f"{m['resources_used']} of {m['resources_available']}"),
            (
                "Priority-region coverage",
                "not applicable" if m["priority_coverage"] is None else f"{m['priority_coverage']:.0%}",
            ),
            ("Resource utilisation", f"{m['resource_utilisation'] or 0:.0%}"),
            ("Distance travelled", f"{num(m['travel_km'])} km"),
        ]
    p = d["parameters"]
    text = f"# Simulation report: {s.name}\n\n{_place(land)}\n## Settings\n\n- Weather: {_weather(p['weather'])}\n- Ignition cells (row, column): {', '.join(str(tuple(i)) for i in p['ignitions'])}\n- Strategy: {science.STRATEGY_NAMES[d['strategy']]}\n- Dispatch delay: {p['response_delay'] * 10} min\n- Base probability: {p['base_probability']}\n- Random seed: {s.seed}\n\n## Results\n\n| Measure | Value |\n|---|---|\n"
    text += (
        "\n".join(f"| {a} | {b} |" for a, b in rows)
        + "\n\nThis is a single random run. Repeat it over many seeds in INFERNO LAB before comparing strategies."
        + FOOT.format(v=s.engine_version)
    )
    return f"Simulation: {s.name}", text


def experiment(db: Session, e: Experiment) -> tuple[str, str]:
    r, c = e.results, e.configuration
    land = db.get(Landscape, e.landscape_id)
    sc = r["scenarios"]
    text = f"# Experiment report: {e.name}\n\n{e.notes}\n\n{_place(land)}\n## Method\n\n{r['method']}\n\n- Seeds: {r['seeds'][0]} to {r['seeds'][-1]} ({len(r['seeds'])} runs per scenario)\n- Ignition cells: {', '.join(str(tuple(i)) for i in c['ignitions'])}\n- Longest run: {c['max_steps'] * 10} min\n- Base probability: {c['base_probability']}\n\n## Scenarios\n\n| Scenario | Strategy | Weather | Dispatch delay |\n|---|---|---|---|\n"
    text += "\n".join(
        f"| {x['name']} | {science.STRATEGY_NAMES[x['strategy']]} | {_weather(x['weather'])} | {x['response_delay'] * 10} min |"
        for x in c["scenarios"]
    )
    text += (
        "\n\n## Results\n\nMean ± standard deviation over seeds.\n\n| Measure | "
        + " | ".join(s["name"] for s in sc)
        + " |\n|---|"
        + "---|" * len(sc)
        + "\n"
    )
    for k, meta in r["measures"].items():
        text += (
            f"| {meta['label']} ({meta['unit']}) | "
            + " | ".join(
                f"{num(s['stats'][k]['mean'], 2 if meta['unit'] == 'share' else 1)} ± {num(s['stats'][k]['sd'], 2 if meta['unit'] == 'share' else 1)}"
                if s["stats"][k]
                else "not applicable"
                for s in sc
            )
            + " |\n"
        )
    text += (
        "| Runs that went out | "
        + " | ".join(f"{s['contained_runs']} of {len(r['seeds'])}" for s in sc)
        + " |\n\n## What changed\n\n"
    )
    text += "\n".join(f"- **{s['name']}.** {s['explanation']}" for s in sc[1:]) + FOOT.format(v=e.engine_version)
    return f"Experiment: {e.name}", text


def model(db: Session, m: ModelVersion) -> tuple[str, str]:
    r, ds = m.metrics, db.get(Dataset, m.dataset_id)
    s = r["split"]
    text = f"# Model evaluation: {m.name} v{m.version}\n\n**Data:** {ds.name} ({m.data_provenance})\n\n**Checksum of training data:** `{m.dataset_sha256[:16]}…`\n\n## Test design\n\n{s['method']}. Trained on {s['train_rows']:,} rows ({s['train_fires']:,} fires); tested on {s['test_rows']:,} rows from {s['test_from']} on ({s['test_fires']:,} fires). The decision threshold and risk bands were set on data from {s['threshold_period_from']} to the start of the test period.\n\n## Results on later dates\n\n| Model | ROC-AUC | PR-AUC | Precision | Recall | F1 | Brier |\n|---|---|---|---|---|---|---|\n"
    text += "\n".join(
        f"| {k} | {num(v['roc_auc'], 3)} | {num(v['pr_auc'], 3)} | {v['precision']:.3f} | {v['recall']:.3f} | {v['f1']:.3f} | {v['brier']:.4f} |"
        for k, v in r["models"].items()
    )
    if x := r.get("comparison"):
        text += f"\n\n**Random Forest against “{x['baseline']}”:** ROC-AUC {x['roc_auc']['gain']:+.3f} (95% interval {x['roc_auc']['low']:+.3f} to {x['roc_auc']['high']:+.3f}), PR-AUC {x['pr_auc']['gain']:+.3f} ({x['pr_auc']['low']:+.3f} to {x['pr_auc']['high']:+.3f}). Intervals resample whole dates."
    c = r["models"]["Random Forest"]["confusion"]
    text += f"\n\n### Random Forest confusion matrix\n\n| | Predicted no fire | Predicted fire |\n|---|---|---|\n| No fire | {c['tn']:,} | {c['fp']:,} |\n| Fire | {c['fn']:,} | {c['tp']:,} |\n"
    if r["geographic"]:
        text += f"\n### Unseen places\n\nROC-AUC {r['geographic']['roc_auc']:.3f}, PR-AUC {r['geographic']['pr_auc']:.3f} ({r['geographic']['method']}).\n"
    text += "\n## Risk bands\n\n| Band | Test rows | Share with a recorded fire |\n|---|---|---|\n" + "\n".join(
        f"| {b['name']} | {b['rows']:,} | {'n/a' if b['observed_rate'] is None else format(b['observed_rate'], '.2%')} |"
        for b in r["categories"]
    )
    text += (
        "\n\n## Feature importance\n\nDrop in ROC-AUC when a feature is shuffled in the test period.\n\n| Feature | Mean | SD |\n|---|---|---|\n"
        + "\n".join(f"| {i['label']} | {i['mean']:.4f} | {i['sd']:.4f} |" for i in r["importance"])
    )
    text += "\n\n## Limitations\n\n" + "\n".join(f"- {x}" for x in science.limitations(m)) + "\n"
    return f"Model: {m.name} v{m.version}", text

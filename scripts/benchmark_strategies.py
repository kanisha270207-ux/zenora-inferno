"""Baseline against optimised allocation on landscapes the optimiser was not tuned on.

Run from the project root:  python scripts/benchmark_strategies.py
Writes reports/strategy_benchmark.md and .csv. The landscape is the unit of analysis: seeds and weather are averaged
within each landscape first, because runs on the same terrain are not independent evidence.
Development used landscapes 7, 11, 21, 42 and 100-111. Landscapes 1000-1039 and 2000-2039 were seen in trial runs while the wind response was being corrected,
so the test uses 3000-3039.
"""

import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.cli import FLEET  # noqa: E402
from app.optimisation.allocation import KINDS, STRATEGIES, metrics, simulate  # noqa: E402
from app.simulation.engine import ENGINE_VERSION, Engine, Weather  # noqa: E402
from app.simulation.landscape import generate  # noqa: E402

LANDS, SEEDS, STEPS = range(3000, 3040), range(6), 72
WEATHER = {
    "Warm, moderate wind": Weather(),
    "Hot, dry, strong wind": Weather(38, 12, 35, 45),
    "Mild, humid, light wind": Weather(24, 55, 8, 200),
}
MEASURES = [
    ("burned_area_ha", "Burned area (ha)", 1),
    ("containment_minutes", "Time until out (min)", 0),
    ("asset_cells_burned", "Asset cells burned", 2),
    ("priority_coverage", "Priority-region coverage", 2),
    ("resource_utilisation", "Resource utilisation", 2),
    ("resource_hours", "Resource hours", 2),
    ("travel_km", "Travel (km)", 1),
]
NAMES = {
    "none": "No resources",
    "baseline": "Baseline",
    "risk_priority": "Risk priority",
    "constraint_aware": "Constraint-aware",
}
agents = [
    dict(name=n, kind=k, row=float(r), col=float(c), capacity=KINDS[k][0], speed=KINDS[k][1]) for n, k, r, c in FLEET
]


def main():
    rows = []
    for ls in LANDS:
        land = generate(ls)
        for wname, w in WEATHER.items():
            engine = Engine(land, w)
            ok = np.argwhere(engine.burnable & (land.vegetation != 4) & (land.assets == 0))
            ign = [tuple(int(v) for v in ok[np.argmin(np.hypot(*(ok - 30).T))])]
            for s in STRATEGIES:
                for seed in SEEDS:
                    res, ctl = simulate(engine, ign, seed, STEPS, s, agents)
                    rows.append(
                        dict(
                            landscape=ls,
                            weather=wname,
                            strategy=s,
                            seed=seed,
                            **{k: metrics(res, ctl, land)[k] for k, *_ in MEASURES},
                            contained=res.out_at is not None,
                        )
                    )
    out = ROOT / "reports"
    out.mkdir(exist_ok=True)
    with open(out / "strategy_benchmark.csv", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    def per_land(s, k, weather=None):
        v = {}
        for r in rows:
            if r["strategy"] == s and r[k] is not None and weather in (None, r["weather"]):
                v.setdefault(r["landscape"], []).append(r[k])
        return np.array([np.mean(v[x]) if x in v else np.nan for x in LANDS])

    def diff(a, b, k):
        d = per_land(b, k) - per_land(a, k)
        d = d[~np.isnan(d)]
        boot = np.random.default_rng(0).choice(d, (10_000, len(d))).mean(1)
        return d.mean(), *np.quantile(boot, [0.025, 0.975]), int((d < 0).sum()), len(d)

    contained = {s: np.mean([r["contained"] for r in rows if r["strategy"] == s]) for s in STRATEGIES}
    t = (
        f"# Baseline against optimised allocation\n\nZENORA INFERNO, engine {ENGINE_VERSION}. Every figure below comes from `scripts/benchmark_strategies.py`.\n\n## Method\n\n- {len(LANDS)} synthetic landscapes (seeds {LANDS[0]} to {LANDS[-1]}) that were not used while building the optimiser or the simulator\n- {len(WEATHER)} weather settings and {len(SEEDS)} random seeds on each, {len(rows):,} runs in total\n- The same six resources, ignition, 90-minute dispatch delay and random draws for every strategy\n- Averages are taken within each landscape first; intervals are 95% bootstrap intervals over landscapes\n\n## Results\n\n| Measure | "
        + " | ".join(NAMES[s] for s in STRATEGIES)
        + " |\n|---|"
        + "---:|" * len(STRATEGIES)
        + "\n"
    )
    for k, label, d in MEASURES:
        cell = lambda s: (
            lambda a: (
                "–"
                if np.isnan(a).all() or (s == "none" and k not in ("burned_area_ha", "asset_cells_burned"))
                else f"{np.nanmean(a):,.{d}f}"
            )
        )(per_land(s, k))
        t += f"| {label} | " + " | ".join(cell(s) for s in STRATEGIES) + " |\n"
    t += "| Fires that went out within 12 h | " + " | ".join(f"{contained[s]:.0%}" for s in STRATEGIES) + " |\n"
    t += "\n## Paired differences\n\nNegative means the second strategy is lower.\n\n| Comparison | Measure | Mean difference | 95% interval | Landscapes where lower |\n|---|---|---:|---:|---:|\n"
    verdict = {}
    for a, b in (
        ("baseline", "constraint_aware"),
        ("baseline", "risk_priority"),
        ("risk_priority", "constraint_aware"),
    ):
        for k, label, _ in (MEASURES[0], MEASURES[2], MEASURES[6]):
            m, lo, hi, n, N = diff(a, b, k)
            verdict[a, b, k] = (m, lo, hi)
            t += f"| {NAMES[a]} to {NAMES[b]} | {label} | {m:+.2f} | {lo:+.2f} to {hi:+.2f} | {n} of {N} |\n"
    t += (
        "\n## Burned area by weather (ha)\n\n| Weather | "
        + " | ".join(NAMES[s] for s in STRATEGIES)
        + " |\n|---|"
        + "---:|" * len(STRATEGIES)
        + "\n"
    )
    for wn in WEATHER:
        t += (
            f"| {wn} | "
            + " | ".join(f"{np.nanmean(per_land(s, 'burned_area_ha', wn)):,.1f}" for s in STRATEGIES)
            + " |\n"
        )

    def say(a, b, k, what, unit):
        m, lo, hi = verdict[a, b, k]
        base = np.nanmean(per_land(a, k))
        if lo <= 0 <= hi:
            return f"- **{NAMES[b]} against {NAMES[a]}, {what}:** no clear difference ({m:+.2f} {unit}, interval {lo:+.2f} to {hi:+.2f})."
        return f"- **{NAMES[b]} against {NAMES[a]}, {what}:** {abs(m):.1f} {unit} {'less' if m < 0 else 'more'} ({abs(m) / base:.0%}), interval {lo:+.2f} to {hi:+.2f}."

    t += "\n## Reading\n\n" + "\n".join(
        [
            say("baseline", "constraint_aware", "burned_area_ha", "burned area", "ha"),
            say("baseline", "constraint_aware", "travel_km", "travel", "km"),
            say("risk_priority", "constraint_aware", "burned_area_ha", "burned area", "ha"),
            say("risk_priority", "constraint_aware", "travel_km", "travel", "km"),
        ]
    )
    t += "\n\n## Limits\n\n- Synthetic landscapes and an uncalibrated simulator. These differences describe the simulator, not real incidents.\n- One fleet, one starting layout and one ignition per landscape. Other set-ups can rank the strategies differently.\n- Constraint-aware is exactly optimal only for its one-step surrogate objective. It is not proven to give the smallest burned area.\n"
    (out / "strategy_benchmark.md").write_text(t)
    print(t)


if __name__ == "__main__":
    main()

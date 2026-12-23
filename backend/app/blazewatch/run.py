"""One offline command for the whole dispatch:  python -m app.cli blazewatch

Writes to reports/blazewatch: forecasts for every cell and checkpoint, containment plans, an evaluation on CAL01 and the
files Blazewatch page reads. CAL01's labels are used only to score, never as input to the reconstruction.
"""

import json
import time

import numpy as np
import pandas as pd

from app.blazewatch import inference as I
from app.blazewatch.containment import STRATEGIES, Futures, decide, long_rates, score, units
from app.blazewatch.data import CELLS, SOURCES, cell_id, cell_index, table, terrain, thermal, wind
from app.core.config import ROOT

OUT = ROOT / "reports" / "blazewatch"
TARGETS = ["burning_now", "affected_now", "new_affected_3", "new_affected_6"]
NAMES = {
    "burning_now": "Burning now",
    "affected_now": "Affected so far",
    "new_affected_3": "Newly affected in 30 min",
    "new_affected_6": "Newly affected in 60 min",
}
FULL = dict(chains=12, sweeps=16, settle=80, keep=40, thin=3, runs=12)
QUICK = dict(chains=4, sweeps=8, settle=40, keep=25, thin=2, runs=10)


def checkpoints(scenario: str) -> list[int]:
    c = table("checkpoints")
    return sorted(c[c.scenario_id == scenario].cutoff_step.tolist())


def scenarios() -> list[str]:
    return table("scenario_catalog").scenario_id.tolist()


def tidy(prob: dict) -> dict[str, np.ndarray]:
    """Sampling cannot prove a chance is exactly 0 or 1, so burnable cells stay within 0.1% and 99.9%."""
    burn = terrain().burnable
    p = {k: np.where(burn, np.clip(prob[k], 0.001, 0.999), 0.0) for k in TARGETS}
    p["affected_now"] = np.maximum(p["affected_now"], p["burning_now"])
    p["new_affected_6"] = np.maximum(p["new_affected_6"], p["new_affected_3"])
    return p


def truth(scenario: str, k: int) -> dict[str, np.ndarray] | None:
    t = table("calibration_truth")
    t = t[(t.scenario_id == scenario) & (t.cutoff_step == k)]
    if t.empty:
        return None
    order = np.argsort(cell_index(t.cell_id))
    return {c: t[c].to_numpy()[order] for c in TARGETS}


def measures(y: np.ndarray, p: np.ndarray) -> dict:
    from sklearn.metrics import average_precision_score, brier_score_loss, log_loss

    m = terrain().burnable
    y, p = y[m].astype(int), np.clip(p[m], 0.001, 0.999)
    return dict(
        ap=round(float(average_precision_score(y, p)), 4),
        brier=round(float(brier_score_loss(y, p)), 5),
        log_loss=round(float(log_loss(y, p)), 5),
        actual=int(y.sum()),
        expected=round(float(p.sum()), 1),
    )


# ---- baselines
def _law_from(burning, affected, scenario, k, runs=200):
    """The same spread law, started from a fixed guess of the current state."""
    rng = np.random.default_rng([5, k])
    T = np.where(affected, k - 60, 10**6)[None].repeat(runs, 0)
    D = np.full(T.shape, 5)
    q = rng.integers(0, 6, (runs, int(burning.sum())))
    T[:, burning], D[:, burning] = k - q, np.maximum(rng.integers(I.DMIN, I.DMAX + 1, q.shape), q + 1)
    f = Futures(T, D, long_rates(scenario, k), k, runs, [6, k])
    return {
        "burning_now": burning.astype(float),
        "affected_now": affected.astype(float),
        "new_affected_3": (f.when <= k + 3).mean(0),
        "new_affected_6": (f.when <= k + 6).mean(0),
    }


def latest_reading(scenario, k):
    """Believe the newest valid reading of each cell: hot means burning, ever hot means affected."""
    o = thermal(scenario, k)
    hot, ever = np.zeros(CELLS, bool), np.zeros(CELLS, bool)
    order = np.argsort(o.step, kind="stable")
    hot[o.cell[order]] = (o.value[order] > 0.5) & (o.step[order] > k - 6)
    ever[o.cell[o.value > 0.5]] = True
    b = terrain().burnable
    return _law_from(hot & b, (ever | hot) & b, scenario, k)


def no_sensors(scenario, k, runs=300):
    """Ignore every sensor and run the spread law from the ignition point."""
    t = terrain()
    w, _ = wind(scenario, k, k + 6)
    rate = I.spread_rates(t, w)
    I._seed(77 + k)
    rng = np.random.default_rng([7, k])
    p = {c: np.zeros(CELLS) for c in TARGETS}
    for _ in range(runs):
        T, D = np.full(CELLS, 10**4), rng.integers(I.DMIN, I.DMAX + 1, CELLS)
        T[I.IGNITION] = 0
        I._forward(T, D, rate, I.NB, t.burnable, 0, k + 6, np.full(CELLS, 10**6))
        a = T <= k
        for c, v in zip(TARGETS, (a & (k < T + D), a, ~a & (T <= k + 3), ~a & (T <= k + 6))):
            p[c] += v / runs
    return p


# ---- packaging
def doubtful(p: I.Posterior) -> dict:
    o, m = p.obs, len(p.T)
    burning = np.zeros(len(o.cell))
    for T, D in zip(p.T[:: max(m // 120, 1)], p.D[:: max(m // 120, 1)]):
        burning += (T[o.cell] <= o.step) & (o.step < T[o.cell] + D[o.cell])
    burning /= len(p.T[:: max(m // 120, 1)])
    false_hot, false_cold = (o.value >= 0.7) & (burning < 0.1), (o.value <= 0.35) & (burning > 0.9)
    recent = np.flatnonzero((false_hot | false_cold) & (o.step > p.cutoff - 6))
    recent = recent[np.argsort(-np.abs(o.value[recent] - burning[recent]))][:40]
    # two sources that contradict each other about one cell within two steps
    d = pd.DataFrame(dict(cell=o.cell, step=o.step, s=o.source, hot=o.value >= 0.7, cold=o.value <= 0.35))
    pairs = d[d.hot].merge(d[d.cold], on="cell")
    conflicts = int(((pairs.step_x - pairs.step_y).abs().le(1) & (pairs.s_x != pairs.s_y)).sum())
    return dict(
        false_hot=int(false_hot.sum()),
        false_cold=int(false_cold.sum()),
        conflicts=conflicts,
        recent=[
            dict(
                cell=cell_id(int(o.cell[i])),
                index=int(o.cell[i]),
                step=int(o.step[i]),
                source=SOURCES[o.source[i]],
                value=round(float(o.value[i]), 2),
                p_burning=round(float(burning[i]), 3),
            )
            for i in recent
        ],
    )


def package(p: I.Posterior, plans: dict, prob: dict, y) -> dict:
    o, k = p.obs, p.cutoff
    last_seen = np.full(CELLS, -1)
    np.maximum.at(last_seen, o.cell, o.step)
    A = p.prob["_areas"]
    q = lambda a: [int(v) for v in np.quantile(a, [0.05, 0.5, 0.95])]
    r = lambda a: np.round(a, 3).tolist()
    late = table("thermal_packets")
    late = late[(late.scenario_id == p.scenario) & (late.event_step <= k) & (late.available_step > k)]
    sp = lambda x: np.round(x, 3).tolist()
    v = p.wind[k]
    out = dict(
        scenario=p.scenario,
        cutoff=k,
        prob={c: r(prob[c]) for c in TARGETS},
        last_seen=last_seen.tolist(),
        area=dict(
            affected=q(A[:, 0]),
            new_3=q(A[:, 1]),
            new_6=q(A[:, 2]),
            burning_expected=round(float(prob["burning_now"].sum())),
        ),
        packets=dict(
            received=o.received,
            used=len(o.cell),
            rejected=o.issues,
            still_in_transit=int(late.packet_id.nunique()),
            weather=p.weather_issues,
        ),
        doubt=doubtful(p),
        sensors=[
            dict(
                source=s,
                bias=sp(p.bias[i]),
                spread=sp(p.spread[i]),
                readings=np.bincount(o.step[o.source == i] // I.WINDOW, minlength=k // I.WINDOW + 1).tolist(),
            )
            for i, s in enumerate(SOURCES)
        ],
        wind=dict(
            speed=round(float(np.hypot(*v)), 1),
            from_deg=round(float(np.degrees(np.arctan2(-v[0], -v[1])) % 360)),
            history=[
                [round(float(np.hypot(*x)), 1), round(float(np.degrees(np.arctan2(-x[0], -x[1])) % 360))]
                for x in p.wind[: k + 1]
            ],
        ),
        samples=len(p.T),
        agreement=round(p.split_rhat, 2),
        plans=plans,
    )
    if y is not None:
        out["truth"] = {c: y[c].tolist() for c in TARGETS}
        out["measures"] = {c: measures(y[c], prob[c]) for c in TARGETS}
    return out


def _clean(x):
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    return x.item() if isinstance(x, np.generic) else x


def run_scenario(scenario: str, quick=False, say=print) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    started = time.time()
    ks = checkpoints(scenario)
    say(f"{scenario}: tracking the fire through {ks[-1]} steps")
    posts = I.track(scenario, ks, **(QUICK if quick else FULL))
    fleets, rows, evaluation = {s: units() for s in STRATEGIES}, [], []
    for k, p in posts.items():
        prob, y = tidy(p.prob), truth(scenario, k)
        plans = decide(p, fleets)
        if y is not None:
            b, a = y["burning_now"] > 0, y["affected_now"] > 0
            rng = np.random.default_rng([8, k])
            n = 400
            T, D = np.where(a, k - 60, 10**6)[None].repeat(n, 0), np.full((n, CELLS), 5)
            q = rng.integers(0, 6, (n, int(b.sum())))
            T[:, b], D[:, b] = k - q, np.maximum(rng.integers(I.DMIN, I.DMAX + 1, q.shape), q + 1)
            real = Futures(T, D, long_rates(scenario, k), k, n, [9, k])
            for s in plans:
                plans[s]["from_true_state"] = score(real, plans[s]["dispatches"])
            guesses = {
                "Zenora reconstruction": prob,
                "Latest reading": latest_reading(scenario, k),
                "No sensors": no_sensors(scenario, k),
            }
            evaluation += [
                dict(checkpoint=k, method=m, target=c, **measures(y[c], g[c]))
                for m, g in guesses.items()
                for c in TARGETS
            ]
        (OUT / f"{scenario}_{k}.json").write_text(json.dumps(_clean(package(p, plans, prob, y)), separators=(",", ":")))
        rows.append(
            pd.DataFrame(
                dict(
                    scenario_id=scenario,
                    cutoff_step=k,
                    cell_id=[cell_id(i) for i in range(CELLS)],
                    **{f"p_{c}": np.round(prob[c], 4) for c in TARGETS},
                )
            )
        )
        say(
            f"  step {k}: {p.prob['affected_now'].sum():,.0f} cells affected, {prob['new_affected_6'].sum():,.0f} more expected in 60 min"
        )
    pd.concat(rows).to_csv(OUT / f"forecast_{scenario}.csv", index=False)
    if evaluation:
        pd.DataFrame(evaluation).to_csv(OUT / "evaluation_CAL01.csv", index=False)
    say(f"  finished in {time.time() - started:.0f} s")


def finish() -> None:
    """Combined result files and the written report."""
    files = {s: OUT / f"forecast_{s}.csv" for s in scenarios()}
    blind = [pd.read_csv(f) for s, f in files.items() if s.startswith("BLIND") and f.exists()]
    if blind:
        b = pd.concat(blind)
        check(b)
        b.to_csv(OUT / "blind_forecasts.csv", index=False)
    plan_rows = []
    for s in scenarios():
        for k in checkpoints(s):
            f = OUT / f"{s}_{k}.json"
            if f.exists():
                for n, m in enumerate(json.loads(f.read_text())["plans"]["optimised"]["dispatches"], 1):
                    plan_rows.append(
                        dict(
                            scenario_id=s,
                            cutoff_step=k,
                            order=n,
                            unit_id=m["unit"],
                            from_cell=m["from_cell"],
                            target_cell=m["target"],
                            treated_cells=" ".join(m["cells"]),
                            departs_minute=m["departs_minute"],
                            arrives_minute=m["arrives_minute"],
                            ready_again_minute=m["ready_again_minute"],
                            expected_cells_spared_2h=m["gain"],
                        )
                    )
    pd.DataFrame(plan_rows).to_csv(OUT / "containment_plan.csv", index=False)
    report()


def check(b: pd.DataFrame) -> None:
    p = b[[f"p_{c}" for c in TARGETS]]
    want = CELLS * sum(len(checkpoints(s)) for s in scenarios() if s.startswith("BLIND"))
    rock = ~terrain().burnable[cell_index(b.cell_id)]
    problems = [
        m
        for bad, m in [
            (len(b) != want or b.duplicated(["scenario_id", "cutoff_step", "cell_id"]).any(), "wrong number of rows"),
            (p.isna().any().any() or not p.stack().between(0, 1).all(), "values outside 0 to 1"),
            ((b.p_burning_now > b.p_affected_now + 1e-9).any(), "burning exceeds affected"),
            ((b.p_new_affected_3 > b.p_new_affected_6 + 1e-9).any(), "30 min exceeds 60 min"),
            ((b.p_affected_now + b.p_new_affected_6 > 1.0021).any(), "affected and new exceed 1"),
            (p[rock].to_numpy().any(), "rock is burning"),
        ]
        if bad
    ]
    if problems:
        raise ValueError("Forecast file failed its checks: " + "; ".join(problems))


def report() -> None:
    f = OUT / "evaluation_CAL01.csv"
    if not f.exists():
        return
    e = pd.read_csv(f)
    ks = sorted(e.checkpoint.unique())
    t = "# BLAZEWATCH: evaluation on CAL01\n\nWritten by `python -m app.cli blazewatch`. CAL01 is the only labelled scenario. It was also used to describe the sensors, so these scores are slightly optimistic. BLIND01 and BLIND02 have no labels and cannot be scored here.\n\n"
    t += "Average precision (AP) rewards ranking the right cells first; 1 is perfect. Log loss punishes confident mistakes; lower is better. Rock cells are left out.\n\n## Against simpler methods, mean over five checkpoints\n\n| Target | Method | AP | Log loss | Brier |\n|---|---|---:|---:|---:|\n"
    g = e.groupby(["target", "method"])[["ap", "log_loss", "brier"]].mean()
    for c in TARGETS:
        for m in e.method.unique():
            r = g.loc[(c, m)]
            t += f"| {NAMES[c]} | {m} | {r.ap:.3f} | {r.log_loss:.3f} | {r.brier:.4f} |\n"
    t += "\n- **Latest reading** believes the newest valid reading of each cell, then applies the same spread law.\n- **No sensors** runs the spread law from the ignition point and ignores every reading.\n\n## By checkpoint\n\n| Step | Target | AP | Log loss | Actual cells | Expected cells |\n|---:|---|---:|---:|---:|---:|\n"
    z = e[e.method == "Zenora reconstruction"]
    for r in z.itertuples():
        t += f"| {r.checkpoint} | {NAMES[r.target]} | {r.ap:.3f} | {r.log_loss:.3f} | {r.actual:,} | {r.expected:,.0f} |\n"
    t += (
        "\n## Containment, scored from the true fire\n\nPlans were made from the reconstruction alone, then tested on 400 possible continuations of the real CAL01 state. Figures are cells spared within two hours of each checkpoint.\n\n| Step | No response, new cells | "
        + " | ".join(STRATEGIES.values())
        + " |\n|---:|---:|"
        + "---:|" * len(STRATEGIES)
        + "\n"
    )
    tot = dict.fromkeys(STRATEGIES, 0.0)
    for k in ks:
        d = json.loads((OUT / f"CAL01_{k}.json").read_text())["plans"]
        s = {x: d[x]["from_true_state"]["120"] for x in STRATEGIES}
        for x in STRATEGIES:
            tot[x] += s[x]["saved"]
        t += (
            f"| {k} | {s['nearest']['without']:,.0f} | "
            + " | ".join(f"{s[x]['saved']:,.0f}" for x in STRATEGIES)
            + " |\n"
        )
    t += "| Total | | " + " | ".join(f"**{tot[x]:,.0f}**" for x in STRATEGIES) + " |\n"
    t += "\nThe supplied fire was never fought, so each checkpoint starts from the unfought fire. The totals add five separate tests; they do not describe one campaign.\n"
    tw = OUT / "evaluation_twins.csv"
    if tw.exists():
        w = pd.read_csv(tw)
        t += f"\n## Synthetic twin fires\n\n{w.twin.nunique()} generated fires with known truth, observed through the real packet schedules. They follow this model's own assumptions, so they test the algorithm, not whether the assumptions are right.\n\n| Target | AP | Expected cells / actual cells |\n|---|---:|---:|\n"
        for c in TARGETS:
            x = w[w.target == c]
            t += f"| {NAMES[c]} | {x.ap.mean():.3f} | {x.expected.sum() / x.actual.sum():.2f} |\n"
    (OUT / "evaluation.md").write_text(t)


def twins(count=6, say=print) -> None:
    from app.blazewatch.twins import Twin

    rows = []
    for s in range(count):
        tw = Twin(("CAL01", "BLIND01", "BLIND02")[s % 3], 100 + s)
        for k, p in I.track(tw.scenario, checkpoints(tw.scenario), **QUICK, observe=tw.observe).items():
            prob, y = tidy(p.prob), tw.truth(k)
            rows += [dict(twin=s, checkpoint=k, target=c, **measures(y[c], prob[c])) for c in TARGETS]
        say(f"twin {s + 1} of {count} done")
    pd.DataFrame(rows).to_csv(OUT / "evaluation_twins.csv", index=False)


def main(scenario: str | None = None, quick=False, with_twins=False) -> None:
    for s in [scenario] if scenario else scenarios():
        run_scenario(s, quick)
    if with_twins:
        twins()
    finish()
    print(f"Results are in {OUT}")

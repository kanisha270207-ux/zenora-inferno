import json

import numpy as np
import pandas as pd
import pytest
from app.blazewatch import inference as I
from app.blazewatch.containment import HORIZON, Futures, Unit, advance, blocked_by, distance, long_rates, plan, units
from app.blazewatch.data import CELLS, N, table, terrain, thermal, wind
from app.blazewatch.run import OUT, QUICK, check, tidy
from app.blazewatch.twins import Twin

V = "/api/v1/blazewatch"


def test_terrain_is_repaired():
    t = terrain()
    assert t.elevation.max() < 3000 and t.fuel.min() >= 0 and not np.isnan(t.moisture).any()
    truth = table("calibration_truth")
    truth = truth[truth.cutoff_step == 18].sort_values("cell_id")
    assert (t.burnable == truth.burnable.to_numpy(bool)).all()


@pytest.mark.parametrize("scenario", ["CAL01", "BLIND01", "BLIND02"])
def test_only_packets_that_had_arrived_are_used(scenario, monkeypatch):
    """Corrupting everything that arrives after the cutoff must change nothing."""
    from app.blazewatch import data

    k = 30
    before, w0 = thermal(scenario, k), wind(scenario, k, k + 6)[0]
    real = data.table
    th, wp = real("thermal_packets").copy(), real("weather_packets").copy()
    th.loc[th.available_step > k, "thermal_value"] = 0.99
    wp.loc[wp.available_step > k, ["wind_speed", "wind_from_deg"]] = [39.0, 10.0]
    fake = {"thermal_packets": th, "weather_packets": wp}
    monkeypatch.setattr(data, "table", lambda n: fake.get(n) if n in fake else real(n))
    after, w1 = data.thermal(scenario, k), data.wind(scenario, k, k + 6)[0]
    assert (
        np.array_equal(before.value, after.value) and np.array_equal(before.cell, after.cell) and np.array_equal(w0, w1)
    )
    assert before.step.max() <= k


def test_bad_readings_are_rejected():
    o = thermal("CAL01", 66)
    assert o.value.min() >= 0 and o.value.max() <= 1 and all(o.issues.values())
    assert len(o.cell) + sum(o.issues.values()) == o.received


def test_wind_follows_the_swing_and_ignores_outliers():
    w, _ = wind("CAL01", 72, 72)
    from_deg = lambda v: np.degrees(np.arctan2(-v[0], -v[1])) % 360
    assert 55 < from_deg(w[6]) < 90 and 180 < from_deg(w[36]) < 210 and 15 < from_deg(w[60]) < 40
    assert np.hypot(*w.T).max() < 14


def test_spread_law_matches_its_history():
    b = I.coefficients()
    assert b[1] > 0 > b[2] and b[3] > 0 and b[4] > 0 > b[5]
    h = table("historical_transitions").drop_duplicates().dropna()
    x = np.c_[
        np.ones(len(h)), h.fuel_density, h.moisture, h.slope_deg, h.wind_toward_target_ms, h.distance_m > 120
    ].astype(float)
    assert (1 / (1 + np.exp(-x @ b))).mean() == pytest.approx(h.ignited_next_step.mean(), abs=0.01)


def test_wind_drives_spread_the_right_way():
    w = np.repeat([[0.0, 10.0]], 3, 0)  # blowing north
    r = I.spread_rates(terrain(), w)[0]
    assert r[:, 0].sum() > 2 * r[:, 4].sum()  # direction 0 is north, 4 is south
    assert I.NB[0, 0] == N and I.NB[0, 4] == -1


@pytest.fixture(scope="module")
def tracked():
    tw = Twin("CAL01", 3)
    return tw, I.track("CAL01", [18, 30], **QUICK, observe=tw.observe)


def test_reconstruction_recovers_a_known_fire(tracked):
    from sklearn.metrics import average_precision_score

    tw, posts = tracked
    for k, p in posts.items():
        y, q = tw.truth(k), tidy(p.prob)
        assert average_precision_score(y["affected_now"], q["affected_now"]) > 0.85
        assert 0.75 < q["affected_now"].sum() / y["affected_now"].sum() < 1.35
        assert (q["burning_now"] <= q["affected_now"]).all() and (q["new_affected_3"] <= q["new_affected_6"]).all()
        assert not q["new_affected_6"][~terrain().burnable].any()


def test_same_seed_gives_the_same_answer():
    a, b = (
        I.track("CAL01", [12], chains=2, sweeps=3, settle=20, keep=5, thin=1, runs=2, workers=w)[12] for w in (1, 2)
    )
    assert np.array_equal(a.T, b.T) and np.array_equal(a.prob["new_affected_6"], b.prob["new_affected_6"])


def test_plans_respect_every_unit(tracked):
    _, posts = tracked
    p, fleet = posts[30], units()
    r = table("resources")
    assert [(u.name, u.speed, u.capacity, u.cooldown) for u in fleet] == list(
        zip(r.unit_id, r.speed_m_per_min, r.capacity_cells, r.cooldown_min)
    )
    f = Futures(p.T, p.D, long_rates("CAL01", 30), 30, 24, 1)
    for s in ("nearest", "risk", "optimised"):
        m = plan(f, fleet, s, p.prob["burning_now"], p.prob["new_affected_6"], trials=16)
        used = [c for x in m for c in x["cell_index"]]
        assert len(used) == len(set(used)) and len({x["unit"] for x in m}) == len(m)
        for x in m:
            u = fleet[x["unit_index"]]
            assert 0 < len(x["cells"]) <= u.capacity
            assert (
                x["arrives_minute"] >= 300 + distance(u.cell, x["target_index"]) / u.speed - 1e-6
                and x["arrives_step"] < 30 + HORIZON
            )
            assert (distance(x["target_index"], np.array(x["cell_index"])) <= 300).all()
        after, when = f.run(blocked_by(m))
        assert (after[:, HORIZON] <= f.base[:, HORIZON]).all()  # with equal luck a break can only help
        for x in m:
            assert not ((when[:, x["cell_index"]] > x["arrives_step"]) & (when[:, x["cell_index"]] < 10**6)).any()
    busy = advance(fleet, m)
    assert all(busy[x["unit_index"]].ready >= x["arrives_minute"] - 10 + busy[x["unit_index"]].cooldown for x in m)
    f2 = Unit("late", 0, 90, 8, 30, ready=10**5)
    assert plan(f, [f2], "nearest", p.prob["burning_now"], p.prob["new_affected_6"]) == []


@pytest.mark.skipif(not (OUT / "blind_forecasts.csv").exists(), reason="run python -m app.cli blazewatch first")
def test_delivered_files_are_complete():
    b = pd.read_csv(OUT / "blind_forecasts.csv")
    check(b)
    assert len(b) == 2 * 5 * CELLS
    plan_ = pd.read_csv(OUT / "containment_plan.csv")
    cap = dict(zip(table("resources").unit_id, table("resources").capacity_cells))
    assert all(len(r.treated_cells.split()) <= cap[r.unit_id] for r in plan_.itertuples())
    for _, g in plan_.groupby(["scenario_id", "unit_id"]):
        assert (
            g.departs_minute.to_numpy()[1:] >= g.ready_again_minute.to_numpy()[:-1] - 1e-6
        ).all()  # cooldown carries over between checkpoints
        assert (g.from_cell.to_numpy()[1:] == g.target_cell.to_numpy()[:-1]).all()
    broken = b.copy()
    broken.loc[0, "p_burning_now"] = 2
    with pytest.raises(ValueError):
        check(broken)


def test_api(client_for):
    c = client_for("bo")
    i = c.get(V).json()
    assert [s["id"] for s in i["scenarios"]] == ["CAL01", "BLIND01", "BLIND02"] and len(
        i["terrain"]["burnable"]
    ) == CELLS
    assert c.get(f"{V}/CAL01/19").status_code == 404 and c.get(f"{V}/files/secret.txt").status_code in (403, 404)
    if (OUT / "BLIND01_18.json").exists():
        d = c.get(f"{V}/BLIND01/18").json()
        assert "truth" not in d and len(d["prob"]["burning_now"]) == CELLS and json.dumps(d)

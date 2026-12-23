import numpy as np
import pytest

from app.optimisation import allocation as opt
from app.optimisation.allocation import STRATEGIES, Agent, Controller, cell_value, metrics, simulate
from app.simulation.engine import BURNED, BURNING, NONBURNABLE, UNBURNED, Engine, Weather, fine_fuel_moisture, shift
from app.simulation.landscape import CELL_HA, GRID, LandscapeGrid, generate, unpack

FLEET = [dict(name=f"{k}{i}", kind=k, row=float(r), col=float(c), capacity=opt.KINDS[k][0], speed=opt.KINDS[k][1]) for i, (k, r, c) in enumerate([("crew", 60, 5), ("engine", 30, 60), ("dozer", 50, 50), ("aircraft", 2, 2)])]
IGN = [(30, 30)]


@pytest.fixture(scope="module")
def land():
    g = generate(11)
    g.vegetation[30, 30], g.vegetation_density[30, 30] = 2, 0.8
    return g


def flat(veg=1):
    o = np.ones((GRID, GRID))
    return LandscapeGrid(o * 100, (o * veg).astype(np.uint8), o * 0.8, np.zeros((GRID, GRID), np.uint8))


def test_specification():
    assert GRID == 64 and CELL_HA == 1.0
    from app.simulation.engine import STEP_MINUTES
    assert STEP_MINUTES == 10
    with pytest.raises(ValueError):
        Engine(LandscapeGrid(*(np.ones((32, 32)),) * 4), Weather())


def test_landscape_is_reproducible_and_round_trips():
    a, b, c = generate(5), generate(5), generate(6)
    assert np.array_equal(a.elevation, b.elevation) and not np.array_equal(a.elevation, c.elevation)
    assert np.array_equal(LandscapeGrid.from_bytes(a.to_bytes()).vegetation, a.vegetation)


def test_same_seed_same_fire(land):
    e = Engine(land, Weather())
    a, b, c = e.run(IGN, 1, 40), e.run(IGN, 1, 40), e.run(IGN, 2, 40)
    assert np.array_equal(a.ignited, b.ignited) and not np.array_equal(a.ignited, c.ignited)


def test_burned_area_is_cells_times_one_hectare(land):
    r = Engine(land, Weather()).run(IGN, 3, 40)
    assert r.burned_area_ha == (r.ignited >= 0).sum() == r.burned_series[-1]
    assert r.burned_series == sorted(r.burned_series)


def test_state_transitions(land):
    e = Engine(land, Weather())
    r = e.run(IGN, 3, 40)
    prev = r.state_at(0)
    assert prev[30, 30] == BURNING and (prev == BURNING).sum() == 1
    for t in range(1, r.steps_run + 1):
        s = r.state_at(t)
        assert not ((prev == BURNED) & (s != BURNED)).any()          # burned stays burned
        assert not ((prev == BURNING) & (s == UNBURNED)).any()
        new = (prev == UNBURNED) & (s == BURNING)
        near = np.zeros_like(new)
        for d in ((0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            near |= shift(prev == BURNING, *d)
        assert not (new & ~near).any()                                # fire moves one cell per step at most
        assert (s == BURNING).sum() == r.burning_series[t]
        prev = s


def test_water_never_burns_and_cannot_be_ignited(land):
    r = Engine(land, Weather()).run(IGN, 3, 72)
    assert (r.ignited[land.vegetation == 0] == -1).all()
    cell = tuple(int(v) for v in np.argwhere(land.vegetation == 0)[0])
    for bad in (cell, (64, 0), (-1, 3)):
        with pytest.raises(ValueError):
            Engine(land, Weather()).run([bad], 1)


def test_wind_pushes_fire_downwind():
    def centre(wind_from):
        e = Engine(flat(3), Weather(wind_speed=40, wind_direction=wind_from))
        return np.mean([np.argwhere(e.run([(32, 32)], s, 15).ignited >= 0)[:, 1].mean() for s in range(20)])
    west, east = centre(270), centre(90)
    assert west > 33 and east < 31.5


def test_uphill_is_faster_than_downhill():
    g = flat()
    g.elevation = np.arange(GRID)[::-1, None] * 20.0 * np.ones((1, GRID))  # north is higher
    e = Engine(g, Weather(wind_speed=0))
    assert e.p[0, 32, 32] > e.p[4, 32, 32]


def test_wetter_fuel_spreads_less():
    m = [Engine(flat(), Weather(relative_humidity=h)).p.mean() for h in (10, 40, 80)]
    assert m[0] > m[1] > m[2]
    assert fine_fuel_moisture(25, 50, 10) > fine_fuel_moisture(25, 50, 0)


def test_probabilities_are_valid(land):
    e = Engine(land, Weather(45, 5, 90, 10))
    assert e.p.min() >= 0 and e.p.max() <= 0.95


@pytest.mark.parametrize("strategy", STRATEGIES[1:])
def test_strategies(land, strategy):
    e = Engine(land, Weather())
    none, _ = simulate(e, IGN, 4, 72, "none", FLEET)
    r, c = simulate(e, IGN, 4, 72, strategy, FLEET)
    r2, c2 = simulate(e, IGN, 4, 72, strategy, FLEET)
    assert np.array_equal(r.ignited, r2.ignited) and c.decisions == c2.decisions  # reproducible
    t = c.response_delay
    assert np.array_equal(none.state_at(t), r.state_at(t))                       # identical until resources are sent
    assert (r.fireline[r.ignited >= 0] == -1).all()                              # treated cells never burn
    assert min(d["step"] for d in c.decisions) == t + 1
    per_step = np.bincount(r.fireline[r.fireline >= 0], minlength=73) + np.bincount(r.ended[r.extinguished == 1], minlength=73)
    assert per_step.max() <= sum(a["capacity"] for a in FLEET)                   # capacity respected
    for i, a in enumerate(FLEET):
        steps = [np.hypot(q[i][0] - p[i][0], q[i][1] - p[i][1]) for p, q in zip(c.tracks, c.tracks[1:])]
        assert max(steps) <= a["speed"] + 0.15                                   # speed respected (tracks are rounded)
    d = c.decisions[0]
    assert all(d[k] for k in ("why", "constraints", "considered", "uncertainty")) and "alternatives" in d
    m = metrics(r, c, land, none.burned_area_ha)
    assert m["area_avoided_ha"] == none.burned_area_ha - r.burned_area_ha
    assert m["priority_coverage"] is None or 0 <= m["priority_coverage"] <= 1
    assert 0 <= m["resource_utilisation"] <= 1


def test_unavailable_agents_stay_put(land):
    r, c = simulate(Engine(land, Weather()), IGN, 4, 40, "constraint_aware", [{**a, "available": i == 0} for i, a in enumerate(FLEET)])
    assert {d["agent"] for d in c.decisions} <= {"crew0"}
    assert all(t[1][:2] == [30.0, 60.0] for t in c.tracks)


def test_assignment_matches_brute_force():
    """The solver's total equals the best over every possible assignment of the same surrogate objective."""
    from itertools import product
    rng = np.random.default_rng(0)
    for _ in range(20):
        free = [Agent(f"a{i}", "crew", 0, 0, 3, 1) for i in range(3)]
        targets, demand = np.arange(3), np.array([9.0, 6.0, 3.0])
        cells = np.sort(rng.random((3, 64)), axis=1)[:, ::-1]
        prevented = np.concatenate([np.zeros((3, 1)), cells.cumsum(1)], axis=1)
        arrive, travel = rng.integers(0, 6, (3, 3)), rng.random((3, 3)) * 30
        slots = np.ceil(demand / 3)

        def total(pick):
            out, by = 0.0, {}
            for i, j in pick.items():
                by.setdefault(j, []).append(i)
            for j, agents in by.items():
                if len(agents) > slots[j]:
                    return -np.inf
                worth = [prevented[j, 3 * (k + 1)] - prevented[j, 3 * k] for k in range(len(agents))]
                from itertools import permutations
                out += max(sum(w * opt.ARRIVAL_DISCOUNT ** arrive[i, j] for w, i in zip(worth, order)) for order in permutations(agents))
                out -= sum(opt.TRAVEL_WEIGHT * travel[i, j] for i in agents)
            return out
        got = total(Controller._assign(free, targets, demand, prevented, arrive, travel))
        best = max(total({i: j for i, j in enumerate(p) if j < 3}) for p in product(range(4), repeat=3))
        assert got == pytest.approx(best)


def test_cell_value():
    g = flat()
    g.assets[5, 5] = 1
    assert cell_value(g)[5, 5] == 11 and cell_value(g, np.ones((64, 64)))[0, 0] == 3


def test_burned_area_responds_to_weather_in_the_right_direction():
    """Regression: with the unfloored wind factor, stronger wind made fires smaller overall."""
    def area(**w):
        out = []
        for s in range(100, 106):
            g = generate(s)
            e = Engine(g, Weather(**w))
            ok = np.argwhere(e.burnable & (g.vegetation != 4))
            r, c = ok[np.argmin(np.hypot(*(ok - 30).T))]
            out += [e.run([(int(r), int(c))], k, 36).burned_area_ha for k in range(4)]
        return np.mean(out)
    wind = [area(wind_speed=v) for v in (0, 20, 40, 60)]
    humidity = [area(relative_humidity=h) for h in (10, 30, 50, 80)]
    assert wind == sorted(wind) and humidity == sorted(humidity, reverse=True)
    assert area(temperature=38, relative_humidity=12, wind_speed=35) > 1.5 * area(temperature=24, relative_humidity=55, wind_speed=8)

"""Synthetic twin fires with known truth, for testing beyond the single labelled scenario.

A twin borrows a real scenario's weather and its exact packet schedule (which source looked at which cell, when, and how
late the packet was) and replaces the readings with ones generated from a new fire.
"""

import numpy as np

from app.blazewatch import inference as I
from app.blazewatch.data import CELLS, Observations, table, terrain, thermal, wind

FAULTS = {1: (24, 51, 0.15, 0.24), 2: (36, 58, -0.09, 0.135)}  # source: first step, last step, bias, spread


class Twin:
    def __init__(self, scenario: str, seed: int, last: int = 72, min_area=900, max_area=99999):
        t = terrain()
        self.w, _ = wind(scenario, last, last + 6)
        rate = I.spread_rates(t, self.w)
        self.scenario = scenario
        for k in range(200):
            rng = np.random.default_rng([seed, k])
            I._seed(int(rng.integers(2**31)))
            T, D = np.full(CELLS, 10**4), rng.integers(I.DMIN, I.DMAX + 1, CELLS)
            T[I.IGNITION] = 0
            I._forward(T, D, rate, I.NB, t.burnable, 0, last, np.full(CELLS, 10**6))
            if min_area <= (T <= last).sum() <= max_area:
                break
        self.T, self.D = T, D
        full = thermal(scenario, 10**6)
        d = table("thermal_packets")
        self.values = {}
        state = I.states(T, D, 72)[full.cell, np.minimum(full.step, 72)]
        mu, sd = I.LEVEL[state].copy(), I.SPREAD[full.source] * np.where(state == 1, 0.8, 1)
        for s, (a, b, bias, spread) in FAULTS.items():
            m = (full.source == s) & (full.step >= a) & (full.step <= b)
            mu[m] += bias
            sd[m] = spread
        v = np.clip(rng.normal(mu, sd), 0, 1)
        odd = rng.random(len(v)) < I.FALSE_RATE
        v = np.where(odd, np.where(state == 1, rng.uniform(0, 0.35, len(v)), rng.uniform(0.7, 1, len(v))), v)
        ids = d[(d.scenario_id == scenario)].drop_duplicates("packet_id")
        val = ids.thermal_value.where(ids.thermal_unit != "pct", ids.thermal_value / 100)
        ids = ids[val.between(0, 1)]
        self.available, self.full, self.v = ids.available_step.to_numpy(), full, v

    def observe(self, cutoff: int) -> Observations:
        m = self.available <= cutoff
        return Observations(self.full.cell[m], self.full.step[m], self.full.source[m], self.v[m], {}, int(m.sum()))

    def truth(self, k: int) -> dict[str, np.ndarray]:
        a = self.T <= k
        return {
            "burning_now": a & (k < self.T + self.D),
            "affected_now": a,
            "new_affected_3": ~a & (self.T <= k + 3),
            "new_affected_6": ~a & (self.T <= k + 6),
        }

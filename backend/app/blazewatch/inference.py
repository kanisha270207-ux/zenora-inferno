"""Bayesian reconstruction of the hidden fire, and forecasts drawn from it.

Hidden state   T[i]  step at which cell i caught fire (or never), and d[i], how many steps it burned (4 to 7)
Transition     logistic law fitted to historical_transitions.csv, applied from each burning neighbour each step
Sensors        a reading is normal for the cell's state, or a false hot / false cold value. Each source also has its own
               slowly changing bias and spread, estimated from the data at every checkpoint

Gibbs sampling draws whole fire histories in proportion to how well they explain BOTH the readings and the spread law.
Late packets need no special handling: a reading is evidence about the step it was measured in, whenever it arrives.
Forecasts run each sampled fire forward, so they carry the uncertainty about where the fire is now.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np
from scipy.stats import norm

from app.blazewatch.data import CELLS, N, Observations, Terrain, table, terrain, thermal, wind
from app.blazewatch.jit import njit

DIRS = np.array([(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)])  # (north, east)
DMIN, DMAX = 4, 7
IGNITION = 31 * N + 31  # C2015, scenario_catalog.csv
WINDOW = 4  # steps per sensor-bias window
LEVEL = np.array([0.14, 0.80, 0.25])  # typical reading: unaffected, burning, burned out
SPREAD = np.array([0.135, 0.165, 0.125, 0.20])  # per source
FALSE_RATE = 0.065


def fit_transitions() -> np.ndarray:
    h = table("historical_transitions").drop_duplicates()
    med = h.moisture.median()
    X = np.c_[h.fuel_density, h.moisture.fillna(med), h.slope_deg, h.wind_toward_target_ms, h.distance_m > 120].astype(
        float
    )
    X, y, b = np.c_[np.ones(len(X)), X], h.ignited_next_step.to_numpy(), np.zeros(6)
    for _ in range(30):  # Newton steps for an unpenalised logistic regression
        q = 1 / (1 + np.exp(-X @ b))
        b += np.linalg.solve(X.T @ (X * (q * (1 - q))[:, None]), X.T @ (y - q))
    return b


_coef = None


def coefficients() -> np.ndarray:
    global _coef
    if _coef is None:
        _coef = fit_transitions()
    return _coef


def neighbours() -> np.ndarray:
    nb = np.full((CELLS, 8), -1, np.int64)
    r, c = np.divmod(np.arange(CELLS), N)
    for d, (dr, dc) in enumerate(DIRS):
        ok = (r + dr >= 0) & (r + dr < N) & (c + dc >= 0) & (c + dc < N)
        nb[ok, d] = ((r + dr) * N + c + dc)[ok]
    return nb


NB = neighbours()


def spread_rates(t: Terrain, w: np.ndarray) -> np.ndarray:
    """rate[step, source cell, direction] = -log(1 - p) of igniting that neighbour in one step."""
    b = coefficients()
    dist = 100 * np.hypot(*DIRS.T)
    unit = DIRS / np.hypot(*DIRS.T)[:, None]
    j = np.maximum(NB, 0)
    slope = np.degrees(np.arctan((t.elevation[j] - t.elevation[:, None]) / dist))
    static = b[0] + b[1] * t.fuel[j] + b[2] * t.moisture[j] + b[3] * np.clip(slope, -30, 30) + b[5] * (dist > 120)
    along = np.clip(
        w[:, :1] * unit[None, :, 1] + w[:, 1:] * unit[None, :, 0], -12, 12
    )  # east, north; stay inside the fitted range
    rate = np.logaddexp(0, static[None] + b[4] * along[:, None, :])
    return rate * ((NB >= 0) & t.burnable[j])[None]


def log_likelihood(o: Observations, bias: np.ndarray, spread: np.ndarray, last: int) -> np.ndarray:
    """L[state, cell, step]: summed log density of the readings under each state."""
    b, s = bias[o.source, o.step // WINDOW], spread[o.source, o.step // WINDOW]
    L = np.zeros((3, CELLS, last + 1))
    v = o.value
    for k in range(3):
        mu = LEVEL[k] + b * (0.5 if k == 1 else 1)
        sd = np.where(k == 1, 0.8, 1.0) * s
        core = np.where(
            v <= 0, norm.cdf(-mu / sd), np.where(v >= 1, norm.sf((1 - mu) / sd), norm.pdf((v - mu) / sd) / sd)
        )
        odd = np.where((v <= 0.35), 1 / 0.35, 0.05) if k == 1 else np.where((v >= 0.7) & (v < 1), 1 / 0.3, 0.05)
        np.add.at(L[k], (o.cell, o.step), np.log((1 - FALSE_RATE) * core + FALSE_RATE * odd + 1e-4))
    return L


def sensor_health(o: Observations, state: np.ndarray, windows: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Bias and spread of each source in each window, given a fire history. Pulled towards normal where data is thin."""
    k = state[o.cell, o.step]
    use = (k != 1) & (o.value < 0.7)
    res = o.value - LEVEL[k]
    bias, spread, count = np.zeros((4, windows)), np.repeat(SPREAD[:, None], windows, 1), np.zeros((4, windows), int)
    for s in range(4):
        for w in range(windows):
            r = res[use & (o.source == s) & (o.step // WINDOW == w)]
            count[s, w] = len(r)
            if len(r):
                # clipping at 0 lifts the mean; remove what a healthy sensor would show
                floor = SPREAD[s] * norm.pdf(LEVEL[0] / SPREAD[s]) - LEVEL[0] * norm.cdf(-LEVEL[0] / SPREAD[s])
                bias[s, w] = (r.mean() - floor) * len(r) / (len(r) + 15)
                spread[s, w] = np.sqrt((SPREAD[s] ** 2 * 30 + ((r - r.mean()) ** 2).sum() * 1.15) / (30 + len(r)))
    return bias, spread, count


@njit(cache=True, nogil=True)
def _seed(s):
    np.random.seed(s)


@njit(cache=True, nogil=True)
def _sweep(T, D, C, rate, cum, nb, burnable, S, order, K, origin):
    """One Gibbs pass. T == K+1 means not on fire by step K. S[i, t] = total rate onto cell i at step t."""
    lp, ct, cd = np.empty(4 * (K + 3)), np.empty(4 * (K + 3), np.int64), np.empty(4 * (K + 3), np.int64)
    eps = 1e-8
    for i in order:
        if not burnable[i]:
            continue
        T0, D0 = T[i], D[i]
        for q in range(8):  # take this cell's own heat out of its neighbours
            j = nb[i, q]
            if j >= 0:
                for t in range(T0, min(T0 + D0, K)):
                    S[j, t] -= rate[t, i, q]
        n, best, acc = 0, -1e300, 0.0
        for a in range(0, K + 2):
            if i == origin:
                if a > 0:
                    break
                own = 0.0
            elif a == 0:
                continue
            elif a == K + 1:
                own = -acc
            else:
                s = max(S[i, a - 1], 0.0)
                own = -acc + np.log(1 - np.exp(-s) + eps)
                acc += s
                if s < 1e-9 and a != T0:
                    continue
            for d in range(4, 8):
                e = min(a + d, K + 1)
                x = own + C[0, i, min(a, K + 1)] + (C[1, i, e] - C[1, i, min(a, K + 1)]) + (C[2, i, K + 1] - C[2, i, e])
                if a <= K:
                    for q in range(8):
                        j = nb[i, q]
                        if j < 0 or not burnable[j] or j == origin:
                            continue
                        Tj = T[j]
                        hi = min(a + d, Tj - 1 if Tj <= K else K)
                        if hi > a:
                            x -= cum[hi, i, q] - cum[a, i, q]
                        if Tj <= K and Tj > 0:
                            base = max(S[j, Tj - 1], 0.0)
                            if a <= Tj - 1 < a + d:
                                x += np.log(1 - np.exp(-(base + rate[Tj - 1, i, q])) + eps)
                            else:
                                x += np.log(1 - np.exp(-base) + eps)
                else:
                    for q in range(8):
                        j = nb[i, q]
                        if j >= 0 and burnable[j] and j != origin and 0 < T[j] <= K:
                            x += np.log(1 - np.exp(-max(S[j, T[j] - 1], 0.0)) + eps)
                lp[n], ct[n], cd[n] = x, a, d
                best = max(best, x)
                n += 1
        tot = 0.0
        for m in range(n):
            lp[m] = np.exp(lp[m] - best)
            tot += lp[m]
        u, m = np.random.random() * tot, 0
        while m < n - 1 and u > lp[m]:
            u -= lp[m]
            m += 1
        T[i], D[i] = ct[m], cd[m]
        for q in range(8):
            j = nb[i, q]
            if j >= 0:
                for t in range(T[i], min(T[i] + D[i], K)):
                    S[j, t] += rate[t, i, q]


@njit(cache=True, nogil=True)
def _heat(T, D, rate, nb, K):
    S = np.zeros((T.size, K + 1))
    for i in range(T.size):
        for q in range(8):
            if nb[i, q] >= 0:
                for t in range(T[i], min(T[i] + D[i], K)):
                    S[nb[i, q], t] += rate[t, i, q]
    return S


@njit(cache=True, nogil=True)
def _forward(T, D, rate, nb, burnable, K0, K1, blocked):
    """Runs one fire from step K0 to K1. T must use a value > K1 for "not yet". blocked[i] = step from which i cannot ignite."""
    for t in range(K0, K1):
        for i in range(T.size):
            if T[i] <= t < T[i] + D[i]:
                for q in range(8):
                    j = nb[i, q]
                    if (
                        j >= 0
                        and burnable[j]
                        and T[j] > K1
                        and blocked[j] > t + 1
                        and np.random.random() < 1 - np.exp(-rate[t, i, q])
                    ):
                        T[j] = t + 1
                        D[j] = 4 + int(np.random.random() * 4)


def states(T, D, K) -> np.ndarray:
    """state[cell, step]: 0 unaffected, 1 burning, 2 burned out."""
    t = np.arange(K + 1)
    return np.where(t < T[:, None], 0, np.where(t < (T + D)[:, None], 1, 2))


@dataclass
class Posterior:
    scenario: str
    cutoff: int
    T: np.ndarray  # samples x cells; > cutoff means not affected yet
    D: np.ndarray
    rate: np.ndarray
    wind: np.ndarray
    bias: np.ndarray
    spread: np.ndarray
    counts: np.ndarray
    obs: Observations
    weather_issues: dict
    split_rhat: float
    prob: dict  # burning_now, affected_now, new_affected_3, new_affected_6


def _chain(
    scenario: str,
    checkpoints: list[int],
    seed: int,
    chain: int,
    sweeps: int,
    settle: int,
    keep: int,
    thin: int,
    observe=None,
) -> dict[int, dict]:
    """Tracks one fire from step 1 on. At step k it knows only the packets that had arrived by step k."""
    t = terrain()
    rng = np.random.default_rng([seed, chain])
    _seed(int(rng.integers(2**31)))
    free = np.full(CELLS, 10**6)
    T, D = np.full(CELLS, 10**4), rng.integers(DMIN, DMAX + 1, CELLS)
    T[IGNITION] = 0
    out = {}
    for k in range(1, max(checkpoints) + 1):
        w, wi = wind(scenario, k, k + 6)
        rate = spread_rates(t, w)
        cum = np.concatenate([np.zeros((1, *rate.shape[1:])), rate.cumsum(0)])
        o = observe(k) if observe else thermal(scenario, k)
        T = np.where(T >= k, 10**4, T)
        _forward(T, D, rate, NB, t.burnable, k - 1, k, free)  # propose the newest step from the spread law
        T = np.minimum(T, k + 1)
        windows = k // WINDOW + 1
        S = _heat(T, D, rate, NB, k)
        stop = k in checkpoints
        samples, area = [], []
        rounds = settle // 10 if stop else 1
        for _ in range(rounds):
            bias, spread, count = sensor_health(o, states(T, D, k), windows)
            C = np.concatenate([np.zeros((3, CELLS, 1)), log_likelihood(o, bias, spread, k).cumsum(2)], axis=2)
            for _ in range(10 if stop else sweeps):
                _sweep(T, D, C, rate, cum, NB, t.burnable, S, rng.permutation(CELLS), k, IGNITION)
        if stop:
            for it in range(keep * thin):
                _sweep(T, D, C, rate, cum, NB, t.burnable, S, rng.permutation(CELLS), k, IGNITION)
                if it % thin == 0:
                    samples.append((T.copy(), D.copy()))
                    area.append(int((T <= k).sum()))
            out[k] = dict(
                T=np.array([x[0] for x in samples]),
                D=np.array([x[1] for x in samples]),
                area=area,
                bias=bias,
                spread=spread,
                count=count,
                rate=rate,
                wind=w,
                obs=o,
                wi=wi,
            )
    return out


def track(
    scenario: str,
    checkpoints: list[int],
    *,
    chains=8,
    sweeps=12,
    settle=60,
    keep=40,
    thin=3,
    runs=12,
    seed=2026,
    workers=None,
    observe=None,
) -> dict[int, Posterior]:
    import os

    with ThreadPoolExecutor(workers or min(os.cpu_count() or 1, chains)) as pool:
        parts = list(
            pool.map(
                lambda c: _chain(scenario, checkpoints, seed, c, sweeps, settle, keep, thin, observe), range(chains)
            )
        )
    result = {}
    for k in checkpoints:
        q = [p[k] for p in parts]
        a = np.array([x["area"] for x in q], float)
        within = a.var(1, ddof=1).mean()
        rhat = (
            float(np.sqrt((within * (keep - 1) / keep + a.mean(1).var(ddof=1)) / max(within, 1e-9)))
            if chains > 1
            else float("nan")
        )
        p = Posterior(
            scenario,
            k,
            np.concatenate([x["T"] for x in q]),
            np.concatenate([x["D"] for x in q]),
            q[0]["rate"],
            q[0]["wind"],
            np.mean([x["bias"] for x in q], 0),
            np.mean([x["spread"] for x in q], 0),
            q[0]["count"],
            q[0]["obs"],
            q[0]["wi"],
            rhat,
            {},
        )
        _seed(seed + k)
        p.prob = forecast(p, runs)
        result[k] = p
    return result


def forecast(p: Posterior, runs: int = 12, blocked: np.ndarray | None = None) -> dict[str, np.ndarray]:
    K, t = p.cutoff, terrain()
    hit = {3: np.zeros(CELLS), 6: np.zeros(CELLS)}
    b = np.full(CELLS, 10**6) if blocked is None else blocked
    areas = []
    for T0, D0 in zip(p.T, p.D):
        for _ in range(runs):
            T, D = np.where(T0 <= K, T0, K + 99), D0.copy()
            _forward(T, D, p.rate, NB, t.burnable, K, K + 6, b)
            new = T > K
            hit[3] += new & (T <= K + 3)
            hit[6] += new & (T <= K + 6)
            areas.append(((new & (T <= K + 3)).sum(), (new & (T <= K + 6)).sum()))
    n = len(p.T) * runs
    areas = np.array(areas)
    return {
        "burning_now": ((p.T <= K) & (K < p.T + p.D)).mean(0),
        "affected_now": (p.T <= K).mean(0),
        "new_affected_3": hit[3] / n,
        "new_affected_6": hit[6] / n,
        "_areas": np.c_[(p.T <= K).sum(1).repeat(runs), areas],
    }

"""Ignition-risk model: Random Forest against simpler baselines, evaluated on later dates and unseen places."""

import hashlib
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    precision_recall_curve,
    precision_recall_fscore_support,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.features import LABEL, SEASON, label, matrix, usable_features

CATEGORIES = ["Low", "Moderate", "High", "Very high"]
CATEGORY_QUANTILES = [0.50, 0.80, 0.95]
DEFAULTS = {"n_estimators": 200, "max_depth": 12, "min_samples_leaf": 20}
MIN_ROWS, MIN_POSITIVES = 200, 30


class TrainingError(ValueError):
    pass


def _forest(params, seed):
    return make_pipeline(
        SimpleImputer(strategy="median", keep_empty_features=True),
        RandomForestClassifier(**params, random_state=seed, n_jobs=-1),
    )


def _logistic():
    return make_pipeline(
        SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler(), LogisticRegression(max_iter=1000)
    )


def chronological_split(df: pd.DataFrame, test_share=0.25) -> tuple[np.ndarray, np.ndarray, pd.Timestamp]:
    """Every test date is later than every training date. Rows sharing a date never straddle the cut."""
    d = pd.to_datetime(df.date)
    cut = d.quantile(1 - test_share).normalize()
    return (d < cut).to_numpy(), (d >= cut).to_numpy(), cut


def _best_threshold(y, p) -> float:
    prec, rec, thr = precision_recall_curve(y, p)
    f1 = 2 * prec * rec / np.maximum(prec + rec, 1e-12)
    return float(thr[int(np.argmax(f1[:-1]))]) if len(thr) else 0.5


def scores(y, p, threshold) -> dict:
    pred = (p >= threshold).astype(int)
    pr, rc, f1, n = precision_recall_fscore_support(y, pred, labels=[0, 1], average=None, zero_division=0)
    both = len(np.unique(y)) == 2
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel().tolist()
    return {
        "threshold": round(float(threshold), 5),
        "roc_auc": round(float(roc_auc_score(y, p)), 4) if both else None,
        "pr_auc": round(float(average_precision_score(y, p)), 4) if both else None,
        "brier": round(float(brier_score_loss(y, p)), 5),
        "precision": round(float(pr[1]), 4),
        "recall": round(float(rc[1]), 4),
        "f1": round(float(f1[1]), 4),
        "confusion": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "classes": [
            {
                "name": k,
                "precision": round(float(pr[i]), 4),
                "recall": round(float(rc[i]), 4),
                "f1": round(float(f1[i]), 4),
                "rows": int(n[i]),
            }
            for i, k in enumerate(["No fire", "Fire"])
        ],
    }


def compare(y, model, baseline, dates, seed: int, repeats: int = 300) -> dict:
    """Gain of the model over a baseline with a 95% interval, resampling whole dates because places on one date are related."""
    groups = pd.Series(np.arange(len(y))).groupby(pd.factorize(dates)[0]).apply(np.asarray).tolist()
    rng, gains = np.random.default_rng(seed), []
    for _ in range(repeats):
        i = np.concatenate([groups[g] for g in rng.integers(0, len(groups), len(groups))])
        if len(np.unique(y[i])) == 2:
            gains.append([f(y[i], model[i]) - f(y[i], baseline[i]) for f in (roc_auc_score, average_precision_score)])
    low, high = np.quantile(gains, [0.025, 0.975], axis=0)
    gain = [f(y, model) - f(y, baseline) for f in (roc_auc_score, average_precision_score)]
    return {
        k: {"gain": round(float(gain[n]), 4), "low": round(float(low[n]), 4), "high": round(float(high[n]), 4)}
        for n, k in enumerate(("roc_auc", "pr_auc"))
    }


def categorise(p: np.ndarray, cuts: list[float]) -> np.ndarray:
    return np.searchsorted(np.asarray(cuts), p, side="right")


def train(df: pd.DataFrame, params: dict | None = None, seed: int = 42) -> tuple[dict, dict]:
    """Returns (bundle to persist, evaluation report)."""
    params = {**DEFAULTS, **(params or {})}
    if LABEL not in df:
        raise TrainingError("This dataset has no fire / no-fire label column, so a classifier cannot be trained on it.")
    df = df[df[LABEL].notna()].reset_index(drop=True)
    y = df[LABEL].astype(int).to_numpy()
    if len(df) < MIN_ROWS or min(y.sum(), len(y) - y.sum()) < MIN_POSITIVES:
        raise TrainingError(
            f"Training needs at least {MIN_ROWS} rows with {MIN_POSITIVES} of each class. This dataset has {len(df)} rows and {int(y.sum())} fires."
        )
    if "date" not in df or df.date.isna().any():
        raise TrainingError(
            "Every training row needs a date so that the test period can be kept later than the training period."
        )
    features = usable_features(df)
    if len(features) < 2:
        raise TrainingError("Fewer than two usable feature columns were found.")
    X = matrix(df, features)
    tr, te, cut = chronological_split(df)
    # the decision threshold and risk bands come from the last part of the training period, never from the test period
    fit_idx, val_idx, val_cut = chronological_split(df[tr], 0.2)
    if any(len(np.unique(part)) < 2 for part in (y[tr], y[te], y[tr][fit_idx], y[tr][val_idx])):
        raise TrainingError("Fires are missing from part of the timeline, so a fair later-dates test is not possible.")

    results = {}
    val_forest = _forest(params, seed).fit(X[tr][fit_idx], y[tr][fit_idx])
    pv = val_forest.predict_proba(X[tr][val_idx])[:, 1]
    cuts = [float(q) for q in np.quantile(pv, CATEGORY_QUANTILES)]
    forest = _forest(params, seed).fit(X[tr], y[tr])
    p = forest.predict_proba(X[te])[:, 1]
    results["Random Forest"] = scores(y[te], p, _best_threshold(y[tr][val_idx], pv))
    lv = _logistic().fit(X[tr][fit_idx], y[tr][fit_idx]).predict_proba(X[tr][val_idx])[:, 1]
    pl = _logistic().fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    results["Logistic regression"] = scores(y[te], pl, _best_threshold(y[tr][val_idx], lv))
    if "seasonal_rate" in features:
        rate = X.seasonal_rate.fillna(0).to_numpy()
        squash = lambda v: v / (1 + v)
        results["Usual rate for the place and season"] = scores(
            y[te], squash(rate[te]), _best_threshold(y[tr][val_idx], squash(rate[tr][val_idx]))
        )
    rivals = {"Logistic regression": pl} | (
        {"Usual rate for the place and season": rate[te]} if "seasonal_rate" in features else {}
    )
    best = max(rivals, key=lambda k: results[k]["roc_auc"])
    comparison = {"baseline": best, **compare(y[te], p, rivals[best], df.date[te].to_numpy(), seed)}
    base = y[tr].mean()
    results["Constant base rate"] = scores(y[te], np.full(te.sum(), base), 0.5)

    geo = None
    if {"latitude", "longitude"} <= set(df):
        blocks = (np.floor(df.latitude).astype(int).astype(str) + "/" + np.floor(df.longitude).astype(int).astype(str))[
            tr
        ]
        if blocks.nunique() >= 5:
            oof = np.zeros(tr.sum())
            small = {**params, "n_estimators": min(params["n_estimators"], 80)}
            for a, b in GroupKFold(5).split(X[tr], y[tr], blocks):
                oof[b] = _forest(small, seed).fit(X[tr].iloc[a], y[tr][a]).predict_proba(X[tr].iloc[b])[:, 1]
            geo = {
                "roc_auc": round(float(roc_auc_score(y[tr], oof)), 4),
                "pr_auc": round(float(average_precision_score(y[tr], oof)), 4),
                "folds": 5,
                "blocks": int(blocks.nunique()),
                "base_rate": round(float(base), 5),
                "method": "1 degree blocks held out in turn, training period only",
            }

    rng = np.random.default_rng(seed)
    pos, neg = np.flatnonzero(y[te]), np.flatnonzero(y[te] == 0)
    sample = np.concatenate([pos, rng.choice(neg, min(len(neg), 6000), replace=False)])
    imp = permutation_importance(
        forest, X[te].iloc[sample], y[te][sample], scoring="roc_auc", n_repeats=5, random_state=seed
    )
    cat = categorise(p, cuts)
    fpr, tpr, _ = roc_curve(y[te], p)
    keep = np.unique(np.linspace(0, len(fpr) - 1, 80).astype(int))
    report = {
        "models": results,
        "comparison": comparison,
        "geographic": geo,
        "split": {
            "method": "Later dates held out",
            "train_rows": int(tr.sum()),
            "test_rows": int(te.sum()),
            "test_from": str(cut.date()),
            "threshold_period_from": str(val_cut.date()),
            "train_fires": int(y[tr].sum()),
            "test_fires": int(y[te].sum()),
        },
        "importance": sorted(
            (
                {"feature": f, "label": label(f), "mean": round(float(m), 5), "sd": round(float(s), 5)}
                for f, m, s in zip(features, imp.importances_mean, imp.importances_std)
            ),
            key=lambda r: -r["mean"],
        ),
        "categories": [
            {
                "name": n,
                "rows": int((cat == i).sum()),
                "observed_rate": round(float(y[te][cat == i].mean()), 5) if (cat == i).any() else None,
            }
            for i, n in enumerate(CATEGORIES)
        ],
        "category_cuts": cuts,
        "roc_curve": {"fpr": fpr[keep].round(4).tolist(), "tpr": tpr[keep].round(4).tolist()},
        "seed": seed,
    }
    medians = {f: float(v) for f, v in X[tr].median().items()}
    ranges = {f: [float(X[tr][f].min()), float(X[tr][f].max())] for f in features}
    return {
        "model": forest,
        "features": features,
        "cuts": cuts,
        "medians": medians,
        "ranges": ranges,
        "base_rate": float(base),
    }, report


def predict(bundle: dict, df: pd.DataFrame) -> dict[str, np.ndarray]:
    X = matrix(df, bundle["features"])
    imputer, forest = bundle["model"][0], bundle["model"][1]
    Z = imputer.transform(X)
    trees = np.stack([t.predict_proba(Z.astype(np.float32))[:, 1] for t in forest.estimators_])
    p = trees.mean(0)
    lo, hi = np.quantile(trees, [0.1, 0.9], axis=0)
    outside = np.zeros(len(X), bool)
    for f, (a, b) in bundle["ranges"].items():
        outside |= ((X[f] < a) | (X[f] > b)).to_numpy()
    return {
        "score": p,
        "low": lo,
        "high": hi,
        "category": categorise(p, bundle["cuts"]),
        "outside_training_range": outside,
    }


def contributions(bundle: dict, df: pd.DataFrame, top: int = 5) -> list[dict]:
    """How the average score of these rows changes when one feature is reset to its training median."""
    X = matrix(df, bundle["features"])
    base = bundle["model"].predict_proba(X)[:, 1].mean()
    out = []
    season = [f for f in bundle["features"] if f in SEASON]  # two columns, one idea, so they are reset together
    for group in [[f] for f in bundle["features"] if f not in SEASON] + ([season] if season else []):
        Z, f = X.copy(), group[0]
        for g in group:
            Z[g] = bundle["medians"][g]
        one = group != season
        out.append(
            {
                "feature": f if one else "season",
                "label": label(f) if one else "Time of year",
                "value": round(float(X[f].mean()), 3) if one else None,
                "typical": round(bundle["medians"][f], 3) if one else None,
                "effect": round(float(base - bundle["model"].predict_proba(Z)[:, 1].mean()), 5),
            }
        )
    return sorted(out, key=lambda r: -abs(r["effect"]))[:top]


def save(bundle: dict, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path, compress=3)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path, sha256: str) -> dict:
    """Joblib files can run code, so only files whose hash matches the one recorded at training are opened."""
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise RuntimeError("The stored model file does not match its recorded checksum.")
    return joblib.load(path)

"""Research-only model selection, validation, calibration and promotion policy."""

from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from engines.prediction import directional_metrics
from engines.research_features import classify, feature_columns, neutral_band

DEVELOPMENT_FOLDS = (
    ("2020-03-02", "2020-09-01"),
    ("2021-02-01", "2021-08-01"),
    ("2022-01-01", "2022-07-01"),
    ("2023-01-01", "2023-07-01"),
    ("2024-01-01", "2024-07-01"),
)
FINAL_START = "2024-07-01"
FINAL_END = "2025-06-30"
ELIGIBILITY_END = "2019-12-31"
SEED = 1729
CLASSES = (0, 1, 2)
GRIDS = {
    "logistic": (0.05, 0.5),
    "xgboost": (3, 5),
    "lightgbm": (7, 15),
    "catboost": (4, 6),
    "random_forest": (4, 7),
}
BASELINES = ("prevalence", "regime_prior", "persistence")
MIN_COVERAGE = 0.10
NO_TRADE = -1


@dataclass
class Sample:
    rows: object
    x: np.ndarray
    y: np.ndarray
    known: np.ndarray


@dataclass
class Split:
    fit: Sample
    calibration: Sample
    test: Sample


def partition(panel, horizon, band_name, start, end, final=False):
    dates = np.unique(panel.loc[panel["date"] < start, "date"])
    if len(dates) < 200:
        raise ValueError("Not enough prior sessions to establish fit and calibration windows")
    calibration_start = dates[-126]
    fit_start = dates[max(0, len(dates) - 126 - 756)]
    maturity = panel[f"maturity_{horizon}"].fillna("9999-12-31")
    features = feature_columns(panel)

    def sample(select):
        rows = panel.loc[select]
        values = rows[f"target_{horizon}"].to_numpy()
        band = neutral_band(band_name, horizon, rows["atr_14"].to_numpy())
        return Sample(rows, rows[features].to_numpy(dtype="float32"), classify(values, band), np.isfinite(values))

    trade_dates = np.unique(panel.loc[panel["date"].between(start, end), "date"])
    if final:
        # Exclude the schedule tail uniformly, using date availability rather than future stock returns.
        trade_dates = trade_dates[:-horizon]
    test = panel["date"].isin(trade_dates)
    if not final:
        test &= (panel["date"] < end) & (maturity < end)
    return Split(
        sample(
            (panel["date"] >= fit_start) & (panel["date"] < calibration_start) & (maturity < calibration_start)
        ),
        sample((panel["date"] >= calibration_start) & (panel["date"] < start) & (maturity < start)),
        sample(test),
    )


def estimator(family, value):
    if family == "logistic":
        return make_pipeline(
            SimpleImputer(strategy="median", keep_empty_features=True),
            StandardScaler(),
            LogisticRegression(alpha=1 / value, max_iter=400, random_state=SEED),
        )
    if family == "random_forest":
        return RandomForestClassifier(
            n_estimators=32,
            max_depth=value,
            min_samples_leaf=80,
            max_features=0.55,
            n_jobs=2,
            random_state=SEED,
        )
    if family == "xgboost":
        from xgboost import XGBClassifier

        return XGBClassifier(
            n_estimators=64,
            max_depth=value,
            learning_rate=0.05,
            min_child_weight=30,
            objective="multi:softprob",
            tree_method="hist",
            n_jobs=2,
            random_state=SEED,
        )
    if family == "lightgbm":
        from lightgbm import LGBMClassifier

        return LGBMClassifier(
            n_estimators=64,
            num_leaves=value,
            min_child_samples=120,
            learning_rate=0.05,
            n_jobs=2,
            verbosity=-1,
            random_state=SEED,
            deterministic=True,
            force_col_wise=True,
        )
    if family == "catboost":
        from catboost import CatBoostClassifier

        return CatBoostClassifier(
            iterations=55,
            depth=value,
            learning_rate=0.075,
            l2_leaf_reg=12,
            loss_function="MultiClass",
            thread_count=2,
            random_seed=SEED,
            verbose=False,
            allow_writing_files=False,
        )
    raise ValueError(f"Unknown research model {family}")


def model_probabilities(family, value, split):
    model = estimator(family, value).fit(split.fit.x[split.fit.known], split.fit.y[split.fit.known])

    def scores(values):
        probabilities = (
            model.booster_.predict(values, num_threads=2) if family == "lightgbm" else model.predict_proba(values)
        )
        return np.log(np.clip(probabilities, 1e-6, 1))

    calibrator = LogisticRegression(alpha=10.0, max_iter=200, random_state=SEED).fit(
        scores(split.calibration.x[split.calibration.known]), split.calibration.y[split.calibration.known]
    )
    probability = np.asarray(calibrator.predict_proba(scores(split.test.x)), dtype=np.float64)
    return probability / probability.sum(axis=1, keepdims=True)


def baseline_scores(split, horizon, band_name):
    fit = split.fit
    test = split.test
    prior = np.bincount(fit.y[fit.known], minlength=3) + 1
    prior = prior / prior.sum()
    prevalence = np.tile(prior, (len(test.y), 1))
    regime_prior = prevalence.copy()
    for regime in (-1, 0, 1):
        filtered = fit.known & fit.rows["regime"].eq(regime).to_numpy()
        counts = np.bincount(fit.y[filtered], minlength=3) + 500 * prior
        regime_prior[test.rows["regime"].eq(regime).to_numpy()] = counts / counts.sum()
    band = neutral_band(band_name, horizon, test.rows["atr_14"].to_numpy())
    trailing = test.rows[f"persistence_{horizon}"].to_numpy()
    last = classify(trailing, band)
    # A softened distribution for the directional persistence rule.
    persistence = prevalence.copy()
    finite = np.isfinite(trailing)
    persistence[finite] = 0.5 * prevalence[finite] + 0.5 * np.eye(3)[last[finite]]
    return {"prevalence": prevalence, "regime_prior": regime_prior, "persistence": persistence}


def decisions(probabilities, quality, threshold, margin):
    ordered = np.sort(probabilities, axis=1)
    eligible = quality & (ordered[:, -1] >= threshold) & (ordered[:, -1] - ordered[:, -2] >= margin)
    return np.where(eligible, probabilities.argmax(axis=1), NO_TRADE)


def choose_abstention(target, probability, quality, baseline):
    trials = []
    for threshold in (0.38, 0.42, 0.46, 0.50, 0.55, 0.60):
        for margin in (0.03, 0.08):
            actions = decisions(probability, quality, threshold, margin)
            mask = actions != NO_TRADE
            if mask.mean() >= MIN_COVERAGE:
                advantage = np.mean(actions[mask] == target[mask]) - np.mean(baseline[mask] == target[mask])
                if advantage > 0:
                    trials.append((float(advantage), float(mask.mean()), threshold, margin))
    if not trials:
        return {"threshold": 0.55, "margin": 0.08, "development_supported": False}
    _, _, threshold, margin = max(trials)
    return {"threshold": threshold, "margin": margin, "development_supported": True}


def metrics(actual, probability, actions):
    raw = probability.argmax(axis=1)
    direction = directional_metrics(actual, raw)
    retained = actions != NO_TRADE
    outcome = actual == raw
    confidence = probability.max(axis=1)
    ece = 0.0
    reliability = []
    for lower in range(10):
        assignment = np.minimum((confidence * 10).astype(int), 9) == lower
        if assignment.any():
            confidence_mean = float(confidence[assignment].mean())
            accuracy_mean = float(outcome[assignment].mean())
            count = int(assignment.sum())
            ece += count * abs(confidence_mean - accuracy_mean) / len(actual)
            reliability.append(
                {
                    "bin": lower,
                    "n": count,
                    "confidence": confidence_mean,
                    "accuracy": accuracy_mean,
                }
            )
    return {
        **direction,
        "macro_f1": float(np.mean([row["f1"] or 0 for row in direction["per_class"].values()])),
        "n": len(actual),
        "correct": int(outcome.sum()),
        "log_loss": float(log_loss(actual, probability, labels=CLASSES)),
        "brier": float(np.square(np.eye(3)[actual] - probability).sum(axis=1).mean()),
        "ece": ece,
        "reliability": reliability,
        "coverage": float(retained.mean()),
        "no_trade": int((~retained).sum()),
        "retained_accuracy": float(np.mean(actual[retained] == actions[retained])) if retained.any() else None,
    }


def development_select(panel, horizon):
    folds = [partition(panel, horizon, "legacy", *fold) for fold in DEVELOPMENT_FOLDS]
    target = np.concatenate([fold.test.y[fold.test.known] for fold in folds])
    quality = np.concatenate([fold.test.rows["quality"].to_numpy()[fold.test.known] for fold in folds])
    priors = [baseline_scores(fold, horizon, "legacy") for fold in folds]
    baselines = {
        name: np.concatenate([results[name][fold.test.known] for results, fold in zip(priors, folds, strict=True)])
        for name in BASELINES
    }
    initial_baseline = max(baselines, key=lambda name: np.mean(baselines[name].argmax(axis=1) == target))
    probabilities, hyperparameters, grid = {}, {}, {}
    for family, values in GRIDS.items():
        outcomes = []
        for value in values:
            predictions = [model_probabilities(family, value, fold)[fold.test.known] for fold in folds]
            scores = [
                float(log_loss(fold.test.y[fold.test.known], prediction, labels=CLASSES))
                for fold, prediction in zip(folds, predictions, strict=True)
            ]
            outcomes.append((float(np.mean(scores)), value, np.concatenate(predictions), scores))
        _, value, probability, _ = min(outcomes, key=lambda item: item[0])
        probabilities[family] = probability
        hyperparameters[family] = value
        grid[family] = [
            {"parameter": p, "mean_fold_loss": score, "fold_losses": losses} for score, p, _, losses in outcomes
        ]
        print(f"{horizon} sessions: selected {family}={value}", flush=True)
    probabilities["ensemble"] = np.mean(list(probabilities.values()), axis=0)
    filters = {
        name: choose_abstention(target, proba, quality, baselines[initial_baseline].argmax(axis=1))
        for name, proba in probabilities.items()
    }
    model_results = {
        name: metrics(target, proba, decisions(proba, quality, rule["threshold"], rule["margin"]))
        for name, proba in probabilities.items()
        for rule in (filters[name],)
    }
    selected = min(model_results, key=lambda name: model_results[name]["log_loss"])
    threshold_study = {}
    for band_name in ("narrow", "legacy", "wide", "volatility"):
        study = []
        for dates in DEVELOPMENT_FOLDS:
            fold = partition(panel, horizon, band_name, *dates)
            known = fold.test.known
            prior = baseline_scores(fold, horizon, band_name)
            predicted = model_probabilities("logistic", 0.05, fold)[known]
            actual = fold.test.y[known]
            study.append((actual, predicted, prior["regime_prior"][known]))
        actual, prediction, prior = (np.concatenate(parts) for parts in zip(*study, strict=True))
        threshold_study[band_name] = {
            "class_counts": np.bincount(actual, minlength=3).tolist(),
            "logistic": metrics(actual, prediction, prediction.argmax(axis=1)),
            "regime_baseline": metrics(actual, prior, prior.argmax(axis=1)),
        }
    return {
        "hyperparameters": hyperparameters,
        "grid": grid,
        "filters": filters,
        "selected": selected,
        "baseline_selection": initial_baseline,
        "models": model_results,
        "baselines": {name: metrics(target, proba, proba.argmax(axis=1)) for name, proba in baselines.items()},
        "threshold_study": threshold_study,
    }


def paired_interval(days, model_correct, baseline_correct):
    """Twenty-session block bootstrap of paired date-clustered accuracy differences."""
    unique, groups = np.unique(days, return_inverse=True)
    differences = model_correct.astype(float) - baseline_correct.astype(float)
    daily = np.bincount(groups, weights=differences)
    count = np.bincount(groups)
    width = min(20, len(unique))
    rng = np.random.default_rng(SEED)
    starts = rng.integers(0, len(unique) - width + 1, size=(2000, (len(unique) + width - 1) // width))
    indices = (starts[..., None] + np.arange(width)).reshape((len(starts), -1))[:, : len(unique)]
    samples = daily[indices].sum(axis=1) / count[indices].sum(axis=1)
    return np.quantile(samples, [0.025, 0.975]).tolist()


def promotion_checks(candidate, baselines, interval, strategy, stress, development_supported):
    best_accuracy = max(row["accuracy"] for row in baselines.values())
    return {
        "accuracy_gain_at_least_one_point": candidate["accuracy"] - best_accuracy >= 0.01,
        "paired_interval_above_zero": interval[0] > 0,
        "beats_all_baselines_on_log_loss": candidate["log_loss"] < min(r["log_loss"] for r in baselines.values()),
        "beats_all_baselines_on_brier": candidate["brier"] < min(r["brier"] for r in baselines.values()),
        "supported_abstention_and_coverage": development_supported and candidate["coverage"] >= MIN_COVERAGE,
        "positive_cost_and_stress_returns": strategy["net_return"] > 0 and stress["net_return"] > 0,
    }

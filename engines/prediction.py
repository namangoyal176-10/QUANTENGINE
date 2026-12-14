"""Purged chronological research baseline with an independent holdout."""

import hashlib
from functools import lru_cache

import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, log_loss, precision_recall_fscore_support
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from engines.indicators import technical

FEATURES = (
    "return_1",
    "return_5",
    "return_20",
    "sma20_distance",
    "ema12_distance",
    "rsi14",
    "atr14_normalized",
    "volatility_20",
    "relative_volume",
    "volume_change",
    "macd_histogram_normalized",
    "benchmark_return_20",
    "benchmark_relative_20",
    "sector_return_20",
)
CLASSES = ("bearish", "sideways", "bullish")
WARMUP = 40


def contextual_returns(rows):
    return {later.date: later.close / earlier.close - 1 for earlier, later in zip(rows, rows[20:], strict=False)}


def feature_matrix(rows, benchmark=(), sector=()):
    benchmark_returns = contextual_returns(benchmark)
    sector_returns = contextual_returns(sector)
    observations, regimes = [], []
    for index in range(WARMUP, len(rows)):
        window = rows[max(0, index - 199) : index + 1]
        candle, prior = rows[index], rows[index - 1]
        price = candle.close
        stats = technical(window, extended=True)
        return20 = price / rows[index - 20].close - 1
        reference = benchmark_returns.get(candle.date, np.nan)
        observations.append(
            [
                price / prior.close - 1,
                price / rows[index - 5].close - 1,
                return20,
                price / stats["sma20"] - 1,
                price / stats["ema12"] - 1,
                stats["rsi14"] / 100,
                stats["atr14"] / price,
                stats["volatility"],
                stats["relative_volume"],
                np.log1p(candle.volume) - np.log1p(prior.volume),
                stats["macd_histogram"] / price,
                reference,
                (1 + return20) / (1 + reference) - 1,
                sector_returns.get(candle.date, np.nan),
            ]
        )
        regime = stats["regime"]
        if stats["volatility_regime"] == "High":
            regime = "High volatility"
        if stats["liquidity_regime"] == "Low":
            regime = "Low liquidity"
        regimes.append(regime)
    return np.asarray(observations, dtype=float).reshape(-1, len(FEATURES)), regimes


def drift_report(fit, recent, feature_names):
    results = {}
    for index, name in enumerate(feature_names):
        training, latest = fit[:, index], recent[:, index]
        training, latest = training[np.isfinite(training)], latest[np.isfinite(latest)]
        if min(len(training), len(latest)) < 15:
            continue
        boundaries = np.unique(np.quantile(training, [0.2, 0.4, 0.6, 0.8]))
        if len(boundaries) < 2:
            continue
        bins = [-np.inf, *boundaries, np.inf]
        old = (np.histogram(training, bins=bins)[0] + 0.5) / (len(training) + 0.5 * (len(bins) - 1))
        new = (np.histogram(latest, bins=bins)[0] + 0.5) / (len(latest) + 0.5 * (len(bins) - 1))
        results[name] = float(np.sum((new - old) * np.log(new / old)))
    return {
        "scores": results,
        "threshold": 0.25,
        "flagged": [key for key, value in results.items() if value >= 0.25],
    }


def directional_metrics(actual, guesses):
    precision, recall, f1, support = precision_recall_fscore_support(
        actual, guesses, labels=np.arange(3), average=None, zero_division=0
    )
    return {
        "accuracy": float(np.mean(actual == guesses)),
        "balanced_accuracy": float(np.mean(recall[support > 0])),
        "confusion_matrix": confusion_matrix(actual, guesses, labels=np.arange(3)).tolist(),
        "per_class": {
            label: {
                "precision": float(precision[i]) if np.any(guesses == i) else None,
                "recall": float(recall[i]) if support[i] else None,
                "f1": float(f1[i]) if support[i] or np.any(guesses == i) else None,
                "support": int(support[i]),
            }
            for i, label in enumerate(CLASSES)
        },
    }


def holdout_policy(rows, guesses, holdout_index, horizon):
    # Signal after close, enter next open, exit at the horizon close. No overlapping positions.
    last_exit, count, multiplier = -1, 0, 1.0
    costs = 0.0015
    for offset, outcome in enumerate(guesses):
        index = holdout_index + offset
        if outcome != 2 or index < last_exit:
            continue
        exit_index = index + horizon
        multiplier *= rows[exit_index].close * (1 - costs) / (rows[index + 1].open * (1 + costs))
        last_exit, count = exit_index, count + 1
    return {"trades": count, "net_return": multiplier - 1 if count else None, "cost_bps_per_side": 15}


def model_components(algorithm):
    """Return the production estimator factory and its calibration scores."""
    if algorithm == "xgboost":
        from xgboost import XGBClassifier

        def make_model():
            return XGBClassifier(
                n_estimators=90,
                max_depth=3,
                learning_rate=0.06,
                random_state=1729,
                n_jobs=1,
                objective="multi:softprob",
                eval_metric="mlogloss",
            )

        def scores(model, values):
            return model.predict(values, output_margin=True)
    elif algorithm == "lightgbm":
        from lightgbm import LGBMClassifier

        def make_model():
            return LGBMClassifier(
                objective="multiclass",
                n_estimators=90,
                num_leaves=15,
                max_depth=4,
                learning_rate=0.06,
                random_state=1729,
                n_jobs=1,
                verbosity=-1,
            )

        def scores(model, values):
            return model.booster_.predict(values, raw_score=True, num_threads=1)
    else:

        def make_model():
            return make_pipeline(
                SimpleImputer(strategy="median", keep_empty_features=True),
                StandardScaler(),
                LogisticRegression(max_iter=400),
            )

        def scores(model, values):
            return model.decision_function(values)

    return make_model, scores


def fit_calibrated(x, y, horizon, train_end, calibration_end, make_model, scores):
    train_stop = train_end - horizon - 1
    calibration_stop = calibration_end - horizon - 1
    if len(set(y[:train_stop])) < 3 or len(set(y[train_end:calibration_stop])) < 3:
        return None
    model = make_model()
    model.fit(x[:train_stop], y[:train_stop])
    calibration_scores = scores(model, x[train_end:calibration_stop])
    calibrator = LogisticRegression(max_iter=300).fit(calibration_scores, y[train_end:calibration_stop])
    return model, calibrator


def outcome_labels(rows, horizon):
    threshold = 0.004 * np.sqrt(horizon)
    returns = np.asarray([rows[i + horizon].close / rows[i].close - 1 for i in range(WARMUP, len(rows) - horizon)])
    return np.where(returns > threshold, 2, np.where(returns < -threshold, 0, 1))


@lru_cache(maxsize=48)
def evaluate(rows, horizon, dataset_version, kind, algorithm="logistic", benchmark=(), sector=()):
    threshold = 0.004 * np.sqrt(horizon)
    model_version = f"{algorithm}-purged-v3"
    status = "INSUFFICIENT PREDICTIVE EVIDENCE"
    result = {
        "status": status,
        "probabilities": None,
        "horizon": horizon,
        "as_of": rows[-1].date,
        "dataset_version": dataset_version,
        "version": model_version,
        "algorithm": algorithm,
        "threshold_return": float(threshold),
        "validation": None,
    }
    if len(rows) < 450:
        return {**result, "reason": "The baseline needs at least 450 daily candles"}
    x, regimes = feature_matrix(rows, benchmark, sector)
    y = outcome_labels(rows, horizon)
    n = len(y)
    splits = [int(n * fraction) for fraction in (0.48, 0.58, 0.68, 0.78)]
    holdout_start = splits[-1]
    classes = np.arange(3)

    try:
        make_model, scores = model_components(algorithm)
    except (ImportError, OSError, ValueError):
        library = {"xgboost": "XGBoost", "lightgbm": "LightGBM"}.get(algorithm, algorithm)
        return {**result, "reason": f"{library} is unavailable. Check the installation and OpenMP runtime."}

    def fit(train_end, calibration_end):
        return fit_calibrated(x, y, horizon, train_end, calibration_end, make_model, scores)

    walk_forward = []
    for train_end, calibration_end, test_end in (
        (splits[0], splits[1], splits[2]),
        (splits[1], splits[2], holdout_start),
    ):
        fitted = fit(train_end, calibration_end)
        end = test_end - horizon - 1
        if fitted is not None and end > calibration_end:
            model, calibrator = fitted
            prediction = calibrator.predict_proba(scores(model, x[calibration_end:end]))
            walk_forward.append(float(log_loss(y[calibration_end:end], prediction, labels=classes)))
    fitted = fit(splits[1], holdout_start)
    if fitted is None:
        return {**result, "reason": "Training or calibration lacked an outcome class"}
    model, calibrator = fitted
    test = y[holdout_start:]
    proba = calibrator.predict_proba(scores(model, x[holdout_start:n]))
    prior = np.bincount(y[: splits[1] - horizon - 1], minlength=3)
    prior = np.tile(prior / prior.sum(), (len(test), 1))
    one_hot = np.eye(3)[test]
    holdout_loss = float(log_loss(test, proba, labels=classes))
    prior_loss = float(log_loss(test, prior, labels=classes))
    reliability = []
    for label, name in enumerate(("bearish", "sideways", "bullish")):
        for lower in np.arange(0, 1, 0.2):
            upper = lower + 0.2
            selected = (proba[:, label] >= lower) & (
                proba[:, label] <= upper if upper >= 1 else proba[:, label] < upper
            )
            if selected.any():
                reliability.append(
                    {
                        "class": name,
                        "count": int(selected.sum()),
                        "confidence": float(proba[selected, label].mean()),
                        "frequency": float(one_hot[selected, label].mean()),
                    }
                )
    guesses = proba.argmax(axis=1)
    regime_test = np.asarray(regimes[holdout_start:n])
    regime_metrics = {}
    for regime in sorted(set(regime_test)):
        match = regime_test == regime
        regime_metrics[regime] = {
            "samples": int(match.sum()),
            "accuracy": float(np.mean(guesses[match] == test[match])),
            "log_loss": float(log_loss(test[match], proba[match], labels=classes)),
        }
    training_end = splits[1] - horizon - 1
    drift = drift_report(x[:training_end], x[-60:], FEATURES)
    rng = np.random.default_rng(1729)
    importance = {}
    for index, name in enumerate(FEATURES):
        altered = x[holdout_start:n].copy()
        if np.isfinite(altered[:, index]).sum() <= 1:
            continue
        altered[:, index] = rng.permutation(altered[:, index])
        revised = calibrator.predict_proba(scores(model, altered))
        importance[name] = float(log_loss(test, revised, labels=classes) - holdout_loss)
    feature_digest = hashlib.sha256(x[:n].tobytes()).hexdigest()

    validation = {
        "samples": len(test),
        "direction": directional_metrics(test, guesses),
        "mean_holdout_confidence": float(proba.max(axis=1).mean()),
        "baseline_accuracy": float(np.mean(test == prior.argmax(axis=1))),
        "market_regimes": regime_metrics,
        "drift": drift,
        "permutation_importance": importance,
        "holdout_policy": holdout_policy(rows, guesses, holdout_start + WARMUP, horizon),
        "holdout_end": rows[n - 1 + WARMUP].date,
        "label_observed_through": rows[-1].date,
        "feature_digest": feature_digest,
        "class_support": np.bincount(test, minlength=3).tolist(),
        "passes_holdout_screen": bool(
            len(test) >= 100
            and min(np.bincount(test, minlength=3)) >= 15
            and holdout_loss < prior_loss
            and np.square(proba - one_hot).sum() < np.square(prior - one_hot).sum()
            and len(walk_forward) == 2
        ),
        "log_loss": holdout_loss,
        "baseline_log_loss": prior_loss,
        "brier": float(np.square(proba - one_hot).sum(axis=1).mean()),
        "baseline_brier": float(np.square(prior - one_hot).sum(axis=1).mean()),
        "reliability": reliability,
        "walk_forward_log_loss": walk_forward,
        "holdout_start": rows[holdout_start + WARMUP].date,
        "evaluation_id": hashlib.sha256(
            f"{dataset_version}/{rows[-1].date}/{horizon}/{model_version}/{feature_digest}".encode()
        ).hexdigest()[:16],
    }
    reason = (
        "Synthetic observations cannot validate real-market forecasts"
        if kind == "synthetic"
        else "Recent features exhibit drift; candidate probabilities are withheld"
        if drift["flagged"]
        else "Historical validation alone cannot authorize publication; independent forward validation is required"
    )
    candidate = None
    if kind != "synthetic" and validation["passes_holdout_screen"] and not drift["flagged"]:
        distribution = calibrator.predict_proba(scores(model, x[-1:]))[0]
        candidate = dict(zip(CLASSES, (float(value) for value in distribution), strict=True))
    return {**result, "validation": validation, "reason": reason, "_shadow_candidate": candidate}

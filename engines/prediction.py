"""Purged chronological research baseline with an independent holdout."""

import hashlib
from functools import lru_cache

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from engines.indicators import technical


@lru_cache(maxsize=48)
def evaluate(rows, horizon, dataset_version, kind, algorithm="logistic"):
    threshold = 0.004 * np.sqrt(horizon)
    model_version = f"{algorithm}-purged-v2"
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
    features, labels = [], []
    for i in range(32, len(rows)):
        data = technical(rows[max(0, i - 199) : i + 1])
        close = rows[i].close
        features.append(
            [
                close / rows[i - 5].close - 1,
                data["rsi14"] / 100,
                data["atr14"] / close,
                data["volatility"],
                data["relative_volume"] or 0,
                (data["ema12"] - data["ema26"]) / close,
            ]
        )
        if i + horizon < len(rows):
            future = rows[i + horizon].close / close - 1
            labels.append(2 if future > threshold else 0 if future < -threshold else 1)
    x, y = np.asarray(features), np.asarray(labels)
    n = len(y)
    splits = [int(n * fraction) for fraction in (0.48, 0.58, 0.68, 0.78)]
    holdout_start = splits[-1]
    classes = np.arange(3)

    if algorithm == "xgboost":
        try:
            from xgboost import XGBClassifier
        except (ImportError, OSError, ValueError):
            return {**result, "reason": "XGBoost is unavailable. Check the installation and OpenMP runtime."}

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
    else:

        def make_model():
            return make_pipeline(StandardScaler(), LogisticRegression(max_iter=300))

        def scores(model, values):
            return model.decision_function(values)

    def fit(train_end, calibration_end):
        train_stop = train_end - horizon
        calibration_stop = calibration_end - horizon
        if len(set(y[:train_stop])) < 3 or len(set(y[train_end:calibration_stop])) < 3:
            return None
        model = make_model()
        model.fit(x[:train_stop], y[:train_stop])
        calibration_scores = scores(model, x[train_end:calibration_stop])
        calibrator = LogisticRegression(max_iter=300).fit(calibration_scores, y[train_end:calibration_stop])
        return model, calibrator

    walk_forward = []
    for train_end, calibration_end, test_end in (
        (splits[0], splits[1], splits[2]),
        (splits[1], splits[2], holdout_start),
    ):
        fitted = fit(train_end, calibration_end)
        end = test_end - horizon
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
    prior = np.bincount(y[: splits[1] - horizon], minlength=3)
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
    validation = {
        "samples": len(test),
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
        "holdout_start": rows[holdout_start + 32].date,
        "evaluation_id": hashlib.sha256(
            f"{dataset_version}/{rows[-1].date}/{horizon}/{model_version}".encode()
        ).hexdigest()[:16],
    }
    reason = (
        "Synthetic observations cannot validate real-market forecasts"
        if kind == "synthetic"
        else "Forward model review and drift monitoring are pending; candidate probabilities are withheld"
    )
    return {**result, "validation": validation, "reason": reason}

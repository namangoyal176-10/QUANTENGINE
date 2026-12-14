"""Bounded nested selection and probability ensembles for the private research worker."""

import numpy as np
import optuna
from scipy.optimize import minimize
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC

from engines.prediction_research import estimator
from engines.research_features import neutral_band

FAMILIES = (
    "logistic",
    "random_forest",
    "extra_trees",
    "xgboost",
    "lightgbm",
    "catboost",
    "linear_svm",
    "ridge_return",
)
SPACE = {
    "logistic": (0.05, 0.5),
    "random_forest": (4, 7),
    "extra_trees": (5, 8),
    "xgboost": (3, 5),
    "lightgbm": (7, 15),
    "catboost": (4, 6),
    "linear_svm": (0.01, 0.1),
    "ridge_return": (30, 300),
}
SEED = 1729
CLASSES = (0, 1, 2)
SPLITS = {
    "early": ("2004-07-01", "2005-01-01"),
    "middle": ("2005-01-01", "2005-07-01"),
    "outer_a": ("2005-07-01", "2006-01-01"),
    "outer_b": ("2006-01-01", "2007-01-01"),
}


def model_for(family, setting):
    if family == "extra_trees":
        return ExtraTreesClassifier(
            n_estimators=28,
            max_depth=setting,
            min_samples_leaf=70,
            max_features=0.65,
            n_jobs=2,
            random_state=SEED,
        )
    if family == "linear_svm":
        learner = LinearSVC(C=setting, dual=False, max_iter=1200, random_state=SEED)
    elif family == "ridge_return":
        learner = Ridge(alpha=setting)
    else:
        return estimator(family, setting)
    return make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler(), learner)


def fit_predict(family, setting, split, columns=None, explain=False):
    columns = slice(None) if columns is None else columns
    fit, cal, scored = split.fit, split.calibration, split.test
    sampled = np.flatnonzero(fit.known)
    if len(sampled) > 15000:
        sampled = sampled[np.linspace(0, len(sampled) - 1, 15000, dtype=int)]
    learner = model_for(family, setting)
    y = fit.y[sampled]
    if family == "ridge_return":
        label = next(name for name in fit.rows if name.startswith("target_") and name.endswith("_used"))
        y = fit.rows[label].to_numpy()[sampled]
    learner.fit(fit.x[sampled][:, columns], y)

    def scores(x):
        if family == "linear_svm":
            return learner.decision_function(x)
        if family == "ridge_return":
            return learner.predict(x)[:, None] / 0.01
        probabilities = (
            learner.booster_.predict(x, num_threads=2) if family == "lightgbm" else learner.predict_proba(x)
        )
        return np.log(np.clip(probabilities, 1e-7, 1))

    calibrator = LogisticRegression(alpha=5.0, max_iter=250, random_state=SEED).fit(
        scores(cal.x[cal.known][:, columns]),
        cal.y[cal.known],
    )
    probabilities = np.asarray(calibrator.predict_proba(scores(scored.x[:, columns])), dtype=np.float64)
    shap = None
    if explain and family == "xgboost":
        import xgboost as xgb

        sample = scored.x[np.linspace(0, len(scored.x) - 1, min(256, len(scored.x)), dtype=int), columns]
        contributions = learner.get_booster().predict(xgb.DMatrix(sample), pred_contribs=True, strict_shape=True)
        shap = np.abs(contributions[:, :, :-1]).mean(axis=(0, 1)).tolist()
    return probabilities / probabilities.sum(axis=1, keepdims=True), shap


def study(family, folds):
    """Exactly two predefined Optuna trials, selected by independent inner-fold log loss."""
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    search = optuna.create_study(sampler=optuna.samplers.GridSampler({"setting": list(SPACE[family])}, seed=SEED))

    def objective(trial):
        param = trial.suggest_categorical("setting", SPACE[family])
        scores = []
        for fold in folds:
            probability, _ = fit_predict(family, param, fold)
            valid = fold.test.known
            scores.append(float(log_loss(fold.test.y[valid], probability[valid], labels=CLASSES)))
        trial.set_user_attr("folds", scores)
        return float(np.mean(scores))

    search.optimize(objective, n_trials=2, catch=())
    return search.best_params["setting"], [
        {"setting": t.params["setting"], "loss": t.value, "folds": t.user_attrs["folds"]} for t in search.trials
    ]


def stacked_weights(actual, forecasts):
    # Optimize a regularized simplex only on predictions from unseen outer folds.
    n = forecasts.shape[0]
    start = np.full(n, 1 / n)
    realized = forecasts[:, np.arange(len(actual)), actual]

    def objective(weights):
        return -np.log(np.clip(weights @ realized, 1e-12, 1)).mean() + 0.015 * np.square(weights - start).sum()

    answer = minimize(
        objective,
        start,
        method="SLSQP",
        bounds=[(0, 1)] * n,
        constraints=[{"type": "eq", "fun": lambda weights: weights.sum() - 1}],
        options={"maxiter": 80, "ftol": 1e-8},
    )
    weights = answer.x if answer.success else start
    return (weights * 0.8 + start * 0.2).tolist()


def adaptive_weights(actual, forecasts, regimes):
    overall = stacked_weights(actual, forecasts)
    by_regime = {}
    for key in (-1, 0, 1):
        selected = regimes == key
        if selected.sum() >= 300:
            fitted = stacked_weights(actual[selected], forecasts[:, selected])
            by_regime[str(key)] = ((np.asarray(overall) + fitted) / 2).tolist()
    return {"global": overall, "regimes": by_regime}


def ensemble(forecasts, regimes, weights, adaptive=False):
    result = np.tensordot(weights["global"], forecasts, axes=1)
    if adaptive:
        for key, setting in weights["regimes"].items():
            selected = regimes == int(key)
            result[selected] = np.tensordot(setting, forecasts[:, selected], axes=1)
    return result


def target_study(split, horizon, columns):
    predictions, _ = fit_predict("logistic", SPACE["logistic"][0], split, columns)
    samples = split.test
    actual = samples.y[samples.known]
    predicted = predictions[samples.known]
    baseline = np.bincount(split.fit.y[split.fit.known], minlength=3).argmax()
    return {
        "samples": len(actual),
        "class_counts": np.bincount(actual, minlength=3).tolist(),
        "accuracy": float(np.mean(predicted.argmax(axis=1) == actual)),
        "baseline": float(np.mean(actual == baseline)),
        "loss": float(log_loss(actual, predicted, labels=CLASSES)),
        "band_at_2pct_atr": float(neutral_band("volatility", horizon, 0.02)),
    }

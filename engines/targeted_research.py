"""Five-session research candidates fitted and assessed on chronologically separated blocks."""

import itertools
from dataclasses import dataclass

import numpy as np
from scipy.special import softmax
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from engines.prediction_research import (
    NO_TRADE,
    baseline_scores,
    decisions,
    metrics,
    paired_interval,
    partition,
)
from engines.research_features import feature_columns

HORIZON = 5
ELIGIBILITY_END = "2011-12-31"
FOLDS = (("2012-01-01", "2013-01-01"), ("2013-01-01", "2014-01-01"), ("2014-01-01", "2015-01-01"))
SEED = 1729
CORE = (
    "momentum_1",
    "momentum_5",
    "momentum_20",
    "sma_20",
    "ema_12",
    "ema_26",
    "rsi_14",
    "atr_14",
    "macd_histogram",
    "volatility_20",
    "relative_volume",
    "distance_from_support_20",
    "distance_from_resistance_20",
    "nifty_20",
    "nifty_volatility",
    "regime",
    "stock_relative_nifty",
    "sector_relative_nifty",
    "stock_relative_sector",
    "momentum_rank",
    "sector_momentum_rank",
)
GRIDS = {
    "random_forest": [
        {"depth": depth, "leaf": leaf, "group": group}
        for (depth, leaf), group in itertools.product(((4, 100), (7, 65)), ("core", "full"))
    ],
    "ridge_return": [{"alpha": alpha} for alpha in (30, 300)],
    "adaptive_return": [{"leaves": leaves} for leaves in (7, 15)],
    "cross_sectional_rank": [{"leaves": leaves} for leaves in (7, 15)],
}
THRESHOLDS = (0.34, 0.38, 0.42, 0.46, 0.50, 0.55, 0.60)
MARGINS = (0.02, 0.05, 0.08, 0.12)


@dataclass
class FittedCandidate:
    family: str
    model: object
    mapper: object
    method: str
    columns: list[int]

    def score(self, sample):
        matrix = sample.x[:, self.columns]
        if self.family == "random_forest":
            fitted = self.model.predict_proba(matrix)
            values = np.log(np.clip(fitted, 1e-7, 1))
            spread = fitted[:, 2] - fitted[:, 0]
        else:
            fitted = (
                self.model.booster_.predict(matrix, num_threads=2)
                if self.family == "cross_sectional_rank"
                else self.model.predict(matrix)
            )
            spread = fitted
            values = fitted[:, None]
        if self.method == "temperature":
            probability = softmax(values / self.mapper, axis=1)
        elif self.method == "raw":
            probability = fitted
        else:
            probability = self.mapper.predict_proba(values)
        estimated_return = spread
        if self.family == "adaptive_return":
            estimated_return = spread * risk_scale(sample.rows)
        probability = np.asarray(probability, np.float64)
        return probability / probability.sum(axis=1, keepdims=True), spread, estimated_return


def risk_scale(rows):
    return np.maximum(rows["atr_14"].to_numpy(), 0.004) * np.sqrt(HORIZON)


def fit_models(family, args, split, features, calibrations=None):
    fit, cal = split.fit, split.calibration
    columns = (
        [features.index(name) for name in CORE] if args.get("group") == "core" else list(range(len(features)))
    )
    x_fit = fit.x[fit.known][:, columns]
    x_cal = cal.x[cal.known][:, columns]
    outcomes = fit.rows.loc[fit.known, "target_5"].to_numpy()
    if family == "random_forest":
        model = RandomForestClassifier(
            n_estimators=36,
            max_depth=args["depth"],
            min_samples_leaf=args["leaf"],
            max_features=0.60,
            n_jobs=2,
            random_state=SEED,
        ).fit(x_fit, fit.y[fit.known])
        scores = np.log(np.clip(model.predict_proba(x_cal), 1e-7, 1))
    elif family == "ridge_return":
        model = make_pipeline(
            SimpleImputer(strategy="median", keep_empty_features=True),
            StandardScaler(),
            Ridge(alpha=args["alpha"]),
        ).fit(x_fit, outcomes)
        scores = model.predict(x_cal)[:, None]
    elif family == "adaptive_return":
        model = HistGradientBoostingRegressor(
            max_leaf_nodes=args["leaves"],
            max_iter=60,
            learning_rate=0.06,
            min_samples_leaf=100,
            l2_regularization=3.0,
            early_stopping=False,
            random_state=SEED,
        ).fit(x_fit, outcomes / risk_scale(fit.rows.loc[fit.known]))
        scores = model.predict(x_cal)[:, None]
    else:
        from lightgbm import LGBMRanker

        dates = fit.rows.loc[fit.known, "date"]
        values = fit.rows.loc[fit.known, "target_5"]
        pct_rank = values.groupby(dates).rank(pct=True).to_numpy()
        relevance = np.minimum(np.floor(pct_rank * 5), 4).astype(int)
        groups = dates.groupby(dates, sort=False).size().to_list()
        model = LGBMRanker(
            objective="lambdarank",
            n_estimators=55,
            num_leaves=args["leaves"],
            min_child_samples=100,
            n_jobs=2,
            learning_rate=0.06,
            verbosity=-1,
            force_col_wise=True,
            deterministic=True,
            random_state=SEED,
        ).fit(x_fit, relevance, group=groups)
        scores = model.booster_.predict(x_cal, num_threads=2)[:, None]
    if family != "random_forest":
        # Put return predictions on a useful scale for the regularized calibrator.
        scale = max(float(np.std(scores)), 1e-6)
        mapper = LogisticRegression(alpha=10, max_iter=300).fit(scores / scale, cal.y[cal.known])
        mapper.coef_ /= scale
        return {"multinomial": FittedCandidate(family, model, mapper, "multinomial", columns)}
    methods = calibrations or ("raw", "temperature", "multinomial")
    result = {}
    for method in methods:
        mapper = None
        if method == "temperature":
            mapper = min(
                (0.7, 1.0, 1.3, 1.7, 2.2, 3.0),
                key=lambda t: log_loss(cal.y[cal.known], softmax(scores / t, axis=1), labels=[0, 1, 2]),
            )
        if method == "multinomial":
            mapper = LogisticRegression(alpha=10, max_iter=300).fit(scores, cal.y[cal.known])
        result[method] = FittedCandidate(family, model, mapper, method, columns)
    return result


def opportunity(sample):
    rows = sample.rows
    relative = rows["stock_relative_sector"].fillna(rows["stock_relative_nifty"]).to_numpy()
    momentum = rows["momentum_20"].to_numpy()
    strength = rows["sector_relative_nifty"].fillna(0).to_numpy()
    return relative + 0.25 * strength + 0.25 * momentum


def coverage_study(y, proba, quality, base):
    output = []
    raw = proba.argmax(axis=1)
    ordered = np.sort(proba, axis=1)
    for threshold, margin in itertools.product(THRESHOLDS, MARGINS):
        action = decisions(proba, quality, threshold, margin)
        selected = action != NO_TRADE
        accuracy = float(np.mean(raw[selected] == y[selected])) if selected.any() else None
        reference = float(np.mean(base[selected] == y[selected])) if selected.any() else None
        output.append(
            {
                "threshold": threshold,
                "margin": margin,
                "coverage": float(selected.mean()),
                "accuracy": accuracy,
                "baseline": reference,
                "excess": None if accuracy is None else accuracy - reference,
                "quality_veto": int((~quality).sum()),
                "confidence_veto": int((quality & (ordered[:, -1] < threshold)).sum()),
                "margin_veto": int(
                    (quality & (ordered[:, -1] >= threshold) & ((ordered[:, -1] - ordered[:, -2]) < margin)).sum()
                ),
            }
        )
    return output


def select_gate(study):
    eligible = [r for r in study if r["coverage"] >= 0.10 and (r["excess"] or 0) > 0]
    if not eligible:
        return {"threshold": 0.55, "margin": 0.08, "supported": False}
    best = max(eligible, key=lambda r: (r["excess"], r["coverage"]))
    return {"threshold": best["threshold"], "margin": best["margin"], "supported": True}


def ranking_metrics(frame, values):
    groups = frame.assign(score=values).groupby("date", sort=True)
    correlations, spreads = [], []
    for _, rows in groups:
        if len(rows) < 6 or rows["score"].nunique() < 2 or rows["target_5"].nunique() < 2:
            continue
        correlations.append(float(spearmanr(rows["score"], rows["target_5"]).statistic))
        ordered = rows.sort_values(["score", "symbol"])
        spreads.append(float(ordered["target_5"].iloc[-3:].mean() - ordered["target_5"].iloc[:3].mean()))
    return {
        "sessions": len(correlations),
        "mean_spearman": float(np.mean(correlations)) if correlations else None,
        "top_bottom_spread": float(np.mean(spreads)) if spreads else None,
    }


def train_candidates(panel, folds=FOLDS):
    trials = [partition(panel, HORIZON, "legacy", *fold) for fold in folds]
    features = feature_columns(panel)
    target = np.concatenate([s.test.y[s.test.known] for s in trials])
    quality = np.concatenate([s.test.rows["quality"].to_numpy()[s.test.known] for s in trials])
    priors = [baseline_scores(s, HORIZON, "legacy") for s in trials]
    combined_prior = {
        key: np.concatenate([p[key][s.test.known] for p, s in zip(priors, trials, strict=True)])
        for key in priors[0]
    }
    strongest = max(combined_prior, key=lambda key: np.mean(combined_prior[key].argmax(axis=1) == target))
    reference = combined_prior[strongest].argmax(axis=1)
    candidates = {}
    for family, grid in GRIDS.items():
        variants = []
        for config in grid:
            forecasts = {}
            for split in trials:
                fitted = fit_models(family, config, split, features)
                for calibrator, model in fitted.items():
                    forecasts.setdefault(calibrator, []).append(model.score(split.test)[0][split.test.known])
            for calibrator, predictions in forecasts.items():
                losses = [
                    float(log_loss(s.test.y[s.test.known], p, labels=[0, 1, 2]))
                    for s, p in zip(trials, predictions, strict=True)
                ]
                variants.append(
                    {
                        "config": config,
                        "calibration": calibrator,
                        "fold_losses": losses,
                        "mean_loss": float(np.mean(losses)),
                        "probability": np.concatenate(predictions),
                    }
                )
        best = min(variants, key=lambda variant: variant["mean_loss"])
        proba = best["probability"]
        study = coverage_study(target, proba, quality, reference)
        gate = select_gate(study)
        candidates[family] = {
            "config": best["config"],
            "calibration": best["calibration"],
            "coverage": study,
            "gate": gate,
            "development": metrics(target, proba, decisions(proba, quality, gate["threshold"], gate["margin"])),
            "grid": [{key: value for key, value in item.items() if key != "probability"} for item in variants],
        }
        print(f"Development evaluated {family} ({len(variants)} variants)", flush=True)
    picked = min(candidates, key=lambda key: candidates[key]["development"]["log_loss"])
    selected = candidates["random_forest"]
    bands = {}
    for band in ("legacy", "wide", "volatility"):
        records = []
        for boundaries in folds:
            split = partition(panel, HORIZON, band, *boundaries)
            fitted = fit_models("random_forest", selected["config"], split, features, (selected["calibration"],))
            predicted = fitted[selected["calibration"]].score(split.test)[0][split.test.known]
            base = baseline_scores(split, HORIZON, band)
            records.append(
                (
                    split.test.y[split.test.known],
                    predicted,
                    base["prevalence"][split.test.known],
                    base["regime_prior"][split.test.known],
                )
            )
        observed, score, prevalence, regime = map(np.concatenate, zip(*records, strict=True))
        bands[band] = {
            "classes": np.bincount(observed, minlength=3).tolist(),
            "model": metrics(observed, score, score.argmax(axis=1)),
            "prevalence": metrics(observed, prevalence, prevalence.argmax(axis=1)),
            "regime_prior": metrics(observed, regime, regime.argmax(axis=1)),
        }
    return {"candidates": candidates, "selected": picked, "development_baseline": strongest, "bands": bands}


def release(metrics_row, baselines, interval, gate, paper, stress, sector_paper):
    return {
        "credible_accuracy_gain": metrics_row["accuracy"] - max(m["accuracy"] for m in baselines.values()) >= 0.01
        and interval[0] > 0,
        "proper_scores": all(
            metrics_row[key] < min(m[key] for m in baselines.values()) for key in ("log_loss", "brier")
        ),
        "coverage": gate["supported"]
        and metrics_row["coverage"] >= 0.10
        and (metrics_row["matched_excess"] or 0) > 0,
        "trading": paper["net_return"] > max(0, sector_paper["net_return"])
        and stress["net_return"] > 0
        and paper["max_drawdown"] <= sector_paper["max_drawdown"],
        "verified_membership_and_adjustments": False,
    }


def compare_candidates(split, manifest, features):
    test = split.test
    actual = test.y[test.known]
    quality = test.rows["quality"].to_numpy()
    statistical = baseline_scores(split, HORIZON, "legacy")
    priors = {
        key: metrics(actual, value[test.known], value[test.known].argmax(axis=1))
        for key, value in statistical.items()
    }
    strongest = max(priors, key=lambda key: priors[key]["accuracy"])
    comparison = statistical[strongest].argmax(axis=1)[test.known]
    result, scored = {}, {}
    rows = test.rows.loc[test.known]
    for name, choice in manifest["candidates"].items():
        method = choice["calibration"]
        model = fit_models(name, choice["config"], split, features, (method,))[method]
        proba, ranking, predicted_return = model.score(test)
        gate = choice["gate"]
        action = decisions(proba, quality, gate["threshold"], gate["margin"])
        accepted = action[test.known] != NO_TRADE
        row = metrics(actual, proba[test.known], action[test.known])
        accuracy = float(np.mean(actual[accepted] == comparison[accepted])) if accepted.any() else None
        row["matched_baseline"] = accuracy
        row["matched_excess"] = None if accuracy is None else row["retained_accuracy"] - accuracy
        row["paired_interval"] = paired_interval(
            rows["date"].to_numpy(), proba[test.known].argmax(axis=1) == actual, comparison == actual
        )
        row["ranking"] = ranking_metrics(rows, ranking[test.known])
        row["coverage_study"] = coverage_study(actual, proba[test.known], quality[test.known], comparison)
        row["regimes"] = {
            str(regime): metrics(actual[mask], proba[test.known][mask], action[test.known][mask])
            for regime in (-1, 0, 1)
            if (mask := rows["regime"].eq(regime).to_numpy()).any()
        }
        if name in {"ridge_return", "adaptive_return"}:
            row["regression"] = regression_error(rows["target_5"].to_numpy(), predicted_return[test.known])
        result[name] = row
        scored[name] = (action, ranking)
    historical_mean = float(split.fit.rows.loc[split.fit.known, "target_5"].mean())
    returns = rows["target_5"].to_numpy()
    stat_regression = {
        name: regression_error(returns, value) for name, value in (("zero", 0), ("fit_mean", historical_mean))
    }
    for name, prob in statistical.items():
        action = prob.argmax(axis=1)
        scored[name] = (np.where(quality, action, NO_TRADE), prob[:, 2] - prob[:, 0])
    momentum = opportunity(test)
    scored["sector_momentum"] = (np.where(quality & (momentum > 0), 2, NO_TRADE), momentum)
    return {
        "candidates": result,
        "baselines": priors,
        "best_baseline": strongest,
        "regression_baselines": stat_regression,
        "momentum_ranking": ranking_metrics(rows, momentum[test.known]),
        "n_scored": len(actual),
        "n_unscorable": int((~test.known).sum()),
    }, scored


def regression_error(actual, estimate):
    error = actual - estimate
    return {"mae": float(np.abs(error).mean()), "rmse": float(np.sqrt(np.square(error).mean()))}

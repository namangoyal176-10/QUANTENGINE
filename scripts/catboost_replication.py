"""Development-only threshold freeze, forensic replay, and isolated CatBoost replication."""

import argparse
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression

from engines.advanced_candidates import SPLITS, model_for
from engines.advanced_decisions import paper_test
from engines.advanced_features import panel_from_history
from engines.prediction_research import Split, baseline_scores, partition
from engines.research_features import feature_columns
from scripts.advanced_market_archive import collect
from scripts.research_prediction_data import UNIVERSE, write_private
from scripts.run_advanced_study import protocol

THRESHOLDS = tuple(value / 100 for value in range(50, 96, 5))
FLOORS = (0.05, 0.10, 0.20, 0.30)
REPLICATION_START = "2009-01-01"
REPLICATION_END = "2010-12-31"
SEED = 1729
CLASSES = ("SELL", "HOLD", "BUY")
OLD_COHORT = {symbol for symbols in UNIVERSE.values() for symbol in symbols}
ROOT = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(Path(path).read_bytes())


def code_stamp():
    paths = (
        "scripts/catboost_replication.py",
        "engines/advanced_features.py",
        "engines/advanced_candidates.py",
        "engines/prediction_research.py",
        "engines/advanced_decisions.py",
    )
    return {path: sha((ROOT / path).read_bytes()) for path in paths}


class CatBoostModel(NamedTuple):
    learner: object
    calibrator: LogisticRegression

    def predict(self, matrix):
        probabilities = self.calibrator.predict_proba(catboost_scores(self.learner, matrix))
        values = np.asarray(probabilities, dtype=np.float64)
        return values / values.sum(axis=1, keepdims=True)


def catboost_scores(learner, values):
    return np.log(np.clip(learner.predict_proba(values), 1e-7, 1))


def train(split, setting):
    fit, calibration = split.fit, split.calibration
    rows = np.flatnonzero(fit.known)
    if len(rows) > 15000:
        rows = rows[np.linspace(0, len(rows) - 1, 15000, dtype=int)]
    learner = model_for("catboost", setting).fit(fit.x[rows], fit.y[rows])
    calibrator = LogisticRegression(alpha=5.0, max_iter=250, random_state=SEED).fit(
        catboost_scores(learner, calibration.x[calibration.known]),
        calibration.y[calibration.known],
    )
    return CatBoostModel(learner, calibrator)


def date_bootstrap(calendar, selected_dates, hits, baseline=None):
    if not len(selected_dates):
        return None
    calendar = np.asarray(calendar)
    inverse = np.searchsorted(calendar, selected_dates)
    count = np.bincount(inverse, minlength=len(calendar))
    successes = np.bincount(inverse, weights=hits, minlength=len(calendar))
    if baseline is not None:
        successes -= np.bincount(inverse, weights=baseline, minlength=len(calendar))
    width = min(20, len(calendar))
    generator = np.random.default_rng(SEED)
    blocks = (len(calendar) + width - 1) // width
    locations = generator.integers(0, len(calendar) - width + 1, size=(2000, blocks))
    sample = (locations[..., None] + np.arange(width)).reshape(2000, -1)[:, : len(calendar)]
    totals = count[sample].sum(axis=1)
    valid = totals > 0
    rates = successes[sample].sum(axis=1)[valid] / totals[valid]
    return (
        {
            "low": float(np.quantile(rates, 0.025)),
            "high": float(np.quantile(rates, 0.975)),
            "valid_replicates": int(valid.sum()),
            "days": len(np.unique(selected_dates)),
        }
        if len(rates)
        else None
    )


def threshold_row(threshold, actual, probabilities, eligible, dates, priors):
    guesses = probabilities.argmax(axis=1)
    chosen = eligible & (probabilities.max(axis=1) >= threshold)
    hits = guesses[chosen] == actual[chosen]
    n = len(hits)
    selected_dates = dates[chosen]
    clock = np.unique(dates)
    return {
        "threshold": threshold,
        "n": n,
        "correct": int(hits.sum()),
        "incorrect": n - int(hits.sum()),
        "coverage": n / len(actual),
        "accuracy": float(hits.mean()) if n else None,
        "predicted": np.bincount(guesses[chosen], minlength=3).tolist(),
        "observed": np.bincount(actual[chosen], minlength=3).tolist(),
        "class_correct": np.bincount(guesses[chosen][hits], minlength=3).tolist(),
        "interval": date_bootstrap(clock, selected_dates, hits),
        "baselines": {
            key: {
                "correct": int(ref.sum()),
                "accuracy": float(ref.mean()) if n else None,
                "difference_interval": date_bootstrap(clock, selected_dates, hits, baseline=ref),
            }
            for key, probability in priors.items()
            for ref in [probability[chosen].argmax(axis=1) == actual[chosen]]
        },
    }


def frozen_rules(rows):
    def qualifies(row):
        return (
            row["n"] >= 100
            and row["interval"] is not None
            and row["interval"]["days"] >= 20
            and row["interval"]["low"] >= 0.8
            and all(s["accuracy"] < row["accuracy"] for s in row["baselines"].values())
        )

    viable = [row for row in rows if qualifies(row) and row["coverage"] >= 0.05]
    rule = max(viable, key=lambda row: row["coverage"]) if viable else None
    floors = {}
    for floor in FLOORS:
        eligible = [row for row in rows if row["coverage"] >= floor]
        best = max(eligible, key=lambda row: (row["accuracy"], row["coverage"])) if eligible else None
        floors[str(floor)] = best["threshold"] if best else None
    return {
        "selected": rule["threshold"] if rule else 0.80,
        "eligible": bool(rule),
        "coverage_experiments": floors,
    }


def merge(prefix, suffix):
    source = {}
    for name, values in prefix["series"].items():
        extra = suffix["series"].get(name, {"rows": []})["rows"]
        if extra and values["rows"] and extra[0]["date"] <= values["rows"][-1]["date"]:
            raise ValueError("Overlapping provider candles")
        source[name] = {**values, "rows": values["rows"] + extra}
    return {**prefix, "series": source, "end": suffix["end"]}


def chronology(split):
    return {
        "fit_start": str(split.fit.rows["date"].min()),
        "fit_last": str(split.fit.rows["date"].max()),
        "fit_last_maturity_with_embargo": str(split.fit.rows["maturity_1"].max()),
        "calibration_start": str(split.calibration.rows["date"].min()),
        "calibration_last": str(split.calibration.rows["date"].max()),
        "calibration_last_maturity_with_embargo": str(split.calibration.rows["maturity_1"].max()),
    }


def fit_frozen(snapshot, original):
    panel, _, _ = panel_from_history(snapshot)
    split = partition(panel, 1, "legacy", "2007-01-01", "2008-12-31", final=True)
    dates = chronology(split)
    if (
        not dates["fit_last_maturity_with_embargo"] < dates["calibration_start"]
        or not dates["calibration_last_maturity_with_embargo"] < "2007-01-01"
    ):
        raise ValueError("Frozen training labels overlap a calibration or evaluation boundary")
    setting = original["horizons"]["1"]["candidates"]["catboost"]
    return train(split, setting), split


def freeze(development, original):
    if sha(development) != original["development_sha256"] or protocol() != original["protocol"]:
        raise ValueError("Original advanced development executable or data differs from its manifest")
    snapshot = json.loads(development)
    panel, _, _ = panel_from_history(snapshot)
    if panel["date"].max() > "2006-12-29":
        raise ValueError("Development cutoff crossed")
    observed, calculated, eligible, dates = [], [], [], []
    priors = {}
    for fold in ("outer_a", "outer_b"):
        split = partition(panel, 1, "legacy", *SPLITS[fold])
        trials = original["horizons"]["1"]["nested_trials"]["catboost"][fold]
        setting = min(trials, key=lambda trial: trial["loss"])["setting"]
        mask = split.test.known
        fitted = train(split, setting)
        observed.append(split.test.y[mask])
        calculated.append(fitted.predict(split.test.x)[mask])
        eligible.append(split.test.rows["quality"].to_numpy()[mask])
        dates.append(split.test.rows["date"].to_numpy()[mask])
        for key, values in baseline_scores(split, 1, "legacy").items():
            priors.setdefault(key, []).append(values[mask])
    arrays = [np.concatenate(container) for container in (observed, calculated, eligible, dates)]
    bases = {key: np.concatenate(parts) for key, parts in priors.items()}
    curve = [threshold_row(t, *arrays, bases) for t in THRESHOLDS]
    return {
        "development_sha256": sha(development),
        "code": code_stamp(),
        "curve": curve,
        "rules": frozen_rules(curve),
        "protocol": original["protocol"],
        "replication": [REPLICATION_START, REPLICATION_END],
        "request": {
            key: value
            for key, value in original["request"].items()
            if key in original["eligible"] or not value["sector"]
        },
        "symbols": sorted(set(original["eligible"]) - OLD_COHORT),
    }


def historic_analysis(prefix, evaluation, original, freeze_spec, context=None, audit=False):
    from catboost import Pool

    snapshot = merge(merge(prefix, context), evaluation) if context else merge(prefix, evaluation)
    panel, assets, benchmark = panel_from_history(snapshot)
    fitted, fitting = fit_frozen(prefix, original)
    train_panel, _, _ = panel_from_history(prefix)
    if feature_columns(panel) != feature_columns(train_panel):
        raise ValueError("Feature schema changed since training")
    start, end = evaluation["begin"], evaluation["end"]
    split = partition(panel, 1, "legacy", start, end, final=True)
    test = split.test
    observation_pool = np.ones(len(test.y), dtype=bool)
    if not audit:
        observation_pool = test.rows["symbol"].isin(freeze_spec["symbols"]).to_numpy()
    selected = observation_pool & test.known
    sample = test.rows.loc[selected]
    all_probabilities = fitted.predict(test.x)
    actual, probabilities = test.y[selected], all_probabilities[selected]
    quality = sample["quality"].to_numpy()
    dates = sample["date"].to_numpy()
    base = {
        key: values[selected]
        for key, values in baseline_scores(Split(fitting.fit, fitting.calibration, test), 1, "legacy").items()
    }
    thresholds = (
        [0.8, 0.9]
        if audit
        else sorted(
            {
                freeze_spec["rules"]["selected"],
                0.80,
                *(t for t in freeze_spec["rules"]["coverage_experiments"].values() if t is not None),
            }
        )
    )
    results = []
    for t in thresholds:
        row = threshold_row(t, actual, probabilities, quality, dates, base)
        valid = observation_pool & test.rows["quality"].to_numpy() & (all_probabilities.max(axis=1) >= t)
        buys = test.rows.assign(
            allowed=valid & (all_probabilities.argmax(axis=1) == 2), strength=all_probabilities[:, 2]
        )
        trades = buys.loc[buys["allowed"]].sort_values(
            ["date", "strength", "symbol"], ascending=[True, False, True]
        )
        signals = trades.groupby("date").head(3).groupby("symbol")["date"].agg(set).to_dict()
        sleeves = (
            assets if audit else {symbol: assets[symbol] for symbol in freeze_spec["symbols"] if symbol in assets}
        )
        row["paper"] = paper_test(sleeves, signals, start, end, 1)
        row["stress"] = paper_test(sleeves, signals, start, end, 1, slippage=0.002, lag=2)
        results.append(row)
    extra = {}
    if audit:
        accept = quality & (probabilities.max(axis=1) >= 0.80)
        yhat = probabilities.argmax(axis=1)
        annotated = sample.assign(accepted=accept, correct=yhat == actual).loc[accept]
        groups = {
            "date": annotated.groupby("date"),
            "quarter": annotated.groupby(
                annotated["date"].str[:4]
                + "-Q"
                + ((annotated["date"].str[5:7].astype(int) - 1) // 3 + 1).astype(str)
            ),
            "regime": annotated.groupby("regime"),
            "high_vol": annotated.groupby("high_vol"),
        }
        extra["conditions"] = {
            field: {str(k): [len(group), int(group["correct"].sum())] for k, group in groupby}
            for field, groupby in groups.items()
        }
        cube = fitted.learner.get_feature_importance(
            data=Pool(test.x[selected][accept]), type="ShapValues", thread_count=2
        )
        contribution = cube[np.arange(int(accept.sum())), yhat[accept], :-1]
        good = (yhat == actual)[accept]
        extra["shap"] = {
            group: sorted(
                zip(feature_columns(panel), np.abs(contribution[mask]).mean(axis=0).tolist(), strict=True),
                key=lambda row: row[1],
                reverse=True,
            )[:10]
            for group, mask in (("correct", good), ("incorrect", ~good))
            if mask.any()
        }
        assert results[0]["correct"] == 122 and results[0]["n"] == 129, (
            "Original CatBoost result did not reproduce"
        )
    else:
        extra["cohort"] = sorted(set(sample["symbol"]))
    return {
        "period": [start, end],
        "observations": len(actual),
        "overall_accuracy": float(np.mean(probabilities.argmax(axis=1) == actual)),
        "overall_correct": int(np.sum(probabilities.argmax(axis=1) == actual)),
        "baseline_accuracy": {key: float(np.mean(value.argmax(axis=1) == actual)) for key, value in base.items()},
        "calibration": chronology(fitting),
        "benchmark_return": float(benchmark.loc[start:end].iloc[-1] / benchmark.loc[start:end].iloc[0] - 1),
        "thresholds": results,
        **extra,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "acquire", "audit", "replicate", "artifact"))
    parser.add_argument("--development", type=Path, required=True)
    parser.add_argument("--original", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--history", type=Path)
    parser.add_argument("--context", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    dev = args.development.read_bytes()
    original = load(args.original)
    if args.phase == "freeze":
        if args.manifest.exists():
            parser.error("The study is already frozen")
        write_private(args.manifest, freeze(dev, original))
        return
    manifest = load(args.manifest)
    if manifest["code"] != code_stamp() or manifest["development_sha256"] != sha(dev):
        parser.error("The frozen research source or development snapshot changed")
    if args.phase == "acquire":
        token = os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"]
        write_private(args.output, collect(manifest["request"], token, REPLICATION_START, REPLICATION_END))
        return
    previous = json.loads(dev)
    if args.phase == "artifact":
        model, split = fit_frozen(previous, original)
        with os.fdopen(os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
            # Store a plain tuple so another external worker can read the artifact.
            joblib.dump((model.learner, model.calibrator, chronology(split)), file)
        return
    supplied = args.history.read_bytes()
    if args.phase == "audit":
        receipt = load(args.original.with_suffix(".receipt.json"))
        if receipt["manifest"] != sha(args.original.read_bytes()) or receipt["holdout"] != sha(supplied):
            parser.error("The original final receipt does not match the replay")
    if args.phase == "replicate":
        if args.output.exists():
            parser.error("The independent study is already scored")
        write_private(
            args.manifest.with_suffix(".receipt.json"),
            {
                "manifest": sha(args.manifest.read_bytes()),
                "evaluation": sha(supplied),
                "issued_at": datetime.now().astimezone().isoformat(),
            },
        )
    result = historic_analysis(
        previous,
        json.loads(supplied),
        original,
        manifest,
        context=load(args.context) if args.context else None,
        audit=args.phase == "audit",
    )
    write_private(args.output, result)


if __name__ == "__main__":
    main()

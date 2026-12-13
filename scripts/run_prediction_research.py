"""Freeze NSE research candidates from development data; then score a separate holdout once."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from engines.prediction_research import (
    DEVELOPMENT_FOLDS,
    ELIGIBILITY_END,
    FINAL_END,
    FINAL_START,
    GRIDS,
    baseline_scores,
    decisions,
    development_select,
    metrics,
    model_probabilities,
    paired_interval,
    partition,
    promotion_checks,
)
from engines.research_features import HORIZONS, build_panel
from engines.research_trading import portfolio
from scripts.research_prediction_data import REFERENCE, write_private

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL_FILES = (
    "scripts/run_prediction_research.py",
    "scripts/research_prediction_data.py",
    "engines/prediction_research.py",
    "engines/prediction.py",
    "engines/research_features.py",
    "engines/research_trading.py",
    "apps/api/requirements-research.txt",
)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def protocol():
    return {name: sha((ROOT / name).read_bytes()) for name in PROTOCOL_FILES}


def history_signature(snapshot):
    return {
        symbol: sha(
            json.dumps(
                [row for row in entry.get("rows", []) if row["date"] < FINAL_START],
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        )
        for symbol, entry in snapshot["series"].items()
    }


def tune(snapshot):
    if snapshot["end"] >= FINAL_START or any(
        row["date"] >= FINAL_START for hist in snapshot["series"].values() for row in hist.get("rows", [])
    ):
        raise ValueError("Development input contains the reserved final partition")
    panel, stocks, _, omitted = build_panel(snapshot, REFERENCE, ELIGIBILITY_END)
    if len(stocks) < 30:
        raise ValueError("The research panel needs at least 30 eligible stocks")
    print(f"Development cohort: {len(stocks)} stocks, {len(panel)} feature rows", flush=True)
    return {
        "protocol": protocol(),
        "development_signatures": history_signature(snapshot),
        "stocks": sorted(stocks),
        "omitted": omitted,
        "final_start": FINAL_START,
        "final_end": FINAL_END,
        "development_folds": DEVELOPMENT_FOLDS,
        "horizons": {str(horizon): development_select(panel, horizon) for horizon in HORIZONS},
    }


def evaluate_horizon(panel, stocks, horizon, selection):
    split = partition(panel, horizon, "legacy", FINAL_START, FINAL_END, final=True)
    test = split.test
    quality = test.rows["quality"].to_numpy()
    actual = test.y[test.known]
    dates = test.rows["date"].to_numpy()[test.known]
    regimes = test.rows["regime"].to_numpy()[test.known]
    priors = baseline_scores(split, horizon, "legacy")
    baseline = {
        name: metrics(actual, values[test.known], values[test.known].argmax(axis=1))
        for name, values in priors.items()
    }
    strongest = max(baseline, key=lambda key: baseline[key]["accuracy"])
    picked = selection["selected"]
    probability = {
        model: model_probabilities(model, selection["hyperparameters"][model], split) for model in GRIDS
    }
    probability["ensemble"] = np.mean(list(probability.values()), axis=0)
    model_results = {}
    for family, values in {**priors, **probability}.items():
        rule = selection["filters"].get(family)
        actions = decisions(values, quality, rule["threshold"], rule["margin"]) if rule else values.argmax(axis=1)
        account = metrics(actual, values[test.known], actions[test.known])
        order_signals = test.rows.loc[(actions == 2) & quality, ["symbol", "date"]]
        signals = order_signals.groupby("symbol")["date"].agg(set).to_dict()
        strategy = portfolio(stocks, signals, FINAL_START, FINAL_END, horizon)
        stress = portfolio(stocks, signals, FINAL_START, FINAL_END, horizon, slippage=0.002)
        account.update(
            {
                "strategy": strategy,
                "stress": stress,
                "filter": rule,
                "regime_accuracy": {
                    name: {
                        "n": int(mask.sum()),
                        "accuracy": float(np.mean(values[test.known][mask].argmax(axis=1) == actual[mask])),
                    }
                    for regime, name in ((-1, "bearish"), (0, "sideways"), (1, "bullish"))
                    if (mask := regimes == regime).any()
                },
            }
        )
        model_results[family] = account
    selected = model_results[picked]
    research_baseline = selection["baseline_selection"]
    correct = probability[picked][test.known].argmax(axis=1) == actual
    intervals = {
        name: paired_interval(dates, correct, values[test.known].argmax(axis=1) == actual)
        for name, values in priors.items()
    }
    checks = promotion_checks(
        selected,
        baseline,
        intervals[strongest],
        selected["strategy"],
        selected["stress"],
        selection["filters"][picked]["development_supported"],
    )
    # Provider data and the current instrument master cannot establish historical membership.
    checks["verified_point_in_time_universe_and_adjustments"] = False
    counts = np.bincount(actual, minlength=3).tolist()
    return {
        "selected": picked,
        "strongest_accuracy_baseline": strongest,
        "development_accuracy_baseline": research_baseline,
        "intervals": intervals,
        "checks": checks,
        "promotable": all(checks.values()),
        "results": model_results,
        "class_counts": counts,
        "first_signal": str(dates.min()),
        "last_signal": str(dates.max()),
        "unscorable_signals": int((~test.known).sum()),
        "large_outcome_moves": int(np.sum(np.abs(test.rows[f"target_{horizon}"].to_numpy()[test.known]) >= 0.35)),
    }


def final(snapshot, manifest):
    if protocol() != manifest["protocol"]:
        raise ValueError("Research executable or parameters changed after freeze")
    if snapshot["end"] != FINAL_END or history_signature(snapshot) != manifest["development_signatures"]:
        raise ValueError("Provider pre-holdout history differs from the frozen development snapshot")
    # Preserve the scope and reference availability known at freeze.
    panel, stocks, index, omitted = build_panel(snapshot, REFERENCE, ELIGIBILITY_END)
    if sorted(stocks) != manifest["stocks"] or index.index[-1] != FINAL_END:
        raise ValueError("Final history has changed the frozen cohort or does not reach the study end")
    rows = {}
    for horizon in HORIZONS:
        rows[str(horizon)] = evaluate_horizon(panel, stocks, horizon, manifest["horizons"][str(horizon)])
        print(f"Scored final {horizon}-session forecasts using the frozen manifest", flush=True)
    first = index.loc[FINAL_START:FINAL_END].iloc[0]
    return {
        "historical_sessions": len(index),
        "data_start": index.index[0],
        "data_end": index.index[-1],
        "stocks": manifest["stocks"],
        "sectors": sorted({snapshot["series"][s]["sector"] for s in stocks}),
        "reference_failures": omitted,
        "nifty_price_return_close_to_close": float(index.loc[FINAL_END] / first - 1),
        "horizons": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("tune", "final"))
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.phase == "tune":
        if args.manifest.exists():
            parser.error("The manifest already exists")
        write_private(args.manifest, tune(json.loads(args.snapshot.read_text())))
        return
    if args.output is None or args.output.exists():
        parser.error("Provide a new --output path for final scoring")
    manifest_data = args.manifest.read_bytes()
    snapshot_data = args.snapshot.read_bytes()
    receipt = args.manifest.with_suffix(".scoring-receipt.json")
    write_private(
        receipt,
        {
            "frozen_manifest_sha256": sha(manifest_data),
            "final_snapshot_sha256": sha(snapshot_data),
            "output": args.output.name,
        },
    )
    result = final(json.loads(snapshot_data), json.loads(manifest_data))
    write_private(args.output, result)


if __name__ == "__main__":
    main()

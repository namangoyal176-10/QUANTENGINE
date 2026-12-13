"""Run a bounded nested development study and lock a one-time, independent holdout."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from engines.advanced_candidates import (
    FAMILIES,
    SPLITS,
    adaptive_weights,
    ensemble,
    fit_predict,
    study,
    target_study,
)
from engines.advanced_decisions import confidence_table, paper_test, research_actions
from engines.advanced_features import panel_from_history
from engines.prediction_research import baseline_scores, metrics, paired_interval, partition
from engines.research_features import HORIZONS, feature_columns
from scripts.advanced_market_archive import DEV_END, TEST_END, TEST_START
from scripts.research_prediction_data import write_private

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "scripts/run_advanced_study.py",
    "scripts/advanced_market_archive.py",
    "engines/advanced_features.py",
    "engines/advanced_candidates.py",
    "engines/advanced_decisions.py",
    "engines/research_features.py",
    "engines/prediction_research.py",
    "engines/research_trading.py",
)
OUTER = (("early", "middle", "outer_a"), ("middle", "outer_a", "outer_b"))
SELECTIONS = (*FAMILIES, "equal_weight", "stacked", "adaptive")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def protocol():
    return {name: digest((ROOT / name).read_bytes()) for name in FILES}


def make_split(panel, horizon, band, start, end, final=False):
    split = partition(panel, horizon, band, start, end, final=final)
    split.fit.rows = split.fit.rows.assign(**{f"target_{horizon}_used": split.fit.rows[f"target_{horizon}"]})
    return split


def add_ensembles(probs, regimes, weights):
    pool = np.stack([probs[key] for key in FAMILIES])
    return {
        **probs,
        "equal_weight": np.mean(pool, axis=0),
        "stacked": ensemble(pool, regimes, weights),
        "adaptive": ensemble(pool, regimes, weights, adaptive=True),
    }


def develop_horizon(panel, horizon):
    splits = {key: make_split(panel, horizon, "legacy", *dates) for key, dates in SPLITS.items()}
    names = feature_columns(panel)
    forecast, choices, grid, outer_trials = {}, {}, {}, {}
    valid = [splits["outer_a"].test.known, splits["outer_b"].test.known]
    held = [splits["outer_a"].test, splits["outer_b"].test]
    actual = np.concatenate([s.y[mask] for s, mask in zip(held, valid, strict=True)])
    regimes = np.concatenate([s.rows["regime"].to_numpy()[mask] for s, mask in zip(held, valid, strict=True)])
    importance = None
    for family in FAMILIES:
        forecasts = []
        outer_trials[family] = {}
        for first, second, outside in OUTER:
            parameter, trial_log = study(family, [splits[first], splits[second]])
            estimate, shap = fit_predict(family, parameter, splits[outside], explain=(outside == "outer_b"))
            forecasts.append(estimate[splits[outside].test.known])
            outer_trials[family][outside] = trial_log
            if shap is not None:
                importance = sorted(zip(names, shap, strict=True), key=lambda item: item[1], reverse=True)[:12]
        forecast[family] = np.concatenate(forecasts)
        choices[family], grid[family] = study(family, [splits["outer_a"], splits["outer_b"]])
        print(f"{horizon} sessions: nested validation complete for {family}", flush=True)
    weights = adaptive_weights(actual, np.stack([forecast[key] for key in FAMILIES]), regimes)
    scores = {
        key: metrics(actual, probability, probability.argmax(axis=1))
        for key, probability in add_ensembles(forecast, regimes, weights).items()
    }
    # The meta-model is assessed separately on the reserved holdout; this is a development selection score.
    selected = min(scores, key=lambda key: scores[key]["log_loss"])
    reduced = [
        i
        for i, name in enumerate(names)
        if not name.startswith(("fib_", "index_"))
        and name
        not in {
            "candle_body",
            "upper_wick",
            "adx",
            "bollinger_z",
            "daily_vwap_proxy_distance",
            "liquidity_proxy",
        }
    ]
    outer = splits["outer_b"]
    ablation = {
        "full": target_study(outer, horizon, None),
        "reduced": target_study(outer, horizon, reduced),
        "wide": target_study(make_split(panel, horizon, "wide", *SPLITS["outer_b"]), horizon, None),
        "volatility": target_study(make_split(panel, horizon, "volatility", *SPLITS["outer_b"]), horizon, None),
    }
    return {
        "candidates": choices,
        "search": grid,
        "nested_trials": outer_trials,
        "weights": weights,
        "development": scores,
        "selected": selected,
        "ablation": ablation,
        "shap": importance,
    }


def pick_signals(test, values, labels):
    ranked = test.rows.assign(value=values[:, 2] - values[:, 0], label=labels)
    ranked = ranked.loc[ranked["label"].isin(("BUY", "STRONG BUY")) & ranked["quality"]]
    return (
        ranked.sort_values(["date", "value", "symbol"], ascending=[True, False, True])
        .groupby("date", sort=False)
        .head(3)
        .groupby("symbol")["date"]
        .agg(set)
        .to_dict()
    )


def final_horizon(panel, assets, horizon, manifest):
    split = make_split(panel, horizon, "legacy", TEST_START, TEST_END, final=True)
    test = split.test
    known = test.known
    y = test.y[known]
    quality = test.rows["quality"].to_numpy()
    raw = {key: fit_predict(key, setting, split)[0] for key, setting in manifest["candidates"].items()}
    models = add_ensembles(raw, test.rows["regime"].to_numpy(), manifest["weights"])
    baselines = baseline_scores(split, horizon, "legacy")
    best = max(baselines, key=lambda key: np.mean(baselines[key][known].argmax(axis=1) == y))
    base_correct = baselines[best][known].argmax(axis=1) == y
    rows = {}
    for key, values in {**baselines, **models}.items():
        probs = values[known]
        validation = metrics(y, probs, probs.argmax(axis=1))
        labels = research_actions(values, quality, validated=True)
        trades = pick_signals(test, values, labels)
        raw_trades = pick_signals(test, values, np.asarray(["SELL", "HOLD", "BUY"])[values.argmax(axis=1)])
        validation.update(
            {
                "thresholds": confidence_table(probs, y, quality[known]),
                "actions": {
                    name: int((labels[known] == name).sum())
                    for name in ("STRONG BUY", "BUY", "HOLD", "SELL", "STRONG SELL", "NO TRADE")
                },
                "interval": paired_interval(
                    test.rows["date"].to_numpy()[known], probs.argmax(axis=1) == y, base_correct
                ),
                "paper": paper_test(assets, trades, TEST_START, TEST_END, horizon),
                "stress": paper_test(assets, trades, TEST_START, TEST_END, horizon, slippage=0.002, lag=2),
                "ungated_paper": paper_test(assets, raw_trades, TEST_START, TEST_END, horizon),
                "regimes": {
                    str(regime): {
                        "n": int(mask.sum()),
                        "accuracy": float(np.mean(probs[mask].argmax(axis=1) == y[mask])),
                    }
                    for regime in (-1, 0, 1)
                    if (mask := test.rows["regime"].to_numpy()[known] == regime).any()
                },
                "conditions": {
                    field: {
                        "n": int(mask.sum()),
                        "accuracy": float(np.mean(probs[mask].argmax(axis=1) == y[mask])),
                    }
                    for field in ("high_vol", "low_vol", "strong_momentum", "correction")
                    if (mask := test.rows[field].to_numpy()[known] == 1).any()
                },
            }
        )
        rows[key] = validation
    picked = rows[manifest["selected"]]
    checks = {
        "credible_accuracy_gain": picked["accuracy"] >= rows[best]["accuracy"] + 0.01
        and picked["interval"][0] > 0,
        "proper_scores": all(
            picked[key] < min(rows[name][key] for name in baselines) for key in ("brier", "log_loss")
        ),
        "coverage": 1 - picked["actions"]["NO TRADE"] / len(y) >= 0.1,
        "net_and_stress_positive": picked["paper"]["net_return"] > 0 and picked["stress"]["net_return"] > 0,
        "verified_historical_universe_and_adjustments": False,
        "prospective_validation": False,
    }
    return {
        "selected": manifest["selected"],
        "best_baseline": best,
        "scored": len(y),
        "unscorable": int((~known).sum()),
        "threshold_rule_confidence": 0.6,
        "checks": checks,
        "eligible": all(checks.values()),
        "rows": rows,
    }


def tune(raw):
    snapshot = json.loads(raw)
    if snapshot["end"] != DEV_END or any(
        row["date"] > DEV_END for item in snapshot["series"].values() for row in item["rows"]
    ):
        raise ValueError("Development includes data past the locked training deadline")
    panel, stocks, dates = panel_from_history(snapshot)
    print(f"Development: {len(stocks)} eligible stocks and {len(dates)} index sessions", flush=True)
    if len(stocks) < 25:
        raise ValueError("The early authorized history cannot support the predefined minimum 25 equities")
    return {
        "protocol": protocol(),
        "development_sha256": digest(raw),
        "holdout": [TEST_START, TEST_END],
        "request": snapshot["request"],
        "eligible": sorted(stocks),
        "horizons": {str(horizon): develop_horizon(panel, horizon) for horizon in HORIZONS},
    }


def final(dev, holdout, manifest):
    if holdout["begin"] != TEST_START or holdout["end"] != TEST_END:
        raise ValueError("Unexpected final calendar")
    if any(
        not TEST_START <= row["date"] <= TEST_END for item in holdout["series"].values() for row in item["rows"]
    ):
        raise ValueError("The final file includes candles outside its allowed window")
    combined = {
        **dev,
        "series": {
            key: {**item, "rows": item["rows"] + holdout["series"][key]["rows"]}
            for key, item in dev["series"].items()
        },
    }
    panel, assets, market = panel_from_history(combined)
    if sorted(assets) != manifest["eligible"]:
        raise ValueError("The training universe changed")
    return {
        "holdout": manifest["holdout"],
        "requested_stocks": sum(bool(s["sector"]) for s in dev["series"].values()),
        "development_stocks": sum(bool(s["sector"] and s["rows"]) for s in dev["series"].values()),
        "holdout_stocks": sum(bool(s["sector"] and s["rows"]) for s in holdout["series"].values()),
        "eligible": len(assets),
        "sectors": int(panel["sector"].nunique()),
        "development_stock_bars": sum(len(s["rows"]) for s in dev["series"].values() if s["sector"]),
        "holdout_stock_bars": sum(len(s["rows"]) for s in holdout["series"].values() if s["sector"]),
        "references": {
            s: [len(v["rows"]), len(holdout["series"][s]["rows"])]
            for s, v in dev["series"].items()
            if not v["sector"]
        },
        "market_holdout_return": float(
            market.loc[TEST_START:TEST_END].iloc[-1] / market.loc[TEST_START:TEST_END].iloc[0] - 1
        ),
        "holdout_sessions": len(market.loc[TEST_START:TEST_END]),
        "horizons": {
            str(horizon): final_horizon(panel, assets, horizon, manifest["horizons"][str(horizon)])
            for horizon in HORIZONS
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("tune", "final"))
    parser.add_argument("development", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--holdout", type=Path)
    parser.add_argument("--result", type=Path)
    args = parser.parse_args()
    dev = args.development.read_bytes()
    if args.phase == "tune":
        if args.manifest.exists():
            parser.error("Use a new manifest for development tuning")
        write_private(args.manifest, tune(dev))
        return
    manifest_bytes = args.manifest.read_bytes()
    manifest = json.loads(manifest_bytes)
    if digest(dev) != manifest["development_sha256"] or manifest["protocol"] != protocol():
        parser.error("The frozen development data or code changed")
    holdout = args.holdout.read_bytes()
    if args.result.exists():
        parser.error("Final result already exists")
    write_private(
        args.manifest.with_suffix(".receipt.json"),
        {"manifest": digest(manifest_bytes), "holdout": digest(holdout)},
    )
    write_private(args.result, final(json.loads(dev), json.loads(holdout), manifest))


if __name__ == "__main__":
    main()

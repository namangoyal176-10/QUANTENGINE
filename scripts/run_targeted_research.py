"""Tune, score once, and independently retrain versioned research-only candidates."""

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path

import joblib
import numpy as np

from engines.prediction_research import partition
from engines.research_features import build_panel, feature_columns
from engines.research_trading import portfolio
from engines.targeted_research import (
    ELIGIBILITY_END,
    FOLDS,
    compare_candidates,
    fit_models,
    release,
    train_candidates,
)
from scripts.research_prediction_data import REFERENCE, write_private
from scripts.targeted_research_data import DEV_END, FINAL_END, FINAL_START, combine

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "docs/targeted-prediction-protocol.md",
    "engines/targeted_research.py",
    "engines/research_features.py",
    "engines/prediction_research.py",
    "engines/research_trading.py",
    "scripts/run_targeted_research.py",
    "scripts/targeted_research_data.py",
    "scripts/research_prediction_data.py",
    "apps/api/requirements-research.txt",
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def protocol():
    return {name: digest((ROOT / name).read_bytes()) for name in FILES}


def data_panel(snapshot):
    return build_panel(snapshot, REFERENCE, ELIGIBILITY_END)


def tune(snapshot, data_digest):
    if snapshot["end"] != str(DEV_END) or any(
        candle["date"] > str(DEV_END) for item in snapshot["series"].values() for candle in item["rows"]
    ):
        raise ValueError("Only pre-holdout candles may enter the development stage")
    panel, stocks, benchmark, omitted = data_panel(snapshot)
    if len(stocks) < 30:
        raise ValueError("Fewer than 30 symbols have sufficient pre-development history")
    print(f"Development: {len(stocks)} stocks, {len(benchmark)} time steps, {len(panel)} feature rows", flush=True)
    return {
        "protocol": protocol(),
        "development_sha256": data_digest,
        "final_start": str(FINAL_START),
        "final_end": str(FINAL_END),
        "stocks": sorted(stocks),
        "omitted": omitted,
        "folds": FOLDS,
        **train_candidates(panel),
    }


def top_signals(test, action, score):
    picks = test.rows.assign(action=action, score=score)
    buy = picks.loc[picks["action"].eq(2) & np.isfinite(picks["score"])]
    ordered = buy.sort_values(["date", "score", "symbol"], ascending=[True, False, True])
    return ordered.groupby("date", sort=False).head(3).groupby("symbol")["date"].agg(set).to_dict()


def evaluate(development, holdout, manifest):
    panel, stocks, benchmark, omitted = data_panel(combine(development, holdout))
    if sorted(stocks) != manifest["stocks"] or benchmark.index[-1] != str(FINAL_END):
        raise ValueError("The combined feed does not match the frozen universe and dates")
    split = partition(panel, 5, "legacy", str(FINAL_START), str(FINAL_END), final=True)
    results, signals = compare_candidates(split, manifest, feature_columns(panel))
    strategies = {}
    for model, (action, score) in signals.items():
        cohort = top_signals(split.test, action, score)
        strategies[model] = {
            "base": portfolio(stocks, cohort, str(FINAL_START), str(FINAL_END), 5),
            "stress": portfolio(stocks, cohort, str(FINAL_START), str(FINAL_END), 5, slippage=0.002),
        }
        print(f"Holdout scored {model}", flush=True)
    selected = manifest["selected"]
    current = results["candidates"][selected]
    checks = release(
        current,
        results["baselines"],
        current["paired_interval"],
        manifest["candidates"][selected]["gate"],
        strategies[selected]["base"],
        strategies[selected]["stress"],
        strategies["sector_momentum"]["base"],
    )
    return {
        **results,
        "strategies": strategies,
        "checks": checks,
        "promotable": all(checks.values()),
        "selected": selected,
        "stocks": sorted(stocks),
        "omitted": omitted,
        "sessions": len(benchmark.loc[str(FINAL_START) : str(FINAL_END)]),
        "first_signal": str(split.test.rows["date"].min()),
        "last_signal": str(split.test.rows["date"].max()),
        "sectors": sorted(panel["sector"].unique().tolist()),
        "invalid_provider_bars": {s: h["invalid"] for s, h in holdout["series"].items() if h["invalid"]},
        "missing_holdout_series": [s for s, h in holdout["series"].items() if h["status"] != "OK"],
    }


def retrain(snapshot, manifest, root, as_of, data_digest, manifest_digest):
    # A scheduler can invoke this monthly with a fresh authorized snapshot. Artifacts never enter app serving.
    identity = digest(
        f"{as_of}/{data_digest}/{manifest_digest}/{digest(json.dumps(protocol(), sort_keys=True).encode())}".encode()
    )[:20]
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder = root / identity
    if (folder / "metadata.json").is_file():
        return identity
    folder.mkdir(mode=0o700)
    cropped = {
        **snapshot,
        "end": as_of,
        "series": {
            key: {**item, "rows": [r for r in item["rows"] if r["date"] <= as_of]}
            for key, item in snapshot["series"].items()
        },
    }
    panel, _, prices, _ = data_panel(cropped)
    actual_asof = str(prices.index[-1])
    split = partition(panel, 5, "legacy", actual_asof, actual_asof)
    # partition supplies an empty scoring sample by design. Training uses matured fit/calibration only.
    features = feature_columns(panel)
    stored = {}
    for family, selection in manifest["candidates"].items():
        method = selection["calibration"]
        fitted = fit_models(family, selection["config"], split, features, (method,))[method]
        artifact = folder / f"{family}.joblib"
        with os.fdopen(os.open(artifact, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600), "wb") as stream:
            joblib.dump(fitted, stream)
        stored[family] = {
            "file": artifact.name,
            "sha256": digest(artifact.read_bytes()),
            "spec": selection["config"],
            "calibration": method,
        }
    write_private(
        folder / "metadata.json",
        {
            "version": identity,
            "state": "research-only",
            "as_of": actual_asof,
            "fit_last_signal": str(split.fit.rows["date"].max()),
            "calibration_last_signal": str(split.calibration.rows["date"].max()),
            "protocol": protocol(),
            "source_sha256": data_digest,
            "manifest_sha256": manifest_digest,
            "libraries": {
                name: importlib.metadata.version(name) for name in ("scikit-learn", "pandas", "numpy", "lightgbm")
            },
            "features": features,
            "models": stored,
        },
    )
    return identity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="phase", required=True)
    for phase in ("tune", "final", "retrain"):
        command = commands.add_parser(phase)
        command.add_argument("development", type=Path)
        command.add_argument("manifest", type=Path)
        if phase == "final":
            command.add_argument("holdout", type=Path)
            command.add_argument("result", type=Path)
        if phase == "retrain":
            command.add_argument("registry", type=Path)
            command.add_argument("--as-of", required=True)
    args = parser.parse_args()
    dev_bytes = args.development.read_bytes()
    development = json.loads(dev_bytes)
    dev_digest = digest(dev_bytes)
    if args.phase == "tune":
        write_private(args.manifest, tune(development, dev_digest))
        return
    manifest_bytes = args.manifest.read_bytes()
    manifest = json.loads(manifest_bytes)
    if manifest["protocol"] != protocol():
        parser.error("The source or research protocol has changed since freeze")
    if args.phase == "retrain":
        # Reserving the current experiment's test period also applies to retraining.
        if str(FINAL_START) <= args.as_of <= str(FINAL_END):
            parser.error("The research holdout cannot be used for a model-registry retraining run")
        print(
            f"Saved research-only candidate version {retrain(development, manifest, args.registry, args.as_of, dev_digest, digest(manifest_bytes))}"
        )
        return
    if dev_digest != manifest["development_sha256"]:
        parser.error("The development snapshot differs from the frozen manifest")
    if args.result.exists():
        parser.error("The final result already exists")
    holdout_bytes = args.holdout.read_bytes()
    holdout = json.loads(holdout_bytes)
    combine(development, holdout)
    write_private(
        args.manifest.with_suffix(".receipt.json"),
        {
            "manifest_sha256": digest(manifest_bytes),
            "holdout_sha256": digest(holdout_bytes),
            "result": args.result.name,
        },
    )
    write_private(args.result, evaluate(development, holdout, manifest))


if __name__ == "__main__":
    main()

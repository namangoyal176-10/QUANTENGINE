"""Out-of-sample evaluation of the existing QuantEngine daily classifiers."""

from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from sklearn.metrics import log_loss

from engines.prediction import (
    WARMUP,
    directional_metrics,
    feature_matrix,
    fit_calibrated,
    model_components,
    outcome_labels,
)

ALGORITHMS = ("logistic", "xgboost", "lightgbm")
HORIZONS = (1, 5, 20)
FOLD_STARTS = ("2025-07-01", "2025-10-01", "2026-01-01", "2026-04-01", "2026-07-01", "2026-10-01")
CONFIDENCE = 0.55
CALIBRATION_SIZE = 100
CAPITAL = 100_000
ALLOCATION = 0.25
FEE = 0.001
SLIPPAGE = 0.0005


@dataclass
class Fold:
    start: str
    index: np.ndarray
    actual: np.ndarray
    probabilities: np.ndarray
    prior: np.ndarray
    persistence: np.ndarray
    calibration_span: int


def walk_forward(rows, features, horizon, algorithm):
    """Freeze each quarter's fit using labels mature before the quarter started."""
    feature_dates = [row.date for row in rows[WARMUP:]]
    actual = outcome_labels(rows, horizon)
    make_model, scores = model_components(algorithm)
    edges = [bisect_left(feature_dates, day, hi=len(actual)) for day in FOLD_STARTS] + [len(actual)]
    folds = []
    for day, start, end in zip(FOLD_STARTS, edges, edges[1:], strict=False):
        if start >= end:
            raise ValueError(f"Insufficient test rows for {day}")
        fitted = None
        # Expand the calibration window using only earlier observations if a class is absent.
        for calibration_span in range(CALIBRATION_SIZE, start - horizon - 180, 20):
            train_end = start - calibration_span
            fitted = fit_calibrated(features, actual, horizon, train_end, start, make_model, scores)
            if fitted is not None:
                break
        if fitted is None:
            raise ValueError(f"A required outcome class was missing before {day}")
        model, calibrator = fitted
        probability = calibrator.predict_proba(scores(model, features[start:end]))
        counts = np.bincount(actual[: train_end - horizon - 1], minlength=3)
        index = np.arange(start + WARMUP, end + WARMUP)
        # The same price band applied to the last fully realized horizon.
        recent = np.asarray([rows[i].close / rows[i - horizon].close - 1 for i in index])
        band = 0.004 * np.sqrt(horizon)
        persistence = np.where(recent > band, 2, np.where(recent < -band, 0, 1))
        folds.append(
            Fold(day, index, actual[start:end], probability, counts / counts.sum(), persistence, calibration_span)
        )
    return folds


def trades(rows, entry_signals, horizon, start, end):
    """Enter at the next open and mark each cash-funded long sleeve to market daily."""
    cash, position, profits, curve = float(CAPITAL), None, [], {}
    for index in range(start, end + 1):
        candle = rows[index]
        if position is None and index - 1 in entry_signals and index - 1 + horizon <= end:
            price = candle.open * (1 + SLIPPAGE) * (1 + FEE)
            shares = min(int(cash * ALLOCATION / price), rows[index - 1].volume // 100)
            if shares:
                basis = price * shares
                cash -= basis
                position = (index - 1 + horizon, shares, basis)
        if position and index == position[0]:
            _, shares, basis = position
            proceeds = shares * candle.close * (1 - SLIPPAGE) * (1 - FEE)
            cash += proceeds
            profits.append(proceeds - basis)
            position = None
        curve[candle.date] = cash + (position[1] * candle.close if position else 0)
    return curve, profits


def summarize_portfolio(sleeves, calendar):
    sleeves = list(sleeves)
    initial = len(sleeves) * CAPITAL
    peak = end = initial
    drawdown = 0
    last = [CAPITAL] * len(sleeves)
    for day in calendar:
        for index, (curve, _) in enumerate(sleeves):
            last[index] = curve.get(day, last[index])
        end = sum(last)
        peak = max(peak, end)
        drawdown = max(drawdown, 1 - end / peak)
    profits = [pnl for _, stock_profits in sleeves for pnl in stock_profits]
    wins = sum(pnl > 0 for pnl in profits)
    return {
        "trades": len(profits),
        "wins": wins,
        "win_rate": wins / len(profits) if profits else None,
        "net_return": end / initial - 1,
        "max_drawdown": drawdown,
    }


def summarize_predictions(actual, probabilities, baseline, persistence):
    guesses = probabilities.argmax(axis=1)
    confidence = probabilities.max(axis=1)
    retained = confidence >= CONFIDENCE
    correct = guesses == actual
    reliability = []
    for lower, upper in zip(np.linspace(0, 1, 11)[:-1], np.linspace(0, 1, 11)[1:], strict=True):
        mask = (confidence >= lower) & ((confidence < upper) if upper < 1 else (confidence <= upper))
        if mask.any():
            reliability.append(
                {
                    "lower": float(lower),
                    "upper": float(upper),
                    "samples": int(mask.sum()),
                    "confidence": float(confidence[mask].mean()),
                    "accuracy": float(correct[mask].mean()),
                }
            )
    directions = directional_metrics(actual, guesses)
    result = {
        **directions,
        "macro_f1": float(np.mean([point["f1"] or 0 for point in directions["per_class"].values()])),
        "samples": len(actual),
        "correct": int(correct.sum()),
        "incorrect": int((~correct).sum()),
        "retained": int(retained.sum()),
        "retained_correct": int((correct & retained).sum()),
        "withheld": int((~retained).sum()),
        "baseline_correct": int((actual == baseline.argmax(axis=1)).sum()),
        "baseline_accuracy": float(np.mean(actual == baseline.argmax(axis=1))),
        "persistence_accuracy": float(np.mean(actual == persistence)),
        "retained_baseline_correct": int(((actual == baseline.argmax(axis=1)) & retained).sum()),
        "mean_confidence": float(confidence.mean()),
        "ece": sum(b["samples"] * abs(b["confidence"] - b["accuracy"]) for b in reliability) / len(actual),
        "reliability": reliability,
    }
    for name, distribution in (("", probabilities), ("baseline_", baseline)):
        result[f"{name}log_loss"] = float(log_loss(actual, distribution, labels=[0, 1, 2]))
        result[f"{name}brier"] = float(np.square(np.eye(3)[actual] - distribution).sum(axis=1).mean())
    return result


@dataclass
class StockEvaluation:
    symbol: str
    dates: list[str]
    actual: np.ndarray
    probabilities: np.ndarray
    prior: np.ndarray
    persistence: np.ndarray
    quarters: np.ndarray
    policies: dict
    extended_calibration_folds: int


def score_stock(symbol, rows, features, horizon, algorithm, first):
    folds = walk_forward(rows, features, horizon, algorithm)
    indexes = np.concatenate([fold.index for fold in folds])
    probabilities = np.concatenate([fold.probabilities for fold in folds])
    prior = np.repeat([fold.prior for fold in folds], [len(fold.index) for fold in folds], axis=0)
    buys = probabilities.argmax(axis=1) == 2
    signals = {
        "filtered_policy": indexes[buys & (probabilities.max(axis=1) >= CONFIDENCE)],
        "all_buy_policy": indexes[buys],
        "baseline_policy": indexes[prior.argmax(axis=1) == 2],
    }
    return StockEvaluation(
        symbol=symbol,
        dates=[rows[index].date for index in indexes],
        actual=np.concatenate([fold.actual for fold in folds]),
        probabilities=probabilities,
        prior=prior,
        persistence=np.concatenate([fold.persistence for fold in folds]),
        quarters=np.repeat([fold.start for fold in folds], [len(fold.index) for fold in folds]),
        policies={
            name: trades(rows, set(indices), horizon, first, len(rows) - 1) for name, indices in signals.items()
        },
        extended_calibration_folds=sum(fold.calibration_span > CALIBRATION_SIZE for fold in folds),
    )


def summarize_model(results, context, calendar):
    dates = [day for item in results for day in item.dates]
    actual = np.concatenate([item.actual for item in results])
    probabilities = np.concatenate([item.probabilities for item in results])
    prior = np.concatenate([item.prior for item in results])
    persistence = np.concatenate([item.persistence for item in results])
    groups = {
        "market_conditions": np.array([context.get(day, "Unknown") for day in dates]),
        "quarterly_folds": np.concatenate([item.quarters for item in results]),
        "stocks": np.concatenate([np.repeat(item.symbol, len(item.actual)) for item in results]),
    }
    row = summarize_predictions(actual, probabilities, prior, persistence)
    for name, assignments in groups.items():
        row[name] = {}
        for key in sorted(set(assignments)):
            selected = assignments == key
            row[name][key] = summarize_predictions(
                actual[selected], probabilities[selected], prior[selected], persistence[selected]
            )
    for name in results[0].policies:
        row[name] = summarize_portfolio([item.policies[name] for item in results], calendar)
    row["first_signal"], row["last_signal"] = min(dates), max(dates)
    row["extended_calibration_folds"] = sum(item.extended_calibration_folds for item in results)
    return row


def outcome_summary(stocks, benchmark, sectors):
    context = {
        later.date: ("Rising" if change > 0.02 else "Falling" if change < -0.02 else "Range-bound")
        for earlier, later in zip(benchmark, benchmark[20:], strict=False)
        for change in [later.close / earlier.close - 1]
    }
    calendar = [row.date for row in benchmark if row.date >= FOLD_STARTS[0]]
    pools = defaultdict(list)
    for symbol, rows in stocks.items():
        features, _ = feature_matrix(rows, benchmark, sectors.get(symbol, ()))
        first = bisect_left([row.date for row in rows], FOLD_STARTS[0])
        for horizon in HORIZONS:
            for algorithm in ALGORITHMS:
                pools[algorithm, horizon].append(score_stock(symbol, rows, features, horizon, algorithm, first))
        print(f"Completed {symbol}", flush=True)
    return [
        {"model": algorithm, "sessions": horizon, **summarize_model(results, context, calendar)}
        for (algorithm, horizon), results in pools.items()
    ]

"""Uncertainty-aware research decisions and costed, virtual paper evaluation."""

import numpy as np

from engines.research_trading import ALLOCATION, CAPITAL, transaction_charge

LEVELS = (0.60, 0.70, 0.80, 0.90)
ACTIONS = ("SELL", "HOLD", "BUY")


def research_actions(probabilities, quality, validated=False, min_confidence=0.60):
    ranked = np.sort(probabilities, axis=1)
    supported = quality & (ranked[:, -1] >= min_confidence) & (ranked[:, -1] - ranked[:, -2] >= 0.08)
    labels = probabilities.argmax(axis=1)
    results = np.full(len(labels), "NO TRADE", dtype="<U11")
    if not validated:
        return results
    for label, name in enumerate(ACTIONS):
        eligible = supported & (labels == label)
        results[eligible] = name
        if label != 1:
            results[eligible & (ranked[:, -1] >= 0.80)] = "STRONG " + name
    return results


def confidence_table(probabilities, actual, quality):
    confidence = probabilities.max(axis=1)
    correct = probabilities.argmax(axis=1) == actual
    results = []
    for threshold in LEVELS:
        selected = quality & (confidence >= threshold)
        n = int(selected.sum())
        hits = int(correct[selected].sum())
        results.append(
            {
                "threshold": threshold,
                "n": n,
                "correct": hits,
                "wrong": n - hits,
                "coverage": n / len(actual),
                "accuracy": hits / n if n else None,
            }
        )
    return results


def paper_test(assets, signals, start, end, horizon, slippage=0.001, lag=1):
    equity = None
    profits = []
    for symbol, bars in assets.items():
        bars = bars.loc[start:end]
        opens, lows, closes, volumes = (bars[name].to_numpy() for name in ("open", "low", "close", "volume"))
        wanted = bars.index.isin(signals.get(symbol, set()))
        curve = np.empty(len(bars))
        cash = float(CAPITAL)
        shares, expires, last, basis, stop = 0, -1, 0, 0, 0
        for i, opening in enumerate(opens):
            if (
                not shares
                and i >= lag
                and wanted[i - lag]
                and i + horizon <= len(bars)
                and np.isfinite(opening)
                and np.isfinite(volumes[i - 1])
            ):
                entry = opening * (1 + slippage)
                budget = cash * ALLOCATION
                shares = min(int(budget // entry), int(volumes[i - 1] // 100))
                while shares and shares * entry + transaction_charge(shares * entry, True, horizon == 1) > budget:
                    shares -= 1
                if shares:
                    basis = shares * entry + transaction_charge(shares * entry, True, horizon == 1)
                    cash -= basis
                    last, stop, expires = opening, entry * 0.97, i + horizon - 1
            if shares:
                if np.isfinite(closes[i]):
                    last = closes[i]
                exit_price = None
                if lows[i] <= stop:
                    exit_price = min(opening, stop)
                elif i >= expires and np.isfinite(closes[i]):
                    exit_price = closes[i]
                if exit_price is not None:
                    gross = shares * exit_price * (1 - slippage)
                    net = gross - transaction_charge(gross, False, horizon == 1)
                    cash += net
                    profits.append(net - basis)
                    shares = 0
            curve[i] = cash + shares * last
        equity = curve if equity is None else equity + curve
    initial = len(assets) * CAPITAL
    trail = np.r_[initial, equity]
    change = trail[1:] / trail[:-1] - 1
    volatility = change.std(ddof=1)
    downside = np.sqrt(np.mean(np.minimum(change, 0) ** 2))
    wins, losses = sum(max(0, value) for value in profits), sum(max(0, -value) for value in profits)
    return {
        "trades": len(profits),
        "win_rate": sum(p > 0 for p in profits) / len(profits) if profits else None,
        "net_return": float(trail[-1] / initial - 1),
        "max_drawdown": float(np.max(1 - trail / np.maximum.accumulate(trail))),
        "sharpe": float(np.sqrt(252) * change.mean() / volatility) if volatility else None,
        "sortino": float(np.sqrt(252) * change.mean() / downside) if downside else None,
        "profit_factor": wins / losses if losses else None,
    }

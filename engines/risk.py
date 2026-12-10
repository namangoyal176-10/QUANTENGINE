"""Synthetic portfolio risk using aligned daily returns and deterministic bootstrap."""

import itertools
import math
import random
from statistics import correlation, mean, stdev

from engines.market_data import INSTRUMENTS, demo_candles


def portfolio(holdings, equity, cash):
    if not holdings or equity <= 0:
        return {
            "exposure": 0,
            "cash_weight": 1,
            "sectors": {},
            "correlations": [],
            "volatility": None,
            "historical_drawdown": None,
            "stress": {},
            "bootstrap": None,
        }
    weights = {symbol: amount / equity for symbol, amount in holdings.items()}
    sectors = {}
    returns = {}
    for symbol, weight in weights.items():
        sector = INSTRUMENTS[symbol][1]
        sectors[sector] = sectors.get(sector, 0) + weight
        candles = demo_candles(symbol)[-121:]
        returns[symbol] = [b.close / a.close - 1 for a, b in itertools.pairwise(candles)]
    aggregate = [sum(weights[key] * values[index] for key, values in returns.items()) for index in range(120)]
    correlations = [
        {"a": a, "b": b, "value": correlation(returns[a], returns[b])}
        for i, a in enumerate(weights)
        for b in list(weights)[i + 1 :]
    ]
    peak, value, drawdown = 1.0, 1.0, 0.0
    for day in aggregate:
        value *= 1 + day
        peak = max(peak, value)
        drawdown = max(drawdown, 1 - value / peak)
    rng = random.Random(1729)
    simulated = sorted(math.prod(1 + rng.choice(aggregate) for _ in range(10)) - 1 for _ in range(500))
    invested = sum(weights.values())
    daily_vol = stdev(aggregate)
    return {
        "exposure": invested,
        "cash_weight": cash / equity,
        "sectors": sectors,
        "correlations": correlations,
        "volatility": daily_vol * math.sqrt(252),
        "historical_drawdown": drawdown,
        "stress": {
            "Equities down 10%": -0.10 * invested,
            "Adverse overnight gap of 5%": -0.05 * invested,
            "Three daily standard deviations below mean": mean(aggregate) - 3 * daily_vol,
            "Illustrative cost increase of 50 bps": -0.005 * invested,
        },
        "bootstrap": {
            "p05": simulated[24],
            "median": (simulated[249] + simulated[250]) / 2,
            "p95": simulated[474],
            "sessions": 10,
            "paths": 500,
        },
        "source": "120 aligned synthetic daily returns at current holdings weights; IID resampling",
    }

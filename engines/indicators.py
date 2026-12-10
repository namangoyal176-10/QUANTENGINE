"""Causal daily indicators. Warm-up observations remain undefined."""

import itertools
import math
from statistics import mean, stdev


def sma(values, length):
    return mean(values[-length:]) if len(values) >= length else None


def ema(values, length):
    if len(values) < length:
        return None
    result = mean(values[:length])
    alpha = 2 / (length + 1)
    for value in values[length:]:
        result += alpha * (value - result)
    return result


def wilder(values, length=14):
    if len(values) < length:
        return None
    result = mean(values[:length])
    for value in values[length:]:
        result += (value - result) / length
    return result


def rsi(closes, length=14):
    changes = [b - a for a, b in itertools.pairwise(closes)]
    gain = wilder([max(change, 0) for change in changes], length)
    loss = wilder([max(-change, 0) for change in changes], length)
    if gain is None or loss is None:
        return None
    if not loss:
        return 100 if gain else 50
    return 100 - 100 / (1 + gain / loss)


def technical(rows):
    prices = [row.close for row in rows]
    volumes = [row.volume for row in rows]
    if not prices:
        return {"regime": "Insufficient data"}
    fast, slow = ema(prices, 12), ema(prices, 26)
    window = rows[-20:]
    previous = rows[-21:-1]
    returns = [math.log(b / a) for a, b in itertools.pairwise(prices)]
    volatility = stdev(returns[-20:]) * math.sqrt(252) if len(returns) >= 20 else None
    true_ranges = [
        max(b.high - b.low, abs(b.high - a.close), abs(b.low - a.close)) for a, b in itertools.pairwise(rows)
    ]
    avg = sma(prices, 20)
    band = 2 * stdev(prices[-20:]) if avg is not None else None
    baseline_volume = sma(volumes[:-1], 20)
    rel_volume = volumes[-1] / baseline_volume if baseline_volume else None
    regime = "Insufficient data"
    if avg is not None:
        distance = prices[-1] / avg - 1
        regime = "Bullish" if distance > 0.015 else "Bearish" if distance < -0.015 else "Sideways"
    highest = max(row.high for row in previous) if len(previous) == 20 else None
    lowest = min(row.low for row in previous) if len(previous) == 20 else None
    volume_sum = sum(row.volume for row in window)
    return {
        "sma20": avg,
        "ema12": fast,
        "ema26": slow,
        "rsi14": rsi(prices),
        "atr14": wilder(true_ranges),
        "macd_line": fast - slow if fast is not None and slow is not None else None,
        "bollinger_upper": avg + band if band is not None else None,
        "bollinger_lower": avg - band if band is not None else None,
        "support": lowest,
        "resistance": highest,
        "relative_volume": rel_volume,
        "volatility": volatility,
        "volatility_regime": ("High" if volatility >= 0.35 else "Low" if volatility < 0.15 else "Typical")
        if volatility is not None
        else None,
        "rolling_vwap_proxy": sum((r.high + r.low + r.close) / 3 * r.volume for r in window) / volume_sum
        if len(window) == 20 and volume_sum
        else None,
        "liquidity_proxy": mean([row.close * row.volume for row in window]) if len(window) == 20 else None,
        "regime": regime,
        "breakout": highest is not None and prices[-1] > highest,
    }

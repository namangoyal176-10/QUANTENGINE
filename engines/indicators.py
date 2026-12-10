"""Causal daily indicators. Warm-up observations remain undefined."""

import itertools
import math
from statistics import mean, stdev


def sma(values, length):
    return mean(values[-length:]) if len(values) >= length else None


def smooth_path(values, length, factor):
    if len(values) < length:
        return []
    path = [mean(values[:length])]
    for value in values[length:]:
        path.append(path[-1] + factor * (value - path[-1]))
    return path


def ema(values, length):
    path = smooth_path(values, length, 2 / (length + 1))
    return path[-1] if path else None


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


def advanced_indicators(rows, ranges, prices):
    fast = smooth_path(prices, 12, 2 / 13)
    slow = smooth_path(prices, 26, 2 / 27)
    macd = [a - b for a, b in zip(fast[14:], slow, strict=True)]
    signal_line = ema(macd, 9)
    positive, negative = [], []
    for previous, current in itertools.pairwise(rows):
        up, down = current.high - previous.high, previous.low - current.low
        positive.append(up if up > max(0, down) else 0)
        negative.append(down if down > max(0, up) else 0)
    paths = [smooth_path(values, 14, 1 / 14) for values in (ranges, positive, negative)]
    dx = [
        100 * abs(up - down) / (up + down) if tr and up + down else 0 for tr, up, down in zip(*paths, strict=True)
    ]
    oscillator = []
    for end in range(max(14, len(rows) - 2), len(rows) + 1):
        window = rows[end - 14 : end]
        high, low = max(row.high for row in window), min(row.low for row in window)
        oscillator.append(100 * (window[-1].close - low) / (high - low) if high > low else None)
    return {
        "adx14": wilder(dx),
        "stochastic_k": oscillator[-1] if oscillator else None,
        "stochastic_d": mean(oscillator) if len(oscillator) == 3 and None not in oscillator else None,
        "macd_signal": signal_line,
        "macd_histogram": macd[-1] - signal_line if signal_line is not None else None,
    }


def technical(rows, *, extended=False):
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
    liquidity = mean([row.close * row.volume for row in window]) if len(window) == 20 else None
    return {
        **(advanced_indicators(rows, true_ranges, prices) if extended else {}),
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
        "liquidity_proxy": liquidity,
        "liquidity_regime": ("Low" if liquidity < 10_000_000 else "Typical") if liquidity is not None else None,
        "regime": regime,
        "breakout": highest is not None and prices[-1] > highest,
    }

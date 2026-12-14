"""Causal market features for the advanced, research-only experiment."""

import numpy as np
import pandas as pd

from engines.research_features import HORIZONS, market_context, price_features, returns


def panel_from_history(snapshot):
    raw = snapshot["series"]
    frames = {key: pd.DataFrame(item["rows"]).set_index("date") for key, item in raw.items() if item["rows"]}
    index = frames["NIFTY50"]["close"]
    clock = index.index
    vix = frames["INDIAVIX"]["close"].reindex(clock) if "INDIAVIX" in frames else pd.Series(np.nan, clock)
    context = market_context(index, vix)
    for symbol in ("NIFTYBANK", "SENSEX", "NIFTYIT", "NIFTYENERGY", "NIFTYFMCG", "NIFTYPHARMA", "NIFTYMETAL"):
        if symbol in frames:
            context[f"index_{symbol}"] = returns(frames[symbol]["close"].reindex(clock), 20)
    vol = context["nifty_volatility"]
    normal = vol.shift().rolling(126, min_periods=63).median()
    context["high_vol"] = (vol > 1.25 * normal).astype(float).where(normal.notna())
    context["low_vol"] = (vol < 0.8 * normal).astype(float).where(normal.notna())
    context["strong_momentum"] = (context["nifty_20"].abs() >= 0.08).astype(float)
    context["correction"] = (index / index.shift().rolling(63).max() - 1 <= -0.10).astype(float)
    panels, assets = [], {}
    for symbol, entry in raw.items():
        if not entry["sector"] or symbol not in frames:
            continue
        quotes = frames[symbol].reindex(clock)
        if quotes.loc[:"2003-12-31", "close"].count() < 180:
            continue
        assets[symbol] = quotes
        values = price_features(quotes).join(context)
        close, high, low, volume = (quotes[name] for name in ("close", "high", "low", "volume"))
        average = close.rolling(20).mean()
        deviation = close.rolling(20).std()
        values["bollinger_z"] = (close - average) / deviation.replace(0, np.nan)
        up, down = high.diff(), -low.diff()
        plus = up.where((up > down) & (up > 0), 0).where(up.notna())
        minus = down.where((down > up) & (down > 0), 0).where(down.notna())
        gain, loss = (series.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean() for series in (plus, minus))
        values["adx"] = (
            ((gain - loss).abs() / (gain + loss).replace(0, np.nan))
            .ewm(alpha=1 / 14, adjust=False, min_periods=14)
            .mean()
        )
        typical = (close + high + low) / 3
        rolling_vwap = (typical * volume).rolling(20).sum() / volume.rolling(20).sum().replace(0, np.nan)
        values["daily_vwap_proxy_distance"] = close / rolling_vwap - 1
        highest, lowest = high.shift().rolling(60).max(), low.shift().rolling(60).min()
        for level in (0.382, 0.618):
            values[f"fib_{level:.3f}"] = close / (lowest + level * (highest - lowest)) - 1
        spread = (high - low).replace(0, np.nan)
        values["candle_body"] = (close - quotes["open"]) / spread
        values["upper_wick"] = (high - quotes[["open", "close"]].max(axis=1)) / spread
        values["liquidity_proxy"] = np.log1p((close * volume).rolling(20).median())
        values["stock_relative_nifty"] = (1 + values["momentum_20"]) / (1 + values["nifty_20"]) - 1
        values["date"], values["symbol"], values["sector"] = clock, symbol, entry["sector"]
        values["quality"] = volume.gt(0) & values["overnight_gap"].abs().le(0.35)
        for h in HORIZONS:
            values[f"target_{h}"] = close.shift(-h) / close - 1
            values[f"maturity_{h}"] = clock.to_series().shift(-h - 1)
            values[f"persistence_{h}"] = returns(close, h)
        # Allow partially missing features after warm-up. Realized outcomes never affect panel inclusion.
        panels.append(values.loc[close.notna() & (close.notna().cumsum() >= 60)])
    if not assets:
        raise ValueError("No eligible assets with 180 validated early observations")
    frame = pd.concat(panels, ignore_index=True).sort_values(["date", "symbol"]).reset_index(drop=True)
    frame["sector_relative"] = frame["momentum_20"] - frame.groupby(["date", "sector"])["momentum_20"].transform(
        "median"
    )
    frame["sector_rank"] = frame.groupby(["date", "sector"])["momentum_20"].rank(pct=True)
    frame["market_rank"] = frame.groupby("date")["momentum_20"].rank(pct=True)
    return frame.replace([np.inf, -np.inf], np.nan), assets, index

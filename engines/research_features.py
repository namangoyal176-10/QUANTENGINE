"""Causal daily features and calendar-aligned NSE research panels."""

import numpy as np
import pandas as pd

HORIZONS = (1, 5, 20)
BANDS = ("legacy", "volatility", "narrow", "wide")


def returns(prices, periods):
    return prices / prices.shift(periods) - 1


def moving_average(series, span):
    return series.ewm(span=span, adjust=False, min_periods=span).mean()


def price_features(bars):
    close, high, low, volume = (bars[name] for name in ("close", "high", "low", "volume"))
    prior = close.shift()
    change = close.diff()
    gain = change.clip(lower=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    loss = (-change.clip(upper=0)).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    true_range = pd.concat([high - low, (high - prior).abs(), (low - prior).abs()], axis=1).max(axis=1)
    atr = true_range.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    fast, slow = moving_average(close, 12), moving_average(close, 26)
    macd = fast - slow
    movement = returns(close, 1)
    volume20 = volume.shift().rolling(20).mean().replace(0, np.nan)
    features = pd.DataFrame(
        {
            **{f"momentum_{n}": returns(close, n) for n in (1, 3, 5, 10, 20, 60)},
            "sma_20": close / close.rolling(20).mean() - 1,
            "sma_60": close / close.rolling(60).mean() - 1,
            "ema_12": close / fast - 1,
            "ema_26": close / slow - 1,
            "rsi_14": (gain / (gain + loss)).where((gain + loss) != 0, 0.5),
            "atr_14": atr / close,
            "macd": macd / close,
            "macd_histogram": (macd - moving_average(macd, 9)) / close,
            "volatility_20": movement.rolling(20).std(),
            "volatility_60": movement.rolling(60).std(),
            "relative_volume": np.log1p(volume / volume20),
            "volume_change": np.log1p(volume).diff(),
            "overnight_gap": bars["open"] / prior - 1,
            "intraday_move": close / bars["open"] - 1,
            "high_low_range": (high - low) / close,
        }
    )
    for n in (20, 60):
        features[f"distance_from_support_{n}"] = close / low.shift().rolling(n).min() - 1
        features[f"distance_from_resistance_{n}"] = close / high.shift().rolling(n).max() - 1
    return features


def market_context(benchmark, vix):
    broad = pd.DataFrame({f"nifty_{n}": returns(benchmark, n) for n in (1, 5, 20, 60)})
    broad["nifty_volatility"] = broad["nifty_1"].rolling(20).std()
    broad["nifty_ema50"] = benchmark / moving_average(benchmark, 50) - 1
    broad["india_vix"] = np.log(vix)
    broad["vix_trend"] = returns(vix, 5)
    broad["regime"] = np.select([broad["nifty_20"] > 0.02, broad["nifty_20"] < -0.02], [1, -1], default=0)
    return broad


def neutral_band(name, horizon, atr):
    if name == "volatility":
        return np.maximum(0.004, 0.5 * atr) * np.sqrt(horizon)
    multipliers = {"narrow": 0.002, "legacy": 0.004, "wide": 0.008}
    return multipliers[name] * np.sqrt(horizon)


def classify(values, band):
    return np.where(values > band, 2, np.where(values < -band, 0, 1))


def build_panel(snapshot, references, eligibility_end):
    """The same pre-development eligibility rule is applied to all later samples."""
    series = snapshot["series"]
    frames = {
        symbol: pd.DataFrame(item["rows"]).set_index("date").sort_index()
        for symbol, item in series.items()
        if item.get("rows")
    }
    benchmark = frames["NIFTY50"]["close"]
    dates = benchmark.index
    vix = frames["INDIAVIX"]["close"].reindex(dates) if "INDIAVIX" in frames else pd.Series(np.nan, dates)
    common = market_context(benchmark, vix)
    panels, exclusions, stocks = [], {}, {}
    for symbol, metadata in series.items():
        sector = metadata.get("sector")
        if metadata["status"] != "OK":
            exclusions[symbol] = metadata["status"]
            continue
        if not sector:
            continue
        bars = frames[symbol].reindex(dates)
        if bars.loc[:eligibility_end, "close"].count() < 200:
            exclusions[symbol] = "Fewer than 200 provider bars before eligibility cutoff"
            continue
        stocks[symbol] = bars
        local = price_features(bars)
        panel = local.join(common)
        sector_symbol = references.get(sector)
        sector_close = (
            frames[sector_symbol]["close"].reindex(dates) if sector_symbol in frames else pd.Series(np.nan, dates)
        )
        panel["sector_20"] = returns(sector_close, 20)
        panel["sector_relative_nifty"] = (1 + panel["sector_20"]) / (1 + panel["nifty_20"]) - 1
        panel["stock_relative_sector"] = (1 + local["momentum_20"]) / (1 + panel["sector_20"]) - 1
        panel["stock_relative_nifty"] = (1 + local["momentum_20"]) / (1 + panel["nifty_20"]) - 1
        panel["date"] = dates
        panel["symbol"] = symbol
        panel["sector"] = sector
        panel["quality"] = bars["volume"].gt(0) & local["overnight_gap"].abs().le(0.35).rolling(5).min().eq(1)
        # Targets and maturity dates remain separate from the feature matrix.
        for horizon in HORIZONS:
            panel[f"target_{horizon}"] = bars["close"].shift(-horizon) / bars["close"] - 1
            panel[f"maturity_{horizon}"] = dates.to_series().shift(-horizon - 1)
            panel[f"persistence_{horizon}"] = returns(bars["close"], horizon)
        panels.append(panel.loc[local["sma_60"].notna() & local["atr_14"].notna()])
    if not panels:
        raise ValueError("No NSE symbol passed the pre-development history requirement")
    panel = pd.concat(panels, ignore_index=True).sort_values(["date", "symbol"]).reset_index(drop=True)
    panel["relative_volume_rank"] = panel.groupby("date")["relative_volume"].rank(pct=True)
    panel["momentum_rank"] = panel.groupby("date")["momentum_20"].rank(pct=True)
    panel["sector_momentum_rank"] = panel.groupby(["date", "sector"])["momentum_20"].rank(pct=True)
    return panel.replace([np.inf, -np.inf], np.nan), stocks, benchmark, exclusions


def feature_columns(panel):
    excluded = {"date", "symbol", "sector", "quality"}
    return [
        name
        for name in panel
        if name not in excluded and not name.startswith(("target_", "maturity_", "persistence_"))
    ]

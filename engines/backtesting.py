"""Daily, event-driven research simulator. All positions are long and cash funded."""

import itertools
import math
from decimal import Decimal
from statistics import mean, stdev

from pydantic import BaseModel, Field

from engines.financial_math import money
from engines.indicators import sma, technical

STRATEGIES = {
    "breakout": "Momentum breakout",
    "ema": "EMA trend following",
    "ema_cross": "EMA crossover",
    "relative": "Relative strength",
    "sector_rotation": "Sector rotation",
    "multi_factor": "Multi-factor trend",
    "volume_breakout": "Volume-confirmed breakout",
    "reversion": "Mean reversion",
    "rsi": "RSI reversal",
    "macd": "MACD crossover",
    "bollinger": "Bollinger reversal",
    "vwap": "Rolling VWAP reversal",
}


RULES = {
    "breakout": (
        "Close above the highest high in the preceding lookback window",
        "Trending or expanding range",
        "Elevated",
    ),
    "ema": ("EMA(12) above EMA(26) and close above EMA(12)", "Persistent direction", "Moderate"),
    "ema_cross": ("EMA(12) crosses above EMA(26) at the close", "Emerging trend", "Moderate"),
    "relative": (
        "20 common-session return beats Nifty 50 by 2% on a gross-relative basis and price exceeds SMA(20)",
        "Broad benchmark coverage",
        "Elevated",
    ),
    "sector_rotation": (
        "Sector beats Nifty 50 over 20 common sessions; equity beats its sector and closes above SMA(20)",
        "Sector leadership with matched benchmark history",
        "Elevated",
    ),
    "multi_factor": (
        "Close above SMA(20), positive MACD histogram, RSI 50–70 and relative volume at least 1.2",
        "Trend and volume confirmation",
        "Elevated",
    ),
    "volume_breakout": (
        "Momentum breakout with at least 1.5 times prior 20-session volume",
        "Expanding volume",
        "Elevated",
    ),
    "reversion": ("Close rises while at least 2% below the lookback SMA", "Range-bound", "Elevated"),
    "rsi": ("RSI(14) crosses back above 35", "Range-bound or recovering momentum", "Elevated"),
    "macd": ("MACD crosses above its 9-period signal EMA", "Emerging trend", "Moderate"),
    "bollinger": (
        "Close returns above the lower 20-session Bollinger Band after the prior close was below its band",
        "Range-bound",
        "Elevated",
    ),
    "vwap": (
        "Close crosses above the rolling daily volume-weighted proxy",
        "Mean-reverting liquidity",
        "Elevated",
    ),
}


def relative_returns(rows, benchmark):
    by_date = {row.date: row.close for row in benchmark}
    common = [row for row in rows if row.date in by_date]
    return {
        row.date: (row.close / prior.close) / (by_date[row.date] / by_date[prior.date]) - 1
        for prior, row in zip(common, common[20:], strict=False)
    }


def strategy_details(strategy, config):
    entry, regime, risk = RULES[strategy]
    return {
        "id": strategy,
        "name": STRATEGIES[strategy],
        "entry": entry,
        "exit": "Exit at stop, target, holding expiry or sample end. Ambiguous intrabar ties favor the stop.",
        "stop_pct": config.stop_pct,
        "target_pct": config.target_pct,
        "max_hold": config.max_hold,
        "regime": regime,
        "risk": risk,
        "limitations": "Daily candles cannot resolve intraday sequence. Fees and execution impact are assumptions.",
    }


class BacktestConfig(BaseModel):
    capital: Decimal = Field(default=Decimal(100000), gt=0, le=100000000, decimal_places=2)
    fee_bps: int = Field(default=10, ge=0, le=1000)
    execution_bps: int = Field(default=5, ge=0, le=1000)
    stop_pct: int = Field(default=3, ge=1, le=20)
    target_pct: int = Field(default=6, ge=1, le=50)
    max_hold: int = Field(default=12, ge=1, le=60)
    allocation_pct: int = Field(default=25, ge=1, le=100)
    lookback: int = Field(default=20, ge=10, le=60)


def signal(strategy, rows, lookback, relative=None, sector=None):
    current, previous = rows[-1], rows[-2]
    data = technical(rows)
    average = sma([row.close for row in rows], lookback)
    match strategy:
        case "sector_rotation":
            return bool(
                sector
                and sector[0] is not None
                and sector[1] is not None
                and sector[0] > 0
                and sector[1] > 0
                and current.close > data["sma20"]
            )
        case "multi_factor":
            histogram = technical(rows, extended=True)["macd_histogram"]
            return (
                histogram is not None
                and histogram > 0
                and 50 <= data["rsi14"] <= 70
                and current.close > data["sma20"]
                and (data["relative_volume"] or 0) >= 1.2
            )
        case "breakout" | "volume_breakout":
            breakout = current.close > max(row.high for row in rows[-lookback - 1 : -1])
            return breakout and (strategy == "breakout" or (data["relative_volume"] or 0) >= 1.5)
        case "relative":
            return relative is not None and relative > 0.02 and current.close > data["sma20"]
        case "ema_cross":
            before = technical(rows[:-1])
            return before["ema12"] <= before["ema26"] and data["ema12"] > data["ema26"]
        case "ema":
            return data["ema12"] > data["ema26"] and current.close > data["ema12"]
        case "reversion":
            return current.close < average * 0.98 and current.close > previous.close
        case "rsi":
            return technical(rows[:-1])["rsi14"] <= 35 < data["rsi14"]
        case "macd":
            prior = technical(rows[:-1], extended=True)["macd_histogram"]
            now = technical(rows, extended=True)["macd_histogram"]
            return prior is not None and now is not None and prior <= 0 < now
        case "bollinger":
            prior_band = technical(rows[:-1])["bollinger_lower"]
            return previous.close < prior_band and current.close >= data["bollinger_lower"]
        case "vwap":
            proxy = data["rolling_vwap_proxy"]
            return proxy is not None and previous.close < proxy <= current.close
        case _:
            raise KeyError(strategy)


def exit_price(candle, stop, target, expired):
    if candle.open <= stop:
        return candle.open, "stop gap"
    if candle.open >= target:
        return target, "target gap"
    if candle.low <= stop:
        return stop, "stop"
    if candle.high >= target:
        return target, "target"
    if expired:
        return candle.close, "expiry"
    return None


def run(rows, strategy, config, start=0, end=None, relative=None, sectors=None):
    if strategy not in STRATEGIES:
        raise KeyError(strategy)
    fee = Decimal(config.fee_bps) / 10000
    impact = Decimal(config.execution_bps) / 10000
    cash = config.capital
    position = None
    pending = None
    trades = []
    equity = []
    peak = float(cash)
    worst_dd = 0.0
    end = min(len(rows), end if end is not None else len(rows))

    for index in range(start, end):
        candle = rows[index]
        if pending and position is None and rows[index - 1].volume:
            fill = money(Decimal(str(candle.open)) * (1 + impact))
            budget = cash * config.allocation_pct / 100
            shares = min(int(budget // (fill * (1 + fee))), rows[index - 1].volume // 100) if fill > 0 else 0
            if shares:
                basis = money(shares * fill * (1 + fee))
                cash -= basis
                position = (index, fill, shares, basis, pending)
        pending = None
        if position is not None:
            bought, entry, shares, basis, regime = position
            stop = float(entry * (100 - config.stop_pct) / 100)
            target = float(entry * (100 + config.target_pct) / 100)
            exit = exit_price(candle, stop, target, index - bought + 1 >= config.max_hold or index == end - 1)
            if exit:
                raw, reason = exit
                price = money(Decimal(str(raw)) * (1 - impact))
                proceeds = money(shares * price * (1 - fee))
                cash += proceeds
                trades.append(
                    {
                        "entry_date": rows[bought].date,
                        "exit_date": candle.date,
                        "entry": entry,
                        "exit": price,
                        "shares": shares,
                        "pnl": proceeds - basis,
                        "reason": reason,
                        "entry_regime": regime,
                    }
                )
                position = None
        if position is None and index >= max(config.lookback + 1, 32) and index + 1 < end:
            visible = rows[max(0, index - 249) : index + 1]
            if signal(
                strategy,
                visible,
                config.lookback,
                relative.get(candle.date) if relative else None,
                sectors.get(candle.date) if sectors else None,
            ):
                state = technical(visible)
                pending = (
                    "Low liquidity"
                    if state["liquidity_regime"] == "Low"
                    else "High volatility"
                    if state["volatility_regime"] == "High"
                    else state["regime"]
                )
        value = float(cash) + (position[2] * candle.close if position else 0)
        peak = max(peak, value)
        drawdown = 1 - value / peak
        worst_dd = max(worst_dd, drawdown)
        equity.append({"date": candle.date, "value": round(value, 2), "drawdown": drawdown})
    profits = [float(trade["pnl"]) for trade in trades]
    wins, losses = sum(x for x in profits if x > 0), -sum(x for x in profits if x < 0)
    returns = [b["value"] / a["value"] - 1 for a, b in itertools.pairwise(equity) if a["value"] > 0]
    deviation = stdev(returns) if len(returns) > 1 else 0
    downside = math.sqrt(mean([min(0, change) ** 2 for change in returns])) if returns else 0
    growth = equity[-1]["value"] / float(config.capital) if equity else None
    monthly = {}
    baseline = float(config.capital)
    for point in equity:
        month = point["date"][:7]
        prior = monthly.get(month, {"start": baseline})
        monthly[month] = {"start": prior["start"], "end": point["value"]}
        baseline = point["value"]
    groups = {}
    for trade in trades:
        groups.setdefault(trade["entry_regime"], []).append(float(trade["pnl"]))
    by_regime = {
        name: {"trades": len(values), "net_pnl": sum(values), "expectancy": mean(values)}
        for name, values in groups.items()
    }
    return {
        "strategy": strategy,
        "by_regime": by_regime,
        "name": STRATEGIES[strategy],
        "rule": strategy_details(strategy, config),
        "trade_count": len(profits),
        "net_return": growth - 1 if growth is not None else None,
        "cagr": growth ** (252 / len(equity)) - 1 if growth is not None and len(equity) >= 252 else None,
        "benchmark_return": rows[end - 1].close / rows[start].open - 1 if start < end else None,
        "max_drawdown": worst_dd,
        "profit_factor": wins / losses if losses else None,
        "sortino": mean(returns) / downside * math.sqrt(252) if downside else None,
        "sharpe": mean(returns) / deviation * math.sqrt(252) if deviation else None,
        "win_rate": sum(x > 0 for x in profits) / len(profits) if profits else None,
        "expectancy": mean(profits) if profits else None,
        "equity": equity,
        "trades": trades,
        "monthly": {month: item["end"] / item["start"] - 1 for month, item in monthly.items() if item["start"]},
    }


def compare(rows, strategies, config, data_kind, relative=None, sectors=None):
    split = int(len(rows) * 0.7)
    reports = []
    for strategy in strategies:
        development = run(rows, strategy, config, end=split, relative=relative, sectors=sectors)
        holdout = run(rows, strategy, config, start=split, relative=relative, sectors=sectors)
        sensitivity = run(
            rows,
            strategy,
            config.model_copy(update={"fee_bps": config.fee_bps * 2}),
            start=split,
            relative=relative,
            sectors=sectors,
        )
        alternative_stop = config.stop_pct + 1 if config.stop_pct < 20 else config.stop_pct - 1
        alternative = run(
            rows,
            strategy,
            config.model_copy(update={"stop_pct": alternative_stop}),
            start=split,
            relative=relative,
            sectors=sectors,
        )
        issues = []
        if (
            holdout["expectancy"] is not None
            and alternative["expectancy"] is not None
            and (holdout["expectancy"] > 0) != (alternative["expectancy"] > 0)
        ):
            issues.append("Holdout expectancy changes sign under the neighboring stop assumption")
        if strategy == "sector_rotation" and not sectors:
            issues.append("Matched equity, sector index and Nifty 50 history is required")
        if strategy == "relative" and not relative:
            issues.append("Matching Nifty 50 history is required for relative strength")
        if data_kind == "synthetic":
            issues.append("Synthetic data cannot establish a real-market edge")
        if holdout["trade_count"] < 30:
            issues.append("Fewer than 30 completed holdout trades")
        if (holdout["expectancy"] or 0) <= 0 or (sensitivity["expectancy"] or 0) <= 0:
            issues.append("Expected value is non-positive at base or doubled fees")
        if holdout["net_return"] is None or holdout["net_return"] <= holdout["benchmark_return"]:
            issues.append("Net return did not exceed the instrument buy-and-hold baseline")
        issues.append("Independent forward validation and corporate-action coverage are unavailable")
        reports.append(
            {
                "development": development,
                "holdout": holdout,
                "double_fee_expectancy": sensitivity["expectancy"],
                "parameter_sensitivity": {
                    "stop_pct": alternative_stop,
                    "net_return": alternative["net_return"],
                    "expectancy": alternative["expectancy"],
                },
                "evidence_issues": issues,
            }
        )
    return {
        "outcome": "NO VALIDATED STRATEGY",
        "reports": reports,
        "split_index": split,
        "assumptions": [
            "Signals are computed at close and market entries execute at the next open.",
            "Size is capped at 1% of the previous completed candle’s volume. Historical order books are unavailable.",
            "Stop wins ambiguous intrabar ties; stop gaps use open and target gaps use the target.",
            "Fees and execution impact use the research assumptions supplied with the run.",
            "The benchmark is the same instrument bought at the holdout open and marked at the final close.",
        ],
    }

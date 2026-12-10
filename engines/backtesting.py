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
    "reversion": "Mean reversion",
    "rsi": "RSI reversal",
    "macd": "MACD crossover",
    "bollinger": "Bollinger reversal",
    "vwap": "Rolling VWAP reversal",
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


def signal(strategy, rows, lookback):
    current, previous = rows[-1], rows[-2]
    data = technical(rows)
    average = sma([row.close for row in rows], lookback)
    match strategy:
        case "breakout":
            return current.close > max(row.high for row in rows[-lookback - 1 : -1])
        case "ema":
            return data["ema12"] > data["ema26"] and current.close > data["ema12"]
        case "reversion":
            return current.close < average * 0.98 and current.close > previous.close
        case "rsi":
            return data["rsi14"] < 35 and current.close > previous.close
        case "macd":
            return technical(rows[:-1])["macd_line"] <= 0 < data["macd_line"]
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


def run(rows, strategy, config, start=0, end=None):
    if strategy not in STRATEGIES:
        raise KeyError(strategy)
    fee = Decimal(config.fee_bps) / 10000
    impact = Decimal(config.execution_bps) / 10000
    cash = config.capital
    position = None
    pending = False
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
            shares = min(int(budget // (fill * (1 + fee))), rows[index - 1].volume // 100)
            if shares:
                basis = money(shares * fill * (1 + fee))
                cash -= basis
                position = (index, fill, shares, basis)
        pending = False
        if position is not None:
            bought, entry, shares, basis = position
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
                    }
                )
                position = None
        if position is None and index >= max(config.lookback + 1, 32) and index + 1 < end:
            pending = signal(strategy, rows[max(0, index - 249) : index + 1], config.lookback)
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
    return {
        "strategy": strategy,
        "name": STRATEGIES[strategy],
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


def compare(rows, strategies, config, data_kind):
    split = int(len(rows) * 0.7)
    reports = []
    for strategy in strategies:
        development = run(rows, strategy, config, end=split)
        holdout = run(rows, strategy, config, start=split)
        sensitivity = run(rows, strategy, config.model_copy(update={"fee_bps": config.fee_bps * 2}), start=split)
        issues = []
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

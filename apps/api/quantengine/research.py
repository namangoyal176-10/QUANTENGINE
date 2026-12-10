"""Market data and research routes with explicit availability and provenance."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from engines import market_data
from engines.backtesting import STRATEGIES, BacktestConfig, compare
from engines.execution import ExchangeCommand, match
from engines.financial_math import TradePlan, calculate
from engines.indicators import technical
from engines.prediction import evaluate
from quantengine.auth import rate_limit

router = APIRouter(tags=["research"])
Mode = Literal["synthetic", "historical"]


def load(symbol, mode):
    symbol = symbol.upper()
    try:
        rows, source, version = market_data.series(symbol, mode)
    except KeyError as exc:
        raise HTTPException(404, "Unknown market symbol") from exc
    except LookupError as exc:
        raise HTTPException(503, str(exc)) from exc
    return rows, market_data.provenance(rows, mode, source, version)


def snapshot(symbol, rows, source):
    name, sector, _ = market_data.INSTRUMENTS[symbol]
    return {
        "symbol": symbol,
        "name": name,
        "sector": sector,
        "close": rows[-1].close,
        "change": rows[-1].close / rows[-2].close - 1,
        "data": source,
    }


@router.get("/instruments")
def instruments(q: str = Query(default="", max_length=60)):
    search = q.casefold().strip()
    return [
        {"symbol": key, "name": name, "sector": sector}
        for key, (name, sector, _) in market_data.INSTRUMENTS.items()
        if search in key.casefold() or search in name.casefold()
    ]


@router.get("/markets")
def markets(mode: Mode = "synthetic"):
    entries, missing = [], []
    for symbol in market_data.INSTRUMENTS:
        try:
            rows, source = load(symbol, mode)
        except HTTPException as exc:
            missing.append({"symbol": symbol, "reason": exc.detail})
            continue
        stats = technical(rows)
        entries.append(
            {
                **snapshot(symbol, rows, source),
                "regime": stats["regime"],
                "relative_volume": stats.get("relative_volume"),
                "volatility": stats.get("volatility"),
                "breakout": stats.get("breakout", False),
            }
        )
    return {"instruments": entries, "unavailable": missing, "kind": mode}


@router.get("/stocks/{symbol}")
def stock(symbol: str, mode: Mode = "synthetic", limit: int = Query(default=120, ge=20, le=760)):
    symbol = symbol.upper()
    rows, source = load(symbol, mode)
    stats = technical(rows, extended=True)
    try:
        benchmark, _ = load("NIFTY50", mode)
        benchmark_by_date = {row.date: row.close for row in benchmark}
        matched = [(row.close, benchmark_by_date[row.date]) for row in rows if row.date in benchmark_by_date]
        if len(matched) >= 21 and rows[-1].date in benchmark_by_date:
            stats["relative_strength_20"] = (matched[-1][0] / matched[-21][0]) / (
                matched[-1][1] / matched[-21][1]
            ) - 1
    except HTTPException:
        pass
    return {
        **snapshot(symbol, rows, source),
        "candles": market_data.chart(rows[-limit:]),
        "technical": stats,
        "fundamentals": None,
        "news": None,
        "sentiment": None,
    }


@router.post("/trade-plan")
def plan(data: TradePlan):
    return calculate(data)


class PreTrade(BaseModel):
    symbol: str = Field(min_length=1, max_length=20)
    mode: Mode = "synthetic"
    side: Literal["buy", "exit"] = "buy"
    plan: TradePlan


@router.post("/pretrade")
def pretrade(data: PreTrade):
    try:
        report = stock(data.symbol, data.mode, 20)
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        return {
            "outcome": "INSUFFICIENT DATA",
            "market": None,
            "plan": calculate(data.plan),
            "reasons": [exc.detail],
            "prediction": "INSUFFICIENT PREDICTIVE EVIDENCE",
        }
    reasons = [
        "Trade-specific target, stop and expiry probabilities have not been independently validated",
        "No strategy has passed independent forward validation",
    ]
    if data.mode == "synthetic":
        reasons.append("Synthetic candle history is for demonstration")
    else:
        reasons.append("Historical daily CSV data cannot support an actionable current market signal")
    if data.side == "exit":
        reasons.append("Exit research assumes an existing long. The calculator illustrates a new long plan.")
    result = calculate(data.plan)
    if not result["quantity"]:
        reasons.append("The proposed size is zero under the configured capital and risk constraints")
    return {
        "outcome": "NO TRADE",
        "market": report,
        "plan": result,
        "reasons": reasons,
        "prediction": "INSUFFICIENT PREDICTIVE EVIDENCE",
    }


class BacktestRequest(BaseModel):
    symbol: str
    mode: Mode = "synthetic"
    strategies: list[str] = Field(min_length=1, max_length=7)
    config: BacktestConfig = Field(default_factory=BacktestConfig)


@router.get("/strategies")
def strategies():
    return STRATEGIES


@router.post("/backtests")
def backtest(data: BacktestRequest, request: Request):
    rate_limit(request, "backtests", 20, seconds=60)
    unique = list(dict.fromkeys(data.strategies))
    if set(unique) - STRATEGIES.keys():
        raise HTTPException(422, "Choose supported strategies")
    rows, provenance = load(data.symbol, data.mode)
    if len(rows) < 100:
        raise HTTPException(422, "A backtest needs at least 100 candles")
    return {"data": provenance, "config": data.config, **compare(rows[-1600:], unique, data.config, data.mode)}


@router.get("/predictions/{symbol}")
def predictions(symbol: str, request: Request, horizon: int = 5, mode: Mode = "synthetic"):
    if horizon not in (1, 5, 20):
        raise HTTPException(422, "Horizon must be 1, 5 or 20 sessions")
    rate_limit(request, "prediction", 12, seconds=60)
    rows, source = load(symbol, mode)
    return {"data": source, **evaluate(rows[-2000:], horizon, source["dataset_version"], mode)}


class OptimizationRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=20)
    mode: Mode = "synthetic"
    strategy: str
    trials: int = Field(default=8, ge=3, le=15)


@router.post("/optimizations")
def optimization(data: OptimizationRequest, request: Request):
    from engines.optimization import optimize

    rate_limit(request, "optimization", 4, seconds=120)
    if data.strategy not in STRATEGIES:
        raise HTTPException(422, "Choose a supported strategy")
    rows, provenance = load(data.symbol, data.mode)
    if len(rows) < 250:
        raise HTTPException(422, "Optimization requires at least 250 candles")
    return {"data": provenance, **optimize(rows[-760:], data.strategy, BacktestConfig(), data.trials)}


@router.post("/exchange")
def exchange(commands: list[ExchangeCommand], request: Request):
    rate_limit(request, "exchange", 50, seconds=60)
    if not 1 <= len(commands) <= 100:
        raise HTTPException(422, "Submit 1 to 100 commands")
    return match(commands)


@router.get("/scanner")
def scanner(
    mode: Mode = "synthetic",
    condition: Literal["breakout", "momentum", "unusual-volume", "downtrend", "high-volatility", "all"] = "all",
    order_by: Literal["symbol", "change", "relative_volume", "volatility"] = "change",
    sector: str = Query(default="", max_length=40),
):
    universe = markets(mode)
    candidates = []
    for item in universe["instruments"]:
        if item["symbol"] == "NIFTY50" or (sector and item["sector"] != sector):
            continue
        reasons = {}
        if item["breakout"]:
            reasons["breakout"] = "Close exceeds the prior 20-session high"
        if item["regime"] == "Bullish" and item["change"] > 0:
            reasons["momentum"] = "Positive daily return in the bullish trend regime"
        if item["regime"] == "Bearish" and item["change"] < 0:
            reasons["downtrend"] = "Negative daily return in the bearish trend regime"
        if (item["relative_volume"] or 0) >= 1.5:
            reasons["unusual-volume"] = "Latest volume is at least 1.5 times its prior 20-session average"
        if (item["volatility"] or 0) >= 0.35:
            reasons["high-volatility"] = "Annualized 20-session volatility is at least 35%"
        if condition != "all" and condition not in reasons:
            continue
        candidates.append({**item, "reasons": list(reasons.values()) or ["No scanner condition matched"]})
    if order_by == "symbol":
        candidates.sort(key=lambda item: item["symbol"])
    else:
        candidates.sort(key=lambda item: (item[order_by] is None, -(item[order_by] or 0), item["symbol"]))
    return {
        "candidates": candidates,
        "unavailable": universe["unavailable"],
        "kind": mode,
        "validation": "Observed screening conditions; strategy edge is unvalidated",
    }

"""Market data and research routes with explicit availability and provenance."""

import math
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from engines import catalogue, market_data
from engines.backtesting import STRATEGIES, BacktestConfig, compare, relative_returns, signal, strategy_details
from engines.execution import ExchangeCommand, match
from engines.financial_math import TradePlan, calculate
from engines.indicators import technical
from engines.prediction import evaluate
from quantengine import live_state
from quantengine.auth import current, rate_limit, timestamp
from quantengine.db import SavedStrategy, WorkspaceEvaluation, transaction
from quantengine.market_workspace import Feed, Mode, account_for, authorized_upstox

router = APIRouter(tags=["research"])


@router.get("/market-integrations")
def integrations(request: Request):
    account = account_for(request, required=True)
    authorized = authorized_upstox(account)
    chosen = account.profile.get("research_source")
    if chosen not in ("synthetic", "historical", "upstox"):
        chosen = "upstox" if authorized else "synthetic"
    return {"upstox": authorized, "preferred": chosen}


def snapshot(symbol, rows, source, feed):
    meta = feed.metadata(symbol)
    return {
        "symbol": symbol,
        "name": meta["name"],
        "sector": meta["sector"],
        "exchange": meta["exchange"],
        "instrument_kind": meta["kind"],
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
        if search in key.casefold()
        or search in name.casefold()
        or any(search in alias.casefold() for alias, target in market_data.ALIASES.items() if target == key)
    ]


@router.get("/markets")
def markets(request: Request, mode: Mode = "synthetic"):
    feed = Feed(request, mode)
    if mode == "upstox":
        rate_limit(request, "provider-universe", 20, seconds=60)
    return market_universe(feed)


def market_universe(feed, *, extra=False, symbol_filter=""):
    mode = feed.mode
    symbols = [symbol for symbol in feed.symbols() if not symbol_filter or symbol_filter in symbol]
    if mode == "upstox" and symbol_filter and not symbols:
        try:
            symbols = [feed.metadata(symbol_filter)["symbol"]]
        except HTTPException:
            pass
    benchmark = ()
    if extra and symbols:
        try:
            benchmark, _ = feed.fetch("NIFTY50")
        except HTTPException:
            pass

    def fetch(symbol):
        try:
            rows, source = feed.fetch(symbol)
        except HTTPException as exc:
            return False, {"symbol": symbol, "reason": exc.detail}
        stats = technical(rows)
        item = {
            **snapshot(symbol, rows, source, feed),
            "regime": stats["regime"],
            "relative_volume": stats.get("relative_volume"),
            "volatility": stats.get("volatility"),
            "breakout": stats.get("breakout", False),
        }
        if extra:
            prior = technical(rows[:-1])["regime"]
            trend = stats["regime"]
            item.update(
                {
                    "liquidity": stats.get("liquidity_proxy"),
                    "relative": relative_returns(rows, benchmark).get(rows[-1].date),
                    "breakdown": stats["support"] is not None and rows[-1].close < stats["support"],
                    "reversal": (prior, trend) if prior != trend else None,
                }
            )
        return True, item

    if mode == "upstox":
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(fetch, symbols))
    else:
        results = [fetch(symbol) for symbol in symbols]
    return {
        "instruments": [item for ok, item in results if ok],
        "unavailable": [item for ok, item in results if not ok],
        "kind": mode,
    }


@router.get("/stocks/{symbol}")
def stock(
    symbol: str,
    request: Request,
    mode: Mode = "synthetic",
    limit: int = Query(default=120, ge=20, le=760),
    period: Literal["daily", "weekly", "monthly", "15m", "1h"] = "daily",
):
    feed = Feed(request, mode)
    report = market_stock(symbol, feed, limit, period)
    if mode == "upstox" and period == "daily":
        stream, market, quote = worker_quote(feed, symbol)
        if quote and quote.get("bar"):
            now = datetime.now(UTC)
            live = live_state.quote_view(quote, market, stream, report["symbol"], now)
            candle = market_data.Candle(**quote["bar"])
            rows, _ = feed.fetch(symbol)
            if live["classification"] in ("Live Data", "Delayed Data") and candle.date > rows[-1].date:
                provisional = (*rows, candle)
                report["candles"] = market_data.chart(provisional[-limit:])
                report["technical"].update(technical(provisional, extended=True))
                report["partial_candle"] = {"as_of": live["as_of"], "classification": live["classification"]}
    return report


def worker_quote(feed, symbol):
    state = live_state.load(feed.db_engine, feed.account.id, "stream", "calendar")
    stream = state.get("stream", {})
    return stream, state.get("calendar", {}), stream.get("quotes", {}).get(market_data.canonical(symbol))


@router.get("/stocks/{symbol}/quote")
def provider_quote(symbol: str, request: Request):
    from engines.upstox import snapshot as quote_snapshot

    feed = Feed(request, "upstox")
    rate_limit(request, "provider-quote", 90, seconds=60)
    stream, market, quote = worker_quote(feed, symbol)
    if quote:
        return live_state.quote_view(quote, market, stream, market_data.canonical(symbol), datetime.now(UTC))
    snapshot = live_state.load(feed.db_engine, feed.account.id, "overview").get("overview", {}).get("quotes", {})
    if item := snapshot.get(market_data.canonical(symbol)):
        return live_state.quote_view(item, market, stream, market_data.canonical(symbol), datetime.now(UTC))
    try:
        return provider_call(quote_snapshot, symbol, feed)
    except KeyError as exc:
        raise HTTPException(404, "Unknown market symbol") from exc
    except LookupError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.get("/market-news/{symbol}")
def market_news(symbol: str, request: Request):
    from engines.upstox import headlines

    feed = Feed(request, "upstox")
    rate_limit(request, "provider-news", 40, seconds=60)
    try:
        return provider_call(headlines, symbol, feed)
    except KeyError as exc:
        raise HTTPException(404, "Unknown news instrument") from exc
    except (LookupError, TypeError) as exc:
        raise HTTPException(503, str(exc)) from exc


def provider_call(getter, symbol, feed):
    symbol = market_data.canonical(symbol)
    key = feed.metadata(symbol)["instrument_key"]
    from engines.upstox import KEYS

    return getter(symbol) if KEYS.get(symbol) == key else getter(symbol, key)


def practice_signal(stats):
    short, long, rsi = (stats.get(key) for key in ("ema12", "ema26", "rsi14"))
    if short is None or long is None or rsi is None:
        return {"direction": "Hold", "reason": "There are too few observations for the EMA and RSI rule."}
    if short > long and rsi > 50:
        return {"direction": "Buy", "reason": "The 12-day EMA is above the 26-day EMA and RSI is above 50."}
    if short < long and rsi < 50:
        return {"direction": "Sell", "reason": "The 12-day EMA is below the 26-day EMA and RSI is below 50."}
    return {"direction": "Hold", "reason": "The EMA trend and RSI momentum do not agree on a direction."}


def market_stock(symbol, feed, limit, period="daily"):
    symbol = market_data.canonical(symbol)
    rows, source = feed.fetch(symbol)
    stats = technical(rows, extended=True)
    try:
        benchmark, _ = feed.fetch("NIFTY50")
        benchmark_by_date = {row.date: row.close for row in benchmark}
        matched = [(row.close, benchmark_by_date[row.date]) for row in rows if row.date in benchmark_by_date]
        if len(matched) >= 21 and rows[-1].date in benchmark_by_date:
            stats["relative_strength_20"] = (matched[-1][0] / matched[-21][0]) / (
                matched[-1][1] / matched[-21][1]
            ) - 1
    except HTTPException:
        pass
    sector_symbol = catalogue.SECTOR_INDEX.get(feed.metadata(symbol)["sector"])
    if sector_symbol:
        try:
            sector_rows, _ = feed.fetch(sector_symbol)
            stats["sector_relative_strength_20"] = relative_returns(rows, sector_rows).get(rows[-1].date)
            stats["sector_benchmark"] = sector_symbol
        except HTTPException:
            pass
    returns = {str(n): rows[-1].close / rows[-n - 1].close - 1 for n in (1, 5, 20, 60, 252) if len(rows) > n}
    stats["momentum_20"] = returns.get("20")
    if period in ("15m", "1h"):
        if feed.mode != "upstox":
            raise HTTPException(422, "Intraday candles require authorized Upstox data")
        from engines.upstox import intraday

        try:
            candles = intraday(feed.metadata(symbol)["instrument_key"], period)[-limit:]
        except LookupError as exc:
            raise HTTPException(503, str(exc)) from exc
    else:
        candles = market_data.chart(market_data.aggregate(rows, period)[-limit:])
    return {
        **snapshot(symbol, rows, source, feed),
        "candles": candles,
        "returns": returns,
        "chart_period": period,
        "technical": stats,
        "practice_signal": practice_signal(stats) if feed.mode == "synthetic" else None,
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
def pretrade(data: PreTrade, request: Request):
    feed = Feed(request, data.mode)
    rate_limit(request, "pretrade", 20, seconds=60)
    try:
        report = market_stock(data.symbol, feed, 20)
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
    rows, _ = feed.fetch(data.symbol)
    config = BacktestConfig(max_hold=data.plan.holding_sessions)
    relative = benchmark_returns(rows, feed)
    sectors = sector_context(data.symbol, rows, feed)
    candidate = None
    if len(rows) >= 100:
        for name in (
            "volume_breakout",
            "breakout",
            "sector_rotation",
            "multi_factor",
            "relative",
            "ema_cross",
            "macd",
            "rsi",
            "bollinger",
            "ema",
        ):
            if signal(name, rows[-250:], config.lookback, relative.get(rows[-1].date), sectors.get(rows[-1].date)):
                item = compare(rows[-760:], [name], config, data.mode, relative, sectors)["reports"][0]
                evidence = item["holdout"]
                candidate = {
                    **strategy_details(name, config),
                    "holdout": {
                        key: evidence[key]
                        for key in (
                            "net_return",
                            "max_drawdown",
                            "win_rate",
                            "trade_count",
                            "benchmark_return",
                            "expectancy",
                        )
                    },
                    "evidence_issues": item["evidence_issues"],
                }
                break
    if data.mode == "upstox" and report["symbol"] != "NIFTY50":
        from engines.upstox import headlines, key_ratios

        def optional(fetch):
            try:
                return provider_call(fetch, report["symbol"], feed)
            except (LookupError, TypeError):
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            news, fundamentals = pool.map(optional, (headlines, key_ratios))
        report.update({"news": news, "fundamentals": fundamentals})
    reasons = [
        "Trade-specific target, stop and expiry probabilities have not been independently validated",
        "No strategy has passed independent forward validation",
    ]
    if report["data"]["freshness"] == "stale":
        reasons.append("Historical observations are stale and cannot support a current trade hypothesis")
    if data.mode == "synthetic":
        reasons.append("Synthetic candle history is for demonstration")
    else:
        reasons.append("Historical closing data cannot support an actionable current market signal")
    if data.side == "exit":
        reasons.append("Exit research assumes an existing long. The calculator illustrates a new long plan.")
    result = calculate(data.plan)
    if not result["quantity"]:
        reasons.append("The proposed size is zero under the configured capital and risk constraints")
    return {
        "outcome": "NO TRADE",
        "market": report,
        "candidate": candidate,
        "invalidation": [
            "The completed close crosses the planned stop",
            "Observed liquidity cannot support the proposed size",
            "New data no longer supports the candidate rule",
            "The planned horizon expires",
        ],
        "holding_sessions": data.plan.holding_sessions,
        "hypothetical": {"entry": data.plan.entry, "stop": data.plan.stop, "target": data.plan.target},
        "practice_available": data.mode == "synthetic" and data.side == "buy" and result["quantity"] > 0,
        "plan": result,
        "reasons": reasons,
        "prediction": "INSUFFICIENT PREDICTIVE EVIDENCE",
    }


class BacktestRequest(BaseModel):
    symbol: str
    mode: Mode = "synthetic"
    strategies: list[str] = Field(min_length=1, max_length=12)
    config: BacktestConfig = Field(default_factory=BacktestConfig)


class StrategyPreset(BacktestRequest):
    name: str = Field(min_length=1, max_length=80, pattern=r".*\S.*")


def preset_view(item):
    return {"id": item.id, "name": item.name, **item.parameters}


@router.get("/saved-strategies")
def saved_strategies(request: Request):
    with transaction(request.app.state.engine) as db:
        account = current(db, request)
        return [
            preset_view(item)
            for item in db.scalars(
                select(SavedStrategy)
                .where(SavedStrategy.account_id == account.id)
                .order_by(SavedStrategy.created.desc(), SavedStrategy.id)
            )
        ]


@router.post("/saved-strategies", status_code=201)
def save_strategy(data: StrategyPreset, request: Request):
    rate_limit(request, "save-strategy", 20, seconds=60)
    if set(data.strategies) - STRATEGIES.keys():
        raise HTTPException(422, "Choose supported strategies")
    feed = Feed(request, data.mode)
    symbol = market_data.canonical(data.symbol)
    feed.metadata(symbol)
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        count = db.scalar(
            select(func.count()).select_from(SavedStrategy).where(SavedStrategy.account_id == account.id)
        )
        if count >= 50:
            raise HTTPException(409, "Remove a saved strategy before adding another")
        item = SavedStrategy(
            account_id=account.id,
            id=uuid4().hex,
            name=data.name.strip(),
            parameters={**data.model_dump(mode="json", exclude={"name"}), "symbol": symbol},
            created=timestamp(),
        )
        db.add(item)
        return preset_view(item)


@router.delete("/saved-strategies/{item_id}", status_code=204)
def delete_strategy(item_id: str, request: Request):
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        item = db.get(SavedStrategy, (account.id, item_id))
        if item is None:
            raise HTTPException(404, "Saved strategy not found")
        db.delete(item)


def benchmark_returns(rows, feed):
    try:
        benchmark, _ = feed.fetch("NIFTY50")
    except HTTPException:
        return {}
    return relative_returns(rows, benchmark)


def sector_context(symbol, rows, feed):
    sector_symbol = catalogue.SECTOR_INDEX.get(feed.metadata(symbol)["sector"])
    if not sector_symbol:
        return {}
    try:
        sector, _ = feed.fetch(sector_symbol)
        benchmark, _ = feed.fetch("NIFTY50")
    except HTTPException:
        return {}
    leadership = relative_returns(sector, benchmark)
    stock_relative = relative_returns(rows, sector)
    return {
        day: (performance, stock_relative[day]) for day, performance in leadership.items() if day in stock_relative
    }


@router.get("/strategies")
def strategies():
    return {key: strategy_details(key, BacktestConfig()) for key in STRATEGIES}


@router.post("/backtests")
def backtest(data: BacktestRequest, request: Request):
    feed = Feed(request, data.mode)
    rate_limit(request, "backtests", 20, seconds=60)
    unique = list(dict.fromkeys(data.strategies))
    if set(unique) - STRATEGIES.keys():
        raise HTTPException(422, "Choose supported strategies")
    rows, provenance = feed.fetch(data.symbol)
    if len(rows) < 100:
        raise HTTPException(422, "A backtest needs at least 100 candles")
    return {
        "data": provenance,
        "config": data.config,
        **compare(
            rows[-1600:],
            unique,
            data.config,
            data.mode,
            benchmark_returns(rows, feed),
            sector_context(data.symbol, rows, feed) if "sector_rotation" in unique else None,
        ),
    }


@router.get("/prediction-audit")
def prediction_audit(request: Request):
    account = account_for(request, required=True)
    if not authorized_upstox(account):
        raise HTTPException(403, "Historical prediction audit is restricted to the configured data owner")
    path = Path(__file__).with_name("prediction_audit.json")
    if not path.is_file():
        raise HTTPException(404, "No measured audit is available")
    return FileResponse(path, media_type="application/json")


@router.get("/advanced-model-audit")
def advanced_model_audit(request: Request):
    account = account_for(request, required=True)
    if not authorized_upstox(account):
        raise HTTPException(403, "Model research is restricted to the configured data owner")
    path = Path(__file__).with_name("advanced_model_audit.json")
    if not path.is_file():
        raise HTTPException(404, "No completed advanced audit is available")
    return FileResponse(path, media_type="application/json")


@router.get("/prospective-research")
def prospective_research(request: Request):
    import os

    import psycopg

    from quantengine.shadow_metrics import read_shadow_metrics

    account = account_for(request, required=True)
    if not authorized_upstox(account):
        raise HTTPException(403, "Prospective research is restricted to the configured data owner")
    dsn = os.getenv("QE_RESEARCH_READER_DSN")
    if not dsn:
        return {"configured": False, "signal": "NO TRADE"}
    try:
        return {"configured": True, **read_shadow_metrics(dsn)}
    except psycopg.Error as exc:
        raise HTTPException(503, "Research journal temporarily unavailable") from exc


@router.get("/predictions/{symbol}")
def predictions(
    symbol: str,
    request: Request,
    horizon: int = 5,
    mode: Mode = "synthetic",
    algorithm: Literal["logistic", "xgboost", "lightgbm"] = "logistic",
):
    if horizon not in (1, 5, 20):
        raise HTTPException(422, "Horizon must be 1, 5 or 20 sessions")
    feed = Feed(request, mode)
    rate_limit(request, "prediction", 12, seconds=60)
    rows, source = feed.fetch(symbol)
    try:
        benchmark, benchmark_source = feed.fetch("NIFTY50")
    except HTTPException:
        benchmark, benchmark_source = (), {}
    sector = ()
    sector_source = {}
    if sector_symbol := catalogue.SECTOR_INDEX.get(feed.metadata(symbol)["sector"]):
        try:
            sector, sector_source = feed.fetch(sector_symbol)
        except HTTPException:
            pass
    evaluation = dict(
        evaluate(rows[-2000:], horizon, source["dataset_version"], mode, algorithm, benchmark, sector)
    )
    evaluation.pop("_shadow_candidate", None)
    evaluation["feature_sources"] = {
        "instrument": source["dataset_version"],
        "benchmark": benchmark_source.get("dataset_version"),
        "sector": sector_source.get("dataset_version"),
    }
    owner = account_for(request, required=True).id
    if validation := evaluation["validation"]:
        key = (owner, market_data.canonical(symbol), validation["evaluation_id"])
        try:
            with transaction(request.app.state.engine, write=True) as db:
                if db.get(WorkspaceEvaluation, key) is None:
                    db.add(
                        WorkspaceEvaluation(
                            account_id=owner,
                            symbol=key[1],
                            evaluation_id=key[2],
                            source=mode,
                            result={"data": source, **evaluation},
                            created=timestamp(),
                        )
                    )
        except IntegrityError:
            with transaction(request.app.state.engine) as db:
                if db.get(WorkspaceEvaluation, key) is None:
                    raise
    return {"data": source, **evaluation}


@router.get("/prediction-history/{symbol}")
def prediction_history(symbol: str, request: Request, mode: Mode = "synthetic"):
    Feed(request, mode)
    owner = account_for(request, required=True).id
    with transaction(request.app.state.engine) as db:
        query = (
            select(WorkspaceEvaluation)
            .where(
                WorkspaceEvaluation.account_id == owner,
                WorkspaceEvaluation.symbol == market_data.canonical(symbol),
                WorkspaceEvaluation.source == mode,
            )
            .order_by(WorkspaceEvaluation.created.desc(), WorkspaceEvaluation.evaluation_id)
            .limit(20)
        )
        return [row.result for row in db.scalars(query)]


class OptimizationRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=20)
    mode: Mode = "synthetic"
    strategy: str
    trials: int = Field(default=8, ge=3, le=15)


@router.post("/optimizations")
def optimization(data: OptimizationRequest, request: Request):
    from engines.optimization import optimize

    feed = Feed(request, data.mode)
    rate_limit(request, "optimization", 4, seconds=120)
    if data.strategy not in STRATEGIES or data.strategy in {"relative", "sector_rotation"}:
        raise HTTPException(422, "Choose a supported strategy")
    rows, provenance = feed.fetch(data.symbol)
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
    request: Request,
    mode: Mode = "synthetic",
    condition: Literal[
        "breakout",
        "momentum",
        "unusual-volume",
        "downtrend",
        "exit",
        "high-volatility",
        "reversal",
        "relative-strength",
        "validated",
        "all",
    ] = "all",
    order_by: Literal["symbol", "change", "relative_volume", "volatility"] = "change",
    sector: str = Query(default="", max_length=40),
    horizon: int = 5,
    regime: Literal["all", "Bullish", "Bearish", "Sideways"] = "all",
    min_liquidity: int = Query(default=0, ge=0, le=1000000000),
    max_risk: float = Query(default=100, gt=0, le=100),
    company: str = Query(default="", max_length=20),
):
    if horizon not in (1, 5, 20):
        raise HTTPException(422, "Horizon must be 1, 5 or 20 sessions")
    feed = Feed(request, mode)
    if mode == "upstox":
        rate_limit(request, "provider-universe", 20, seconds=60)
    universe = market_universe(feed, extra=True, symbol_filter=company.upper().strip())
    candidates = []
    for item in universe["instruments"]:
        if item["symbol"] == "NIFTY50" or (sector and item["sector"] != sector):
            continue
        if regime != "all" and item["regime"] != regime:
            continue
        if min_liquidity and (item["liquidity"] is None or item["liquidity"] < min_liquidity):
            continue
        risk = item["volatility"] * math.sqrt(horizon / 252) if item["volatility"] is not None else None
        if max_risk < 100 and (risk is None or risk * 100 > max_risk):
            continue
        reasons = {}
        if item["breakout"]:
            reasons["breakout"] = "Close exceeds the prior 20-session high"
        if item["regime"] == "Bullish" and item["change"] > 0:
            reasons["momentum"] = "Positive daily return in the bullish trend regime"
        if item["regime"] == "Bearish" and item["change"] < 0:
            reasons["downtrend"] = "Negative daily return in the bearish trend regime"
        if item["breakdown"]:
            reasons["exit"] = "Close fell below the prior 20-session low; review hypothetical long invalidation"
        if (item["relative_volume"] or 0) >= 1.5:
            reasons["unusual-volume"] = "Latest volume is at least 1.5 times its prior 20-session average"
        if (item["volatility"] or 0) >= 0.35:
            reasons["high-volatility"] = "Annualized 20-session volatility is at least 35%"
        if item["reversal"] and item["reversal"][1] != "Sideways" and item["reversal"][0] != "Insufficient data":
            reasons["reversal"] = f"Trend regime moved from {item['reversal'][0]} to {item['reversal'][1]}"
        if (item["relative"] or 0) > 0.02:
            reasons["relative-strength"] = "20 common-session relative return exceeds 2% against Nifty 50"
        if condition != "all" and condition not in reasons:
            continue
        candidates.append(
            {**item, "horizon_risk": risk, "reasons": list(reasons.values()) or ["No scanner condition matched"]}
        )
    if order_by == "symbol":
        candidates.sort(key=lambda item: item["symbol"])
    else:
        candidates.sort(key=lambda item: (item[order_by] is None, -(item[order_by] or 0), item["symbol"]))
    return {
        "candidates": candidates,
        "unavailable": universe["unavailable"],
        "kind": mode,
        "validation": "No strategy has independent forward validation"
        if condition == "validated"
        else "Observed screening conditions; strategy edge is unvalidated",
    }

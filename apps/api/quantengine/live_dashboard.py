"""Shared market dashboard for both workspace modes."""

import json
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from statistics import mean
from xml.etree import ElementTree

import httpx
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import func, select

from engines import live_market, market_data
from engines.indicators import technical
from quantengine import live_state
from quantengine.db import MarketInstrument, ShadowForecast, transaction
from quantengine.market_overview import rbi_releases
from quantengine.market_workspace import Feed, Mode, account_for, authorized_upstox

router = APIRouter(prefix="/live-market", tags=["live market"])


@lru_cache(maxsize=2)
def public_news(_interval):
    failed = False
    try:
        if articles := rbi_releases():
            return {"items": articles, "saved_at": int(datetime.now(UTC).timestamp())}
    except (httpx.HTTPError, ElementTree.ParseError, ValueError):
        failed = True
    snapshot = json.loads(Path(__file__).with_name("rbi_demo_snapshot.json").read_text())
    return {
        "items": [
            {**item, "source": "RBI press releases", "publisher": "Reserve Bank of India", "category": "RBI"}
            for item in snapshot
        ],
        "archived": True,
        "refresh_failed": failed,
    }


def scorecard(engine, owner):
    groups = defaultdict(list)
    with transaction(engine) as db:
        trials = db.scalars(
            select(ShadowForecast).where(ShadowForecast.account_id == owner, ShadowForecast.source == "upstox")
        )
        for row in trials:
            groups[row.payload["algorithm"], row.payload["horizon"]].append(row.outcome)
    results = []
    for (algorithm, horizon), outcomes in sorted(groups.items()):
        scored = [item for item in outcomes if item]
        results.append(
            {
                "algorithm": algorithm,
                "horizon": horizon,
                "pending": outcomes.count(None),
                "resolved": len(scored),
                "accuracy": mean(item["correct"] for item in scored) if scored else None,
                "brier": mean(item["brier"] for item in scored) if scored else None,
                "log_loss": mean(item["log_loss"] for item in scored) if scored else None,
                "scored_through": max((item["date"] for item in scored), default=None),
            }
        )
    return results


def observations(feed):
    result = {}
    for symbol in feed.symbols():
        try:
            rows, info = feed.fetch(symbol)
        except HTTPException as exc:
            if exc.status_code not in (404, 503):
                raise
            continue
        item = feed.metadata(symbol)
        if item["kind"] == "equity" or symbol in live_market.MAJOR_INDICES:
            result[symbol] = {
                "price": rows[-1].close,
                "change": rows[-1].close / rows[-2].close - 1,
                "volume": rows[-1].volume,
                "as_of": info["as_of"],
                "source": info["source"],
                "name": item["name"],
                "sector": item["sector"],
                "kind": item["kind"],
                "previous_close": rows[-2].close,
                "open": rows[-1].open,
                "high": rows[-1].high,
                "low": rows[-1].low,
                "classification": "Demo Data" if feed.mode == "synthetic" else "Historical Data",
                "regime": technical(rows)["regime"],
            }
    return result


def observation_date(value):
    if "T" in value:
        return datetime.fromisoformat(value).astimezone(market_data.EXCHANGE_TIMEZONE).date().isoformat()
    return value


def ranked(rows, *, timestamp, session):
    eligible = [
        {"symbol": symbol, **row}
        for symbol, row in rows.items()
        if row["kind"] == "equity"
        and row["change"] is not None
        and row["classification"] != "Disconnected"
        and observation_date(row["as_of"]) == timestamp
        and (session != "open" or row["classification"] != "Historical Data")
    ]
    sectors = defaultdict(list)
    for row in eligible:
        if row["sector"] not in ("Unclassified", "Unknown", ""):
            sectors[row["sector"]].append(row["change"])
    ordered = sorted(eligible, key=lambda row: row["change"])
    by_value = sorted(
        (row for row in eligible if row.get("volume")), key=lambda row: row["price"] * row["volume"], reverse=True
    )
    return {
        "breadth": {
            "advancing": sum(row["change"] > 0 for row in eligible),
            "declining": sum(row["change"] < 0 for row in eligible),
            "unchanged": sum(row["change"] == 0 for row in eligible),
        },
        "active": by_value[:8],
        "heatmap": sorted(eligible, key=lambda row: abs(row["change"]), reverse=True)[:36],
        "gainers": [row for row in reversed(ordered) if row["change"] > 0][:8],
        "losers": [row for row in ordered if row["change"] < 0][:8],
        "sectors": [
            {"name": name, "change": mean(values), "count": len(values)}
            for name, values in sorted(sectors.items())
        ],
        "coverage": len(eligible),
    }


@router.get("")
def dashboard(request: Request, mode: Mode = "synthetic"):
    now = datetime.now(UTC)
    account = account_for(request, required=True)
    owner = account.id
    engine = request.app.state.engine
    current_session = "unknown"
    data_status = "Disconnected"
    calendar = stream = daily = news = metadata = events = overview = {}
    quotes = {}
    accuracy = []
    if mode == "upstox" and authorized_upstox(account):
        state = live_state.load(
            engine, owner, "calendar", "stream", "daily", "news", "metadata", "overview", "events"
        )
        overview, events = state.get("overview", {}), state.get("events", {})
        calendar, stream, daily, news, metadata = (
            state.get(key, {}) for key in ("calendar", "stream", "daily", "news", "metadata")
        )
        current_session = live_market.phase(calendar, "NSE", now)
        rest = overview.get("quotes", {})
        current_quotes = dict(rest)
        for symbol, row in stream.get("quotes", {}).items():
            snapshot = rest.get(symbol, {})
            exchange_open = live_market.phase(calendar, live_market.exchange_for(symbol), now) == "open"
            if (
                row["as_of"] >= snapshot.get("as_of", "") and exchange_open and live_state.connected(stream, now)
            ) or not snapshot:
                current_quotes[symbol] = {**row, "sparkline": snapshot.get("sparkline", [])}
        visible_symbols = set(current_quotes) | {item["symbol"] for item in daily.get("research", [])}
        with transaction(engine) as db:
            instruments = {
                row.symbol: {"name": row.name, "sector": row.sector, "kind": row.kind}
                for row in db.scalars(select(MarketInstrument).where(MarketInstrument.symbol.in_(visible_symbols)))
            }
        for symbol, item in current_quotes.items():
            fallback = live_market.MAJOR_INDICES.get(symbol, symbol)
            instrument = instruments.get(
                symbol,
                {
                    "name": fallback,
                    "sector": "Unclassified",
                    "kind": "index" if symbol in live_market.MAJOR_INDICES else "equity",
                },
            )
            quotes[symbol] = {**live_state.quote_view(item, calendar, stream, symbol, now), **instrument}
        if current_session != "open":
            for item in daily.get("research", []):
                symbol = item["symbol"]
                stamp = observation_date(quotes.get(symbol, {}).get("as_of", ""))
                if stamp >= daily["as_of"]:
                    continue
                name = live_market.MAJOR_INDICES.get(symbol, symbol)
                info = instruments.get(
                    symbol,
                    {
                        "name": name,
                        "sector": "Unclassified",
                        "kind": "index" if symbol in live_market.MAJOR_INDICES else "equity",
                    },
                )
                quotes[symbol] = {
                    **item,
                    **info,
                    "price": item["close"],
                    "as_of": daily["as_of"],
                    "classification": "Historical Data",
                    "source": "Upstox completed candles",
                }
        benchmark = quotes.get("NIFTY50")
        if benchmark:
            data_status = benchmark["classification"]
        accuracy = scorecard(engine, owner)
    elif mode != "upstox":
        quotes = observations(Feed(request, mode))
        data_status = "Demo Data" if mode == "synthetic" else "Historical Data"
    if account.demo:
        news = public_news(int(now.timestamp()) // 600)
    observation = max(
        (observation_date(row["as_of"]) for row in quotes.values() if row["classification"] != "Disconnected"),
        default=None,
    )
    with transaction(engine) as db:
        listed = dict(
            db.execute(
                select(MarketInstrument.exchange, func.count())
                .where(MarketInstrument.kind == "equity")
                .group_by(MarketInstrument.exchange)
            ).all()
        )
    ranked_view = ranked(quotes, timestamp=observation, session=current_session)
    for value in quotes.values():
        if value.get("previous_close"):
            value["points"] = value["price"] - value["previous_close"]
    recent_news = [
        article
        for article in news.get("items", [])
        if news.get("archived") or datetime.fromisoformat(article["as_of"]) >= now - timedelta(days=7)
    ]
    return {
        "mode": mode,
        "market_status": live_market.SESSION_LABELS[current_session],
        "data_status": data_status,
        "observed_through": observation,
        "latest_quote_at": max(
            (
                row["as_of"]
                for row in quotes.values()
                if "T" in row["as_of"] and row["classification"] != "Disconnected"
            ),
            default=None,
        ),
        "feed_connected": live_state.connected(stream, now),
        "feed_as_of": stream.get("frame_at"),
        "calendar_as_of": calendar.get("refreshed_at"),
        "holiday": calendar.get("exchanges", {}).get("NSE", {}).get("holiday"),
        "benchmarks": [
            {"symbol": symbol, "name": name, "quote": quotes.get(symbol)}
            for symbol, name in live_market.MAJOR_INDICES.items()
        ],
        **ranked_view,
        "universe": "Verified Nifty constituents, core symbols and configured watchlist"
        if mode == "upstox"
        else "Available authorized CSV instruments"
        if mode == "historical"
        else "Synthetic demonstration instruments",
        "catalogue_counts": listed,
        "watchlist": [{"symbol": symbol, "quote": quotes.get(symbol)} for symbol in account.watchlist],
        "events": events.get("items", []),
        "news": recent_news,
        "news_archived": bool(news.get("archived")),
        "news_failed": bool(news.get("refresh_failed")),
        "snapshot_failed": bool(overview)
        and (not overview.get("successful") or bool(overview.get("failed_batches"))),
        "news_refreshed": news.get("saved_at"),
        "daily": daily or None,
        "forecast_accuracy": accuracy,
        "authorized": authorized_upstox(account),
        "membership_lists": metadata.get("available_indexes", []),
    }

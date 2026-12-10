"""Shared market dashboard for both workspace modes."""

from collections import defaultdict
from datetime import UTC, datetime
from statistics import mean

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from engines import live_market, market_data
from engines.indicators import technical
from quantengine import live_state
from quantengine.db import MarketInstrument, ShadowForecast, transaction
from quantengine.market_workspace import Feed, Mode, account_for, authorized_upstox

router = APIRouter(prefix="/live-market", tags=["live market"])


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
        if item["kind"] == "equity" or symbol in live_market.BENCHMARKS:
            result[symbol] = {
                "price": rows[-1].close,
                "change": rows[-1].close / rows[-2].close - 1,
                "volume": rows[-1].volume,
                "as_of": info["as_of"],
                "source": info["source"],
                "name": item["name"],
                "sector": item["sector"],
                "kind": item["kind"],
                "classification": "Demo Data" if feed.mode == "synthetic" else "Historical Data",
                "regime": technical(rows)["regime"],
            }
    return result


def ranked(rows, *, timestamp, session):
    eligible = [
        {"symbol": symbol, **row}
        for symbol, row in rows.items()
        if row["kind"] == "equity"
        and row["change"] is not None
        and row["classification"] != "Disconnected"
        and (
            datetime.fromisoformat(row["as_of"]).astimezone(market_data.EXCHANGE_TIMEZONE).date().isoformat()
            if "T" in row["as_of"]
            else row["as_of"]
        )
        == timestamp
        and (session != "open" or row["classification"] != "Historical Data")
    ]
    sectors = defaultdict(list)
    for row in eligible:
        if row["sector"] not in ("Unclassified", "Unknown", ""):
            sectors[row["sector"]].append(row["change"])
    ordered = sorted(eligible, key=lambda row: row["change"])
    return {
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
    calendar = stream = daily = news = metadata = {}
    quotes = {}
    accuracy = []
    if mode == "upstox" and authorized_upstox(account):
        state = live_state.load(engine, owner, "calendar", "stream", "daily", "news", "metadata")
        calendar, stream, daily, news, metadata = (
            state.get(key, {}) for key in ("calendar", "stream", "daily", "news", "metadata")
        )
        current_session = live_market.phase(calendar, "NSE", now)
        current_quotes = stream.get("quotes", {})
        with transaction(engine) as db:
            instruments = {
                row.symbol: {"name": row.name, "sector": row.sector, "kind": row.kind}
                for row in db.scalars(select(MarketInstrument).where(MarketInstrument.symbol.in_(current_quotes)))
            }
        for symbol, item in current_quotes.items():
            fallback = live_market.BENCHMARKS.get(symbol, (symbol, None))[0]
            instrument = instruments.get(
                symbol,
                {
                    "name": fallback,
                    "sector": "Unclassified",
                    "kind": "index" if symbol in live_market.BENCHMARKS else "equity",
                },
            )
            quotes[symbol] = {**live_state.quote_view(item, calendar, stream, symbol, now), **instrument}
        if current_session != "open":
            for item in daily.get("research", []):
                symbol = item["symbol"]
                stamp = quotes.get(symbol, {}).get("as_of", "")[:10]
                if stamp >= daily["as_of"]:
                    continue
                name = live_market.BENCHMARKS.get(symbol, (symbol, None))[0]
                info = instruments.get(
                    symbol,
                    {
                        "name": name,
                        "sector": "Unclassified",
                        "kind": "index" if symbol in live_market.BENCHMARKS else "equity",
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
    observation = max(
        (
            datetime.fromisoformat(row["as_of"]).astimezone(market_data.EXCHANGE_TIMEZONE).date().isoformat()
            if "T" in row["as_of"]
            else row["as_of"]
            for row in quotes.values()
            if row["classification"] != "Disconnected"
        ),
        default=None,
    )
    return {
        "mode": mode,
        "market_status": live_market.SESSION_LABELS[current_session],
        "data_status": data_status,
        "observed_through": observation,
        "feed_connected": live_state.connected(stream, now),
        "feed_as_of": stream.get("frame_at"),
        "calendar_as_of": calendar.get("refreshed_at"),
        "holiday": calendar.get("exchanges", {}).get("NSE", {}).get("holiday"),
        "benchmarks": [
            {"symbol": symbol, "name": name, "quote": quotes.get(symbol)}
            for symbol, (name, _) in live_market.BENCHMARKS.items()
        ],
        **ranked(quotes, timestamp=observation, session=current_session),
        "news": news.get("items", []),
        "news_refreshed": news.get("saved_at"),
        "daily": daily or None,
        "forecast_accuracy": accuracy,
        "authorized": authorized_upstox(account),
        "membership_lists": metadata.get("available_indexes", []),
    }

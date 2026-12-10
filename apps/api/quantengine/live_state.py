"""Private persistence contracts shared by the live worker and the HTTP API."""

import os
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from engines import live_market, market_data
from quantengine.auth import timestamp
from quantengine.db import LiveMarketState, transaction


def load(engine, owner, *channels):
    with transaction(engine) as db:
        rows = db.scalars(
            select(LiveMarketState).where(
                LiveMarketState.account_id == owner, LiveMarketState.channel.in_(channels)
            )
        )
        return {row.channel: {**row.payload, "saved_at": row.updated} for row in rows}


def save(engine, owner, channel, payload):
    with transaction(engine, write=True) as db:
        row = db.get(LiveMarketState, (owner, channel))
        if row is None:
            db.add(LiveMarketState(account_id=owner, channel=channel, payload=payload, updated=timestamp()))
        else:
            row.payload = payload
            row.updated = timestamp()


def connected(stream, now):
    return bool(
        stream.get("connected") and 0 <= now.timestamp() - stream["saved_at"] <= live_market.HEARTBEAT_SECONDS
    )


def quote_view(quote, market, stream, symbol, now):
    exchange = live_market.exchange_for(symbol)
    session = live_market.phase(market, exchange, now)
    return {
        **{key: value for key, value in quote.items() if key not in ("bar", "stream_update")},
        "session": live_market.SESSION_LABELS[session],
        "open": (quote.get("bar") or {}).get("open"),
        "high": (quote.get("bar") or {}).get("high"),
        "low": (quote.get("bar") or {}).get("low"),
        "classification": live_market.freshness(
            quote,
            now=now,
            session=session,
            connected=connected(stream, now) or quote.get("rest_snapshot", False),
            entitlement=os.getenv("QUANTENGINE_UPSTOX_QUOTE_ENTITLEMENT", "snapshot"),
        ),
        "source": f"Upstox {exchange} " + ("REST snapshot" if quote.get("rest_snapshot") else "WebSocket"),
    }


def completed_date(engine, owner, now=None, exchange="NSE"):
    now = now or datetime.now(UTC)
    calendar = load(engine, owner, "calendar").get("calendar", {})
    today = now.astimezone(market_data.EXCHANGE_TIMEZONE).date()
    if calendar.get("date") == str(today):
        slots = calendar.get("exchanges", {}).get(exchange, {}).get("slots", [])
        if slots and now >= datetime.fromisoformat(slots[-1]["closes"]) + timedelta(minutes=15):
            return today
    return today - timedelta(days=1)

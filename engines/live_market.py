"""Exchange phases and timestamp checks for the private Upstox feed."""

import json
import math
from dataclasses import asdict
from datetime import UTC, datetime, time, timedelta
from uuid import uuid4

from google.protobuf.message import DecodeError

from engines.market_data import EXCHANGE_TIMEZONE, Candle
from engines.upstox_protocol import market_data_feed_pb2 as protocol

BENCHMARKS = {
    "NIFTY50": ("Nifty 50", "NSE_INDEX|Nifty 50"),
    "NIFTYBANK": ("Bank Nifty", "NSE_INDEX|Nifty Bank"),
    "SENSEX": ("Sensex", "BSE_INDEX|SENSEX"),
}
MAJOR_INDICES = {
    "NIFTY50": "Nifty 50",
    "SENSEX": "Sensex",
    "NIFTYBANK": "Bank Nifty",
    "NIFTYNEXT50": "Nifty Next 50",
    "NIFTY100": "Nifty 100",
    "NIFTY500": "Nifty 500",
    "NIFTYMIDCAP100": "Nifty Midcap 100",
    "NIFTYSMALLCAP100": "Nifty Smallcap 100",
    "NIFTYFINANCIAL": "Fin Nifty",
    "INDIAVIX": "India VIX",
    "NIFTYIT": "Nifty IT",
    "NIFTYAUTO": "Nifty Auto",
    "NIFTYPHARMA": "Nifty Pharma",
    "NIFTYMETAL": "Nifty Metal",
    "NIFTYFMCG": "Nifty FMCG",
}


def exchange_for(symbol):
    return "BSE" if symbol == "SENSEX" or symbol.startswith("BSE.") else "NSE"


SESSION_LABELS = {"open": "Market Open", "pre_open": "Pre-open", "closed": "Market Closed", "unknown": "Unknown"}
FRESH_SECONDS = 60
DELAYED_SECONDS = 900
HEARTBEAT_SECONDS = 40


def milliseconds(value):
    return datetime.fromtimestamp(int(value) / 1000, UTC)


def schedule(day, timings, holidays):
    sessions = {}
    for exchange in ("NSE", "BSE"):
        slots = []
        for row in timings:
            if row.get("exchange") != exchange:
                continue
            start, end = milliseconds(row["start_time"]), milliseconds(row["end_time"])
            if start.astimezone(EXCHANGE_TIMEZONE).date() != day or not timedelta(0) < end - start < timedelta(
                days=1
            ):
                raise ValueError("Invalid exchange timing")
            slots.append({"opens": start.isoformat(), "closes": end.isoformat()})
        closed_for = next(
            (
                row.get("description")
                for row in holidays
                if row["date"] == str(day) and exchange in row["closed_exchanges"]
            ),
            None,
        )
        sessions[exchange] = {"slots": sorted(slots, key=lambda slot: slot["opens"]), "holiday": closed_for}
    return sessions


def phase(calendar, exchange, now):
    day = now.astimezone(EXCHANGE_TIMEZONE).date()
    if calendar.get("date") != str(day):
        return "unknown"
    session = calendar.get("exchanges", {}).get(exchange)
    if session is None:
        return "unknown"
    for slot in session["slots"]:
        opens = datetime.fromisoformat(slot["opens"])
        closes = datetime.fromisoformat(slot["closes"])
        if opens <= now < closes:
            return "open"
        if (
            opens.astimezone(EXCHANGE_TIMEZONE).time() == time(9, 15)
            and opens - timedelta(minutes=15) <= now < opens
        ):
            return "pre_open"
    return "closed"


def freshness(quote, *, now, session, connected, entitlement):
    if not quote:
        return "Disconnected"
    stamp = datetime.fromisoformat(quote["as_of"])
    age = (now - stamp).total_seconds()
    if (
        session == "closed"
        or stamp.astimezone(EXCHANGE_TIMEZONE).date() < now.astimezone(EXCHANGE_TIMEZONE).date()
    ):
        return "Historical Data"
    if not connected or session == "unknown" or not 0 <= age <= DELAYED_SECONDS:
        return "Disconnected"
    if session == "open" and quote.get("stream_update") and entitlement == "live" and age <= FRESH_SECONDS:
        return "Live Data"
    return "Delayed Data"


def subscription(keys):
    return json.dumps(
        {"guid": uuid4().hex, "method": "sub", "data": {"mode": "full", "instrumentKeys": sorted(keys)}}
    ).encode()


def decode(frame, now, subscribed):
    if not isinstance(frame, bytes):
        raise TypeError("Expected a binary Upstox feed frame")
    try:
        message = protocol.FeedResponse.FromString(frame)
        emitted = milliseconds(message.currentTs)
    except (DecodeError, ValueError, OverflowError, OSError) as exc:
        raise ValueError("Invalid Upstox feed frame") from exc
    if not timedelta(seconds=-5) <= now - emitted <= timedelta(hours=1):
        return {}
    result = {}
    for key, feed in message.feeds.items():
        if key not in subscribed or feed.WhichOneof("FeedUnion") != "fullFeed":
            continue
        branch = feed.fullFeed.WhichOneof("FullFeedUnion")
        if not branch:
            continue
        item = getattr(feed.fullFeed, branch)
        tick = item.ltpc
        try:
            # On index events, the provider may omit LTPC trade time. Use the feed event time.
            stamp = milliseconds(tick.ltt) if tick.ltt else emitted if branch == "indexFF" else None
        except (ValueError, OverflowError, OSError):
            continue
        if (
            stamp is None
            or stamp > min(now, emitted + timedelta(seconds=5))
            or not math.isfinite(tick.ltp)
            or tick.ltp <= 0
        ):
            continue
        session_date = str(stamp.astimezone(EXCHANGE_TIMEZONE).date())
        bar = None
        for candle in item.marketOHLC.ohlc:
            if candle.interval != "1d":
                continue
            try:
                if str(milliseconds(candle.ts).astimezone(EXCHANGE_TIMEZONE).date()) != session_date:
                    continue
                row = Candle(session_date, candle.open, candle.high, candle.low, candle.close, candle.vol)
                row.validate()
                bar = asdict(row)
            except (ValueError, OverflowError, OSError):
                continue
        change = tick.ltp / tick.cp - 1 if math.isfinite(tick.cp) and tick.cp > 0 else None
        result[subscribed[key]] = {
            "price": tick.ltp,
            "previous_close": tick.cp if math.isfinite(tick.cp) and tick.cp > 0 else None,
            "as_of": stamp.isoformat(),
            "change": change if change is not None and math.isfinite(change) else None,
            "volume": item.vtt if branch == "marketFF" and item.vtt > 0 else None,
            "bar": bar,
            "stream_update": message.type == protocol.live_feed and bool(tick.ltt),
        }
    return result

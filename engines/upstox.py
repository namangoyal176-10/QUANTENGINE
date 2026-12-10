"""Read-only authorized Upstox market data. Orders always stay in the simulator."""

import hashlib
import math
import os
import time
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

import httpx

from engines.market_data import Candle

KEYS = {
    "NIFTY50": "NSE_INDEX|Nifty 50",
    "RELIANCE": "NSE_EQ|INE002A01018",
    "INFY": "NSE_EQ|INE009A01021",
    "TCS": "NSE_EQ|INE467B01029",
    "HDFCBANK": "NSE_EQ|INE040A01034",
    "ICICIBANK": "NSE_EQ|INE090A01021",
    "BHARTIARTL": "NSE_EQ|INE397D01024",
    "SBIN": "NSE_EQ|INE062A01020",
    "ITC": "NSE_EQ|INE154A01025",
    "TMPV": "NSE_EQ|INE155A01022",
    "TMCV": "NSE_EQ|INE1TAE01010",
}
EXCHANGE_TZ = ZoneInfo("Asia/Kolkata")


def _data(path, token, params=None, *, version=3):
    try:
        reply = httpx.get(
            f"https://api.upstox.com/v{version}/{path}",
            params=params,
            timeout=7.0,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
        reply.raise_for_status()
        payload = reply.json()
        if payload["status"] != "success":
            raise ValueError("upstream status")
        return payload["data"]
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        raise LookupError(
            "Upstox market data is unavailable. Check token expiry and market data permissions."
        ) from exc


@lru_cache(maxsize=72)
def _daily(symbol, token, day, _cache_window):
    end = day - timedelta(days=1)
    start = end - timedelta(days=1100)
    key = quote(KEYS[symbol], safe="")
    try:
        payload = _data(f"historical-candle/{key}/days/1/{end}/{start}", token)
        rows = []
        for stamp, opened, high, low, closed, volume, *_ in payload["candles"]:
            dt = datetime.fromisoformat(stamp)
            if dt.tzinfo is None:
                raise ValueError("missing candle timezone")
            date = dt.astimezone(EXCHANGE_TZ).date()
            if not start <= date <= end:
                raise ValueError("out-of-range candle")
            row = Candle(str(date), float(opened), float(high), float(low), float(closed), int(volume or 0))
            row.validate()
            rows.append(row)
        rows.sort(key=lambda row: row.date)
        if len(rows) < 2 or len({row.date for row in rows}) != len(rows):
            raise ValueError("insufficient or duplicate candles")
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        raise LookupError("Upstox daily candles are missing or failed validation") from exc
    return tuple(rows), "Upstox NSE daily candles", hashlib.sha256(repr(rows).encode()).hexdigest()[:16]


def history(symbol):
    return _daily(
        symbol,
        os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"],
        datetime.now(EXCHANGE_TZ).date(),
        int(time.time()) // 900,
    )


@lru_cache(maxsize=72)
def _quote(symbol, token, _cache_window):
    key = KEYS[symbol]
    try:
        payload = _data("market-quote/quotes", token, {"instrument_key": key})
        row = payload[key.replace("|", ":", 1)] if symbol == "NIFTY50" else payload[f"NSE_EQ:{symbol}"]
        price = float(row["last_price"])
        stamp = datetime.fromtimestamp(int(row["last_trade_time"]) / 1000, UTC)
        if not math.isfinite(price) or price <= 0 or not 0 <= (datetime.now(UTC) - stamp).total_seconds():
            raise ValueError("invalid price or timestamp")
    except (KeyError, ValueError, TypeError, OverflowError, OSError) as exc:
        raise LookupError("Upstox quote or last-trade timestamp is unavailable") from exc
    return {"price": price, "as_of": stamp.isoformat(), "source": "Upstox NSE quote snapshot"}


def snapshot(symbol):
    return _quote(symbol, os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"], int(time.time()) // 15)


@lru_cache(maxsize=72)
def _headlines(symbol, token, _cache_window):
    key = KEYS[symbol]
    payload = _data(
        "news", token, {"category": "instrument_keys", "instrument_keys": key, "page_size": 8}, version=2
    )
    if isinstance(payload, list):
        payload = {
            code: stories for group in payload if isinstance(group, dict) for code, stories in group.items()
        }
    if not isinstance(payload, dict):
        raise TypeError("Upstox news did not match its expected format")
    articles = []
    stories = payload.get(key, [])
    if not isinstance(stories, list):
        raise TypeError("Upstox stories did not match the expected format")
    for row in stories:
        try:
            url, title = str(row["article_link"]), str(row["heading"]).strip()
            parsed = urlsplit(url)
            if parsed.scheme != "https" or not parsed.hostname or not title:
                continue
            when = datetime.fromtimestamp(int(row["published_time"]) / 1000, UTC)
            if when <= datetime.now(UTC):
                articles.append(
                    {"title": title[:300], "url": url, "as_of": when.isoformat(), "source": "Upstox News"}
                )
        except (KeyError, ValueError, TypeError, OverflowError, OSError):
            continue
    return articles


def headlines(symbol):
    return _headlines(symbol, os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"], int(time.time()) // 900)


@lru_cache(maxsize=72)
def _ratios(symbol, token, _cache_window):
    isin = KEYS[symbol].split("|", 1)[1]
    payload = _data(f"fundamentals/{isin}/key-ratios", token, version=2)
    if not isinstance(payload, list):
        raise TypeError("Upstox fundamentals did not match the expected format")
    ratios = [
        {
            "name": row["name"],
            "company": str(row.get("company_value") or "—"),
            "sector": str(row.get("sector_value") or "—"),
        }
        for row in payload
        if isinstance(row, dict) and row.get("name") in {"P/E", "P/B", "ROA", "ROE", "ROCE", "EV/EBITDA"}
    ]
    return {"source": "Upstox Key Ratios", "ratios": ratios}


def key_ratios(symbol):
    return _ratios(symbol, os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"], int(time.time()) // 3600)

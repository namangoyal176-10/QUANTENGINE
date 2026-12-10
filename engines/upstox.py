"""Read-only authorized Upstox market data. Orders always stay in the simulator."""

import hashlib
import math
import os
import time
from collections import deque
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from threading import Lock
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

import httpx

from engines.market_data import Candle
from engines.news_intelligence import clean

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


_request_times = deque()
_request_lock = Lock()


def _book_request():
    moment = time.monotonic()
    with _request_lock:
        while _request_times and moment - _request_times[0] >= 60:
            _request_times.popleft()
        if len(_request_times) >= 180 or sum(moment - time_sent < 1 for time_sent in _request_times) >= 20:
            raise LookupError("Upstox request capacity reached. Try again shortly.")
        _request_times.append(moment)


def _data(path, token, params=None, *, version=3):
    for attempt in range(2):
        _book_request()
        try:
            reply = httpx.get(
                f"https://api.upstox.com/v{version}/{path}",
                params=params,
                timeout=5.0,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            )
            reply.raise_for_status()
            payload = reply.json()
            if payload["status"] != "success":
                raise ValueError("upstream status")
            return payload["data"]
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            if code in (401, 403):
                raise LookupError("Upstox denied this request. Check token expiry and data permissions.") from exc
            if code == 429:
                raise LookupError("Upstox rate limit reached. Try again later.") from exc
            if code not in (502, 503, 504) or attempt:
                break
        except httpx.TransportError:
            if attempt:
                break
        except (KeyError, TypeError, ValueError):
            break
        time.sleep(0.15)
    raise LookupError("Upstox market data is unavailable after checking the provider response.")


def daily_rows(payload, start, end):
    rows = []
    for stamp, opened, high, low, closed, volume, *_ in payload["candles"]:
        dt = datetime.fromisoformat(stamp)
        if dt.tzinfo is None:
            raise ValueError("missing candle timezone")
        day = dt.astimezone(EXCHANGE_TZ).date()
        if not start <= day <= end:
            raise ValueError("out-of-range candle")
        row = Candle(str(day), float(opened), float(high), float(low), float(closed), int(volume))
        row.validate()
        rows.append(row)
    return rows


@lru_cache(maxsize=72)
def _daily(instrument_key, token, end, _cache_window):
    start = end - timedelta(days=1100)
    key = quote(instrument_key, safe="")
    try:
        payload = _data(f"historical-candle/{key}/days/1/{end}/{start}", token)
        rows = daily_rows(payload, start, end)
        # Upstox publishes the current session through its separate intraday endpoint.
        # A caller must explicitly establish that today's session is complete before selecting this date.
        if end == datetime.now(EXCHANGE_TZ).date() and not any(row.date == str(end) for row in rows):
            try:
                finished = _data(f"historical-candle/intraday/{key}/days/1", token)
                rows.extend(daily_rows(finished, end, end))
            except (KeyError, LookupError, ValueError, TypeError, OverflowError):
                pass
        rows.sort(key=lambda row: row.date)
        if len(rows) < 2 or len({row.date for row in rows}) != len(rows):
            raise ValueError("insufficient or duplicate candles")
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        raise LookupError("Upstox daily candles are missing or failed validation") from exc
    exchange = instrument_key.split("_", 1)[0]
    return tuple(rows), f"Upstox {exchange} daily candles", hashlib.sha256(repr(rows).encode()).hexdigest()[:16]


def history(symbol, *, instrument_key=None, refresh=False, completed_through=None):
    if refresh:
        _daily.cache_clear()
    return _daily(
        instrument_key or KEYS[symbol],
        os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"],
        completed_through or datetime.now(EXCHANGE_TZ).date() - timedelta(days=1),
        int(time.time()) // 900,
    )


@lru_cache(maxsize=72)
def _quote(symbol, key, token, _cache_window):
    try:
        payload = _data("market-quote/quotes", token, {"instrument_key": key})
        row = next(
            (row for row in payload.values() if row.get("instrument_token") == key),
            payload.get(key.replace("|", ":", 1)) or payload.get(f"NSE_EQ:{symbol}"),
        )
        if row is None:
            raise ValueError("instrument not returned")
        price = float(row["last_price"])
        stamp = datetime.fromtimestamp(int(row["last_trade_time"]) / 1000, UTC)
        if not math.isfinite(price) or price <= 0 or not 0 <= (datetime.now(UTC) - stamp).total_seconds():
            raise ValueError("invalid price or timestamp")
    except (KeyError, ValueError, TypeError, OverflowError, OSError) as exc:
        raise LookupError("Upstox quote or last-trade timestamp is unavailable") from exc
    age = (datetime.now(UTC) - stamp).total_seconds()
    entitlement = os.getenv("QUANTENGINE_UPSTOX_QUOTE_ENTITLEMENT", "snapshot")
    label = (
        "stale snapshot"
        if age > 900
        else ("delayed snapshot" if entitlement == "delayed" or age > 60 else "provider snapshot")
    )
    return {
        "price": price,
        "as_of": stamp.isoformat(),
        "source": "Upstox NSE quote snapshot",
        "classification": label,
        "age_seconds": int(age),
    }


def snapshot(symbol, instrument_key=None):
    return _quote(
        symbol,
        instrument_key or KEYS[symbol],
        os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"],
        int(time.time()) // 15,
    )


@lru_cache(maxsize=72)
def _news_batch(keys, token, _cache_window):
    payload = _data(
        "news",
        token,
        {"category": "instrument_keys", "instrument_keys": ",".join(keys), "page_size": 50},
        version=2,
    )
    if isinstance(payload, list):
        payload = {
            code: stories for group in payload if isinstance(group, dict) for code, stories in group.items()
        }
    if not isinstance(payload, dict):
        raise TypeError("Upstox news did not match its expected format")
    result = {}
    for key in keys:
        articles = []
        stories = payload.get(key, [])
        if not isinstance(stories, list):
            continue
        for row in stories:
            try:
                url, title = str(row["article_link"]), clean(row["heading"], 300)
                parsed = urlsplit(url)
                if parsed.scheme != "https" or not parsed.hostname or parsed.username or not title:
                    continue
                when = datetime.fromtimestamp(int(row["published_time"]) / 1000, UTC)
                if when <= datetime.now(UTC):
                    publisher = clean(row.get("publisher"), 120) or (
                        "Upstox" if parsed.hostname in {"upstox.com", "www.upstox.com"} else None
                    )
                    articles.append(
                        {
                            "title": title,
                            "url": url,
                            "as_of": when.isoformat(),
                            "source": "Upstox News",
                            "publisher": publisher,
                            "domain": parsed.hostname,
                            "summary": clean(row.get("summary"), 700),
                        }
                    )
            except (KeyError, ValueError, TypeError, OverflowError, OSError):
                continue
        result[key] = articles
    return result


def news_batch(keys):
    return _news_batch(
        tuple(sorted(set(keys))), os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"], int(time.time()) // 900
    )


def headlines(symbol, instrument_key=None):
    key = instrument_key or KEYS[symbol]
    return news_batch([key]).get(key, [])[:8]


@lru_cache(maxsize=72)
def _ratios(key, token, _cache_window):
    isin = key.split("|", 1)[1]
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


def key_ratios(symbol, instrument_key=None):
    return _ratios(
        instrument_key or KEYS[symbol], os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"], int(time.time()) // 3600
    )


@lru_cache(maxsize=72)
def _intraday(instrument_key, period, token, day, _cache_window):
    unit, interval = ("minutes", 15) if period == "15m" else ("hours", 1)
    end = day - timedelta(days=1)
    start = end - timedelta(days=20)
    key = quote(instrument_key, safe="")
    payload = _data(f"historical-candle/{key}/{unit}/{interval}/{end}/{start}", token)
    try:
        rows = {}
        for stamp, opened, high, low, closed, volume, *_ in payload["candles"]:
            dt = datetime.fromisoformat(stamp)
            if dt.tzinfo is None:
                raise ValueError("provider returned a timestamp without a timezone")
            if not start <= dt.astimezone(EXCHANGE_TZ).date() <= end:
                raise ValueError("provider returned a candle outside the completed-session window")
            key = dt.astimezone(UTC)
            if key in rows:
                raise ValueError("provider returned duplicate intraday timestamps")
            candle = Candle(str(dt.date()), float(opened), float(high), float(low), float(closed), int(volume))
            candle.validate()
            rows[key] = {
                "date": key.isoformat(),
                "open": candle.open,
                "high": candle.high,
                "low": candle.low,
                "close": candle.close,
                "volume": candle.volume,
            }
        return [row for _, row in sorted(rows.items())]
    except (TypeError, ValueError, KeyError, OverflowError) as exc:
        raise LookupError("Upstox intraday candles are missing or invalid") from exc


def intraday(instrument_key, period):
    rows = _intraday(
        instrument_key,
        period,
        os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"],
        datetime.now(EXCHANGE_TZ).date(),
        int(time.time()) // 900,
    )
    if not rows:
        raise LookupError("No completed intraday sessions were returned for this instrument")
    return rows


@lru_cache(maxsize=72)
def _events(instrument_key, token, _cache_window):
    isin = instrument_key.split("|", 1)[1]
    rows = _data(f"fundamentals/{isin}/corporate-actions", token, version=2)
    if not isinstance(rows, list):
        raise TypeError("Corporate action data did not match the expected format")
    return [
        {"name": str(row["name"]), "date": str(row.get("expiry_date") or ""), "ratio": row.get("ratio")}
        for row in rows[:25]
        if isinstance(row, dict) and row.get("name")
    ]


def corporate_actions(instrument_key):
    return _events(instrument_key, os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"], int(time.time()) // 3600)


@lru_cache(maxsize=4)
def _holidays(token, _cache_window):
    rows = _data("market/holidays", token, version=2)
    if not isinstance(rows, list):
        raise TypeError("Market calendar did not match the expected format")
    return [
        {
            "date": str(row["date"]),
            "description": str(row.get("description") or ""),
            "closed_exchanges": row.get("closed_exchanges") or [],
        }
        for row in rows
        if isinstance(row, dict) and row.get("date")
    ]


def market_holidays():
    return _holidays(os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"], int(time.time()) // 86400)


@lru_cache(maxsize=32)
def _timings(day, token, _window):
    data = _data(f"market/timings/{day}", token, version=2)
    if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
        raise LookupError("The provider returned an invalid exchange schedule")
    return data


def market_timings(day):
    return _timings(day, os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"], int(time.time()) // 900)


def stream_url():
    data = _data("feed/market-data-feed/authorize", os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"])
    url = data.get("authorized_redirect_uri", "") if isinstance(data, dict) else ""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if (
        parts.scheme != "wss"
        or not (host == "upstox.com" or host.endswith(".upstox.com"))
        or parts.username
        or parts.password
        or parts.port not in (None, 443)
    ):
        raise LookupError("Upstox returned an invalid WebSocket endpoint")
    return url


def full_quotes(keys):
    """Return instrument-keyed snapshots, using provider trade time rather than request time."""
    key_set = set(keys)
    output = {}
    payload = _data(
        "market-quote/quotes",
        os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"],
        {"instrument_key": ",".join(sorted(key_set))},
    )
    if not isinstance(payload, dict):
        raise TypeError("Upstox returned an invalid snapshot")
    now = datetime.now(UTC)
    for row in payload.values():
        try:
            key = row["instrument_token"]
            moment = datetime.fromtimestamp(int(row["last_trade_time"]) / 1000, UTC)
            price = float(row["last_price"])
            if key not in key_set or moment > now or not math.isfinite(price) or price <= 0:
                continue
            points = float(row["net_change"])
            previous = price - points
            if not math.isfinite(previous) or previous <= 0:
                previous = None
            bar = row.get("ohlc") or {}
            day = moment.astimezone(EXCHANGE_TZ).date()
            candle_day = datetime.fromtimestamp(int(bar.get("ts", 0)) / 1000, UTC).astimezone(EXCHANGE_TZ).date()
            fields = {name: float(bar.get(name, 0)) for name in ("open", "high", "low", "close")}
            candle = Candle(str(day), **fields, volume=int(bar.get("volume") or 0))
            if candle_day == day:
                candle.validate()
            output[key] = {
                "price": price,
                "as_of": moment.isoformat(),
                "previous_close": previous,
                "change": price / previous - 1 if previous else None,
                "volume": max(0, int(row.get("volume") or 0)),
                "bar": fields if candle_day == day else None,
                "rest_snapshot": True,
                "stream_update": False,
            }
        except (KeyError, ValueError, TypeError, OverflowError, OSError):
            continue
    return output


@lru_cache(maxsize=96)
def _sparkline(key, day, token, _window):
    escaped = quote(key, safe="")
    if day == datetime.now(EXCHANGE_TZ).date().isoformat():
        path = f"historical-candle/intraday/{escaped}/minutes/15"
    else:
        path = f"historical-candle/{escaped}/minutes/15/{day}/{day}"
    payload = _data(path, token)
    now = datetime.now(UTC)
    points = {}
    for stamp, _, _, _, closed, *_ in payload["candles"]:
        when = datetime.fromisoformat(stamp)
        price = float(closed)
        if (
            when.tzinfo
            and when <= now
            and str(when.astimezone(EXCHANGE_TZ).date()) == day
            and math.isfinite(price)
            and price > 0
        ):
            points[when.isoformat()] = price
    return [{"as_of": stamp, "value": value} for stamp, value in sorted(points.items())][-40:]


def sparkline(key, day):
    return _sparkline(key, day, os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"], int(time.time()) // 900)

"""Deterministic, explicitly synthetic prices, or user-supplied historical CSV files."""

import csv
import hashlib
import itertools
import math
import os
import random
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from io import StringIO
from pathlib import Path
from zoneinfo import ZoneInfo

INSTRUMENTS = {
    "NIFTY50": ("Nifty 50", "Benchmark", 22000),
    "RELIANCE": ("Reliance Industries", "Energy", 1250),
    "INFY": ("Infosys", "Technology", 1600),
    "TCS": ("Tata Consultancy Services", "Technology", 3650),
    "HDFCBANK": ("HDFC Bank", "Banking", 1730),
    "ICICIBANK": ("ICICI Bank", "Banking", 1150),
    "SBIN": ("State Bank of India", "Banking", 800),
    "ITC": ("ITC Limited", "Consumer staples", 420),
    "TMPV": ("Tata Motors Passenger Vehicles", "Automotive", 400),
    "TMCV": ("Tata Motors Commercial Vehicles", "Automotive", 350),
    "BHARTIARTL": ("Bharti Airtel", "Telecom", 1470),
}


ALIASES = {"TATAMOTORS": "TMPV", "PBFINTECH": "POLICYBZR"}


def canonical(symbol: str) -> str:
    value = symbol.upper().strip()
    return ALIASES.get(value, value)


@dataclass(frozen=True)
class Candle:
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: int

    def validate(self):
        date.fromisoformat(self.date)
        if not all(math.isfinite(p) and p > 0 for p in (self.open, self.high, self.low, self.close)):
            raise ValueError("Prices must be finite and positive")
        if self.low > min(self.open, self.close) or self.high < max(self.open, self.close) or self.volume < 0:
            raise ValueError("Invalid OHLCV candle")


@lru_cache(maxsize=32)
def demo_candles(symbol: str, replay_seed: str = "", count: int = 760) -> tuple[Candle, ...]:
    _, _, base = INSTRUMENTS[symbol]
    rng = random.Random(f"quantengine-v1:{symbol}:{replay_seed}" if replay_seed else f"quantengine-v1:{symbol}")
    day = date(2022, 1, 3)
    close = float(base)
    candles = []
    for index in range(count):
        while day.weekday() > 4:
            day += timedelta(days=1)
        start = close * (1 + rng.gauss(0, 0.004))
        drift = 0.0019 * math.sin(index / 33) + 0.0003
        close = start * (1 + drift + rng.gauss(0, 0.011))
        high = max(start, close) * (1 + rng.uniform(0.001, 0.013))
        low = min(start, close) * (1 - rng.uniform(0.001, 0.013))
        volume = int(rng.lognormvariate(13.5 + abs(close / start - 1) * 15, 0.32))
        candles.append(Candle(day.isoformat(), *[round(p, 2) for p in (start, high, low, close)], volume))
        day += timedelta(days=1)
    return tuple(candles)


EXCHANGE_TIMEZONE = ZoneInfo("Asia/Kolkata")
CSV_COLUMNS = ("date", "open", "high", "low", "close", "volume")
CSV_LIMIT = 2_000_000


def csv_rows(content):
    if len(content.encode("utf-8")) > CSV_LIMIT:
        raise ValueError("CSV exceeds 2 MB")
    reader = csv.DictReader(StringIO(content.removeprefix("\ufeff"), newline=""), strict=True)
    if (
        reader.fieldnames is None
        or len(reader.fieldnames) != len(CSV_COLUMNS)
        or set(reader.fieldnames) != set(CSV_COLUMNS)
    ):
        raise ValueError("CSV requires date,open,high,low,close,volume columns")
    candles = []
    today = datetime.now(EXCHANGE_TIMEZONE).date()
    for line, row in enumerate(reader, start=2):
        if line > 10001:
            raise ValueError("CSV exceeds 10,000 daily candles")
        try:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("wrong number of fields")
            day = date.fromisoformat(row["date"])
            if day.isoformat() != row["date"] or day >= today or day.weekday() > 4:
                raise ValueError("use completed weekday sessions in YYYY-MM-DD format")
            item = Candle(
                row["date"], *[float(row[key]) for key in ("open", "high", "low", "close")], int(row["volume"])
            )
            item.validate()
            if max(item.open, item.high, item.low, item.close) > 100_000_000 or item.volume > 10**14:
                raise ValueError("price or volume exceeds supported precision bounds")
            if candles and item.date <= candles[-1].date:
                raise ValueError("dates must be ordered and unique")
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"CSV row {line}: {exc}") from None
        candles.append(item)
    if len(candles) < 2:
        raise ValueError("At least two completed daily observations are required")
    return tuple(candles)


def content_version(rows):
    return hashlib.sha256(repr(rows).encode()).hexdigest()


def quality(rows, *, today=None):
    today = today or datetime.now(EXCHANGE_TIMEZONE).date()
    first, last = (date.fromisoformat(item.date) for item in (rows[0], rows[-1]))
    days = (last - first).days + 1
    weeks, remainder = divmod(days, 7)
    weekdays = weeks * 5 + sum((first.weekday() + count) % 7 < 5 for count in range(remainder))
    age = (today - last).days
    return {
        "observations": len(rows),
        "first_session": first.isoformat(),
        "last_session": last.isoformat(),
        "age_days": age,
        "stale": age > 7,
        "weekday_gaps_including_holidays": max(0, weekdays - len(rows)),
        "zero_volume_sessions": sum(row.volume == 0 for row in rows),
        "large_close_moves": sum(
            abs(current.close / previous.close - 1) > 0.18 for previous, current in itertools.pairwise(rows)
        ),
    }


def historical(symbol: str) -> tuple[tuple[Candle, ...], str, str]:
    directory = os.environ.get("QUANTENGINE_HISTORICAL_DIR")
    source = os.environ.get("QUANTENGINE_HISTORICAL_SOURCE")
    if not directory or not source:
        raise LookupError(
            "No CSV data is configured. Import an authorized CSV in Market Data Settings or switch to demo data."
        )
    file = Path(directory) / f"{symbol}.csv"
    try:
        with file.open("rb") as stream:
            raw = stream.read(CSV_LIMIT + 1)
        rows = csv_rows(raw.decode("utf-8-sig"))
    except (OSError, ValueError, csv.Error) as exc:
        raise LookupError("The historical series is missing or failed validation") from exc
    return rows, source, content_version(rows)


def series(symbol: str, mode: str):
    if symbol not in INSTRUMENTS:
        raise KeyError(symbol)
    if mode == "synthetic":
        return demo_candles(symbol), "QuantEngine deterministic synthetic dataset", "qe-synthetic-v1"
    if mode == "upstox":
        from engines.upstox import history

        return history(symbol)
    return historical(symbol)


def provenance(rows: tuple[Candle, ...], mode: str, source: str, version: str) -> dict:
    return {
        "kind": "historical" if mode == "upstox" else mode,
        "source": source,
        "dataset_version": version,
        "as_of": rows[-1].date,
        "granularity": "daily",
        "currency": "INR",
        "freshness": "synthetic"
        if mode == "synthetic"
        else "stale"
        if quality(rows)["stale"]
        else "recent historical",
    }


def chart(rows: tuple[Candle, ...]) -> list[dict]:
    return [asdict(row) for row in rows]


def aggregate(rows: tuple[Candle, ...], period: str) -> tuple[Candle, ...]:
    if period == "daily":
        return rows
    buckets: dict[str, list[Candle]] = {}
    for row in rows:
        trading_day = date.fromisoformat(row.date)
        start = (
            trading_day - timedelta(days=trading_day.weekday())
            if period == "weekly"
            else trading_day.replace(day=1)
        )
        buckets.setdefault(start.isoformat(), []).append(row)
    return tuple(
        Candle(
            key,
            items[0].open,
            max(item.high for item in items),
            min(item.low for item in items),
            items[-1].close,
            sum(item.volume for item in items),
        )
        for key, items in buckets.items()
    )

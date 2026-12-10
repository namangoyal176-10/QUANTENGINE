"""Deterministic, explicitly synthetic prices, or user-supplied historical CSV files."""

import csv
import hashlib
import math
import os
import random
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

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


ALIASES = {"TATAMOTORS": "TMPV"}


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


def historical(symbol: str) -> tuple[tuple[Candle, ...], str, str]:
    directory = os.environ.get("QUANTENGINE_HISTORICAL_DIR")
    source = os.environ.get("QUANTENGINE_HISTORICAL_SOURCE")
    if not directory or not source:
        raise LookupError("Authorized historical data has not been configured")
    file = Path(directory) / f"{symbol}.csv"
    try:
        with file.open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            candles = []
            for index, row in enumerate(reader):
                if index >= 10000:
                    raise ValueError("Historical data exceeds the daily series limit")
                item = Candle(
                    row["date"], *[float(row[key]) for key in ("open", "high", "low", "close")], int(row["volume"])
                )
                item.validate()
                if candles and item.date <= candles[-1].date:
                    raise ValueError("Historical dates must be ordered and unique")
                if date.fromisoformat(item.date) > date.today():
                    raise ValueError("Historical data contains a future date")
                candles.append(item)
    except (OSError, KeyError, ValueError) as exc:
        raise LookupError("The historical series is missing or failed validation") from exc
    if len(candles) < 2:
        raise LookupError("The historical series has insufficient observations")
    digest = hashlib.sha256(repr(candles).encode()).hexdigest()[:16]
    return tuple(candles), source, digest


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

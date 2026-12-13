"""Download authorized daily NSE candles into an explicitly private local artifact."""

import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date
from pathlib import Path
from threading import Lock
from urllib.parse import quote

from engines import catalogue, upstox

UNIVERSE = {
    "Banking": ("HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "KOTAKBANK", "INDUSINDBK"),
    "Technology": ("TCS", "INFY", "HCLTECH", "WIPRO", "TECHM"),
    "Automotive": ("MARUTI", "M&M", "BAJAJ-AUTO", "EICHERMOT", "HEROMOTOCO"),
    "Consumer staples": ("ITC", "HINDUNILVR", "BRITANNIA", "NESTLEIND", "DABUR"),
    "Healthcare": ("SUNPHARMA", "CIPLA", "DRREDDY", "DIVISLAB", "LUPIN"),
    "Metals": ("TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL", "NMDC"),
    "Energy": ("RELIANCE", "ONGC", "NTPC", "POWERGRID", "BPCL", "IOC"),
    "Industrials": ("LT", "BEL", "ADANIPORTS", "ABB", "SIEMENS"),
    "Consumer discretionary": ("TITAN", "ASIANPAINT", "BERGEPAINT", "VOLTAS"),
    "Telecom": ("BHARTIARTL", "IDEA"),
    "Financial services": ("BAJFINANCE", "BAJAJFINSV", "CHOLAFIN", "MUTHOOTFIN"),
}
REFERENCE = {**catalogue.SECTOR_INDEX, "Financial services": "NIFTYFINANCIAL"}
START = date(2017, 1, 1)
FINAL_START = date(2024, 7, 1)
END = date(2025, 6, 30)


def collect(master, token, end):
    symbols = {symbol: sector for sector, group in UNIVERSE.items() for symbol in group}
    references = {"NIFTY50", "INDIAVIX", *REFERENCE.values()}
    pacing = Lock()

    def fetch(symbol):
        entry = master.get(symbol)
        if not entry:
            return symbol, {"status": "Missing instrument mapping", "sector": symbols.get(symbol)}
        key = quote(entry["instrument_key"], safe="")
        try:
            with pacing:
                time.sleep(0.15)
            payload = upstox._data(f"historical-candle/{key}/days/1/{end}/{START}", token)
            rows = sorted(upstox.daily_rows(payload, START, end), key=lambda row: row.date)
            if not rows or len({row.date for row in rows}) != len(rows):
                raise ValueError("Empty or duplicate session dates")
            return symbol, {"status": "OK", "sector": symbols.get(symbol), "rows": [asdict(row) for row in rows]}
        except (LookupError, ValueError, KeyError, TypeError, OverflowError):
            return symbol, {"status": "No authorized validated history returned", "sector": symbols.get(symbol)}

    with ThreadPoolExecutor(max_workers=4) as pool:
        history = dict(pool.map(fetch, (*sorted(references), *symbols)))
    if history["NIFTY50"]["status"] != "OK":
        raise SystemExit("Authorized Nifty 50 history is required.")
    return {"source": "Upstox V3 NSE daily", "end": str(end), "series": history}


def write_private(destination, result):
    with os.fdopen(
        os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8"
    ) as file:
        json.dump(result, file)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--master", type=Path, help="Use an optional copy of the public instrument master")
    parser.add_argument("--development", action="store_true", help="Download only pre-holdout candles")
    args = parser.parse_args()
    token = os.getenv("QUANTENGINE_UPSTOX_ACCESS_TOKEN")
    if not token:
        raise SystemExit("Set QUANTENGINE_UPSTOX_ACCESS_TOKEN in the process environment.")
    master = catalogue.parse_master(args.master.read_bytes()) if args.master else catalogue.download_master()
    end = date(2024, 6, 28) if args.development else END
    result = collect(master, token, end)
    write_private(args.destination, result)
    for symbol, series in result["series"].items():
        print(symbol, len(series.get("rows", [])), series["status"])


if __name__ == "__main__":
    main()

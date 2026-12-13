"""Acquire phase-specific authorized data for the untouched 2015–2016 study."""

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
from scripts.research_prediction_data import REFERENCE, UNIVERSE, write_private

START = date(2009, 1, 1)
DEV_END = date(2014, 12, 31)
FINAL_START = date(2015, 1, 1)
FINAL_END = date(2016, 12, 30)


def collect(master, token, begin, end):
    sectors = {symbol: sector for sector, symbols in UNIVERSE.items() for symbol in symbols}
    names = sorted({"NIFTY50", "INDIAVIX", *REFERENCE.values()}) + list(sectors)
    pacing = Lock()

    def fetch(symbol):
        item = {"status": "Unavailable", "sector": sectors.get(symbol), "rows": [], "invalid": 0}
        if symbol not in master:
            return symbol, item
        key = quote(master[symbol]["instrument_key"], safe="")
        try:
            with pacing:
                time.sleep(0.17)
            payload = upstox._data(f"historical-candle/{key}/days/1/{end}/{begin}", token)
        except LookupError:
            return symbol, item
        valid, repeated = {}, set()
        for candle in payload["candles"]:
            try:
                (row,) = upstox.daily_rows({"candles": [candle]}, begin, end)
            except (ValueError, KeyError, TypeError, OverflowError):
                item["invalid"] += 1
                continue
            if row.date in valid:
                repeated.add(row.date)
            valid[row.date] = asdict(row)
        for day in repeated:
            del valid[day]
        item["rows"] = [valid[day] for day in sorted(valid)]
        item["invalid"] += len(repeated)
        if valid:
            item["status"] = "OK"
        return symbol, item

    with ThreadPoolExecutor(max_workers=4) as pool:
        series = dict(pool.map(fetch, names))
    if series["NIFTY50"]["status"] != "OK":
        raise ValueError("The study requires validated Nifty 50 index history")
    return {"source": "Upstox V3 NSE daily", "begin": str(begin), "end": str(end), "series": series}


def combine(development, holdout):
    if (
        development["end"] != str(DEV_END)
        or holdout["begin"] != str(FINAL_START)
        or holdout["end"] != str(FINAL_END)
    ):
        raise ValueError("Expected the original development history and a disjoint reserved holdout")
    series = {
        key: {
            **item,
            "rows": item["rows"] + holdout["series"].get(key, {}).get("rows", []),
        }
        for key, item in development["series"].items()
    }
    return {**development, "end": holdout["end"], "series": series}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("development", "holdout"))
    parser.add_argument("destination", type=Path)
    parser.add_argument("--master", type=Path)
    parser.add_argument("--freeze", type=Path)
    args = parser.parse_args()
    if args.phase == "holdout" and not args.freeze:
        parser.error("Pass the completed development manifest before retrieving the holdout")
    if args.freeze:
        manifest = json.loads(args.freeze.read_bytes())
        if manifest.get("final_start") != str(FINAL_START) or not manifest.get("candidates"):
            parser.error("The manifest does not describe the frozen targeted experiment")
    token = os.getenv("QUANTENGINE_UPSTOX_ACCESS_TOKEN")
    if not token:
        parser.error("Set QUANTENGINE_UPSTOX_ACCESS_TOKEN in the process environment")
    master = catalogue.parse_master(args.master.read_bytes()) if args.master else catalogue.download_master()
    limits = (START, DEV_END) if args.phase == "development" else (FINAL_START, FINAL_END)
    result = collect(master, token, *limits)
    write_private(args.destination, result)
    for name, history in result["series"].items():
        print(name, len(history["rows"]), history["invalid"], history["status"])


if __name__ == "__main__":
    main()

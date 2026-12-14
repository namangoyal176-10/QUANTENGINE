"""Private, phase-separated Upstox market history collection for the advanced study."""

import argparse
import csv
import json
import os
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date
from pathlib import Path
from threading import Lock
from urllib.parse import quote

from engines import catalogue, upstox
from scripts.research_prediction_data import REFERENCE, UNIVERSE, write_private

START = "2000-01-01"
DEV_END = "2006-12-29"
TEST_START = "2007-01-01"
TEST_END = "2008-12-31"
SIZE = 240


def universe(master, csv_path):
    groups = defaultdict(deque)
    preferred = {symbol: sector for sector, symbols in UNIVERSE.items() for symbol in symbols if symbol in master}
    with csv_path.open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) < 475:
        raise ValueError("Incomplete official Nifty 500 file")
    for row in sorted(rows, key=lambda value: value["Symbol"]):
        symbol = row["Symbol"]
        if (
            symbol in master
            and symbol not in preferred
            and master[symbol]["instrument_key"].endswith("|" + row["ISIN Code"])
        ):
            groups[row["Industry"]].append(symbol)
    while groups and len(preferred) < SIZE:
        for sector in sorted(groups):
            preferred[groups[sector].popleft()] = sector
            if not groups[sector]:
                del groups[sector]
            if len(preferred) == SIZE:
                break
    return {
        symbol: {"sector": sector, "key": master[symbol]["instrument_key"]} for symbol, sector in preferred.items()
    }


def collect(spec, token, begin, end):
    lock = Lock()
    start_day, end_day = date.fromisoformat(begin), date.fromisoformat(end)

    def fetch(pair):
        symbol, config = pair
        key = quote(config["key"], safe="")
        with lock:
            time.sleep(0.37)
        try:
            candles = upstox._data(f"historical-candle/{key}/days/1/{end}/{begin}", token)["candles"]
        except (LookupError, KeyError, TypeError):
            candles = []
        valid, duplicates, invalid = {}, set(), 0
        for candle in candles:
            try:
                (row,) = upstox.daily_rows({"candles": [candle]}, start_day, end_day)
            except (ValueError, TypeError, KeyError, OverflowError):
                invalid += 1
                continue
            if row.date in valid:
                duplicates.add(row.date)
            valid[row.date] = asdict(row)
        for duplicate in duplicates:
            del valid[duplicate]
        rows = [valid[day] for day in sorted(valid)]
        return symbol, {
            "sector": config["sector"],
            "status": "OK" if rows else "Unavailable",
            "invalid": invalid + len(duplicates),
            "rows": rows,
        }

    with ThreadPoolExecutor(max_workers=4) as pool:
        series = dict(pool.map(fetch, spec.items()))
    if not series["NIFTY50"]["rows"]:
        raise ValueError("No validated Nifty 50 data for this phase")
    return {"begin": begin, "end": end, "request": spec, "series": series}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("development", "holdout", "coverage"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--nifty500", type=Path)
    parser.add_argument("--master", type=Path)
    parser.add_argument("--freeze", type=Path)
    args = parser.parse_args()
    token = os.getenv("QUANTENGINE_UPSTOX_ACCESS_TOKEN")
    if not token:
        parser.error("Set the authorized Upstox token in the process environment")
    if args.phase in {"development", "coverage"}:
        master = catalogue.parse_master(args.master.read_bytes()) if args.master else catalogue.download_master()
        references = {
            key: {"sector": None, "key": master[key]["instrument_key"]}
            for key in {"NIFTY50", "INDIAVIX", *REFERENCE.values()}
            if key in master
        }
        references["SENSEX"] = {"sector": None, "key": "BSE_INDEX|SENSEX"}
        spec = {**references, **universe(master, args.nifty500)}
        begin, end = (START, DEV_END) if args.phase == "development" else ("2016-12-12", "2026-12-11")
    else:
        freeze = json.loads(args.freeze.read_bytes())
        if freeze["holdout"] != [TEST_START, TEST_END]:
            parser.error("Use the frozen development manifest for the untouched period")
        spec = freeze["request"]
        begin, end = TEST_START, TEST_END
    snapshot = collect(spec, token, begin, end)
    write_private(args.output, snapshot)
    print(
        "Authorized equity series with valid candles:",
        sum(bool(s["rows"]) for s in snapshot["series"].values() if s["sector"]),
    )
    print("Benchmark bars:", len(snapshot["series"]["NIFTY50"]["rows"]))


if __name__ == "__main__":
    main()

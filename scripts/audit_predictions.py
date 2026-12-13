"""Reproduce the QuantEngine NSE cohort audit using authorized Upstox daily history.

From the repository root, set QUANTENGINE_UPSTOX_ACCESS_TOKEN in the process
environment and run: PYTHONPATH=. python scripts/audit_predictions.py metrics.json
"""

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from engines import catalogue, upstox
from engines.walk_forward import outcome_summary

COHORT = (
    "HDFCBANK",
    "ICICIBANK",
    "SBIN",
    "TCS",
    "INFY",
    "HCLTECH",
    "MARUTI",
    "M&M",
    "BAJAJ-AUTO",
    "ITC",
    "HINDUNILVR",
    "BRITANNIA",
    "SUNPHARMA",
    "CIPLA",
    "DRREDDY",
    "TATASTEEL",
    "JSWSTEEL",
    "HINDALCO",
    "RELIANCE",
    "ONGC",
    "NTPC",
    "LT",
    "BEL",
    "ADANIPORTS",
)
END = date(2026, 12, 11)


def measure():
    if not os.environ.get("QUANTENGINE_UPSTOX_ACCESS_TOKEN"):
        raise SystemExit("Set QUANTENGINE_UPSTOX_ACCESS_TOKEN in the process environment.")
    master = catalogue.download_master()
    sector_indexes = {symbol: catalogue.SECTOR_INDEX.get(catalogue.SECTOR_BY_SYMBOL[symbol]) for symbol in COHORT}
    references = sorted({index for index in sector_indexes.values() if index} | {"NIFTY50"})

    def fetch(symbol):
        if item := master.get(symbol):
            try:
                return upstox.history(symbol, instrument_key=item["instrument_key"], completed_through=END)[0]
            except LookupError:
                pass
        return ()

    universe = (*COHORT, *references)
    with ThreadPoolExecutor(max_workers=4) as pool:
        candles = dict(zip(universe, pool.map(fetch, universe), strict=True))
    benchmark = candles["NIFTY50"]
    if not benchmark:
        raise SystemExit("Validated Nifty 50 history is required.")
    calendar = [row.date for row in benchmark]
    stocks = {s: candles[s] for s in COHORT if [row.date for row in candles[s]] == calendar}
    if len(stocks) < 20:
        raise SystemExit(f"Only {len(stocks)} equities have the required complete benchmark-aligned history.")
    sectors = {s: candles.get(sector_indexes[s], ()) for s in stocks}
    return {
        "provider": "Upstox V3 NSE daily",
        "first_candle": calendar[0],
        "observed_through": calendar[-1],
        "omitted_equities": sorted(set(COHORT) - set(stocks)),
        "missing_sector_references": sorted(s for s, rows in sectors.items() if not rows),
        "rows": outcome_summary(stocks, benchmark, sectors),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Aggregate metrics destination")
    args = parser.parse_args()
    args.output.write_text(json.dumps(measure(), indent=2) + "\n", encoding="utf-8")

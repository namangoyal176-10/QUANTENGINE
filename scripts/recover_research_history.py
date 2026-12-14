"""Recover unavailable full-range series without changing any pre-holdout rows."""

import argparse
import json
import os
from pathlib import Path
from urllib.parse import quote

from engines import catalogue, upstox
from scripts.research_prediction_data import END, FINAL_START, write_private


def recover(development, final, master, token):
    if development["end"] >= str(FINAL_START) or final["end"] != str(END):
        raise ValueError("Expected separate development and final history snapshots")
    calendar = {row["date"] for row in final["series"]["NIFTY50"]["rows"]}
    for symbol, prior in development["series"].items():
        entry = final["series"].get(symbol, {})
        if prior["status"] != "OK" or entry.get("status") == "OK":
            continue
        instrument = quote(master[symbol]["instrument_key"], safe="")
        response = upstox._data(f"historical-candle/{instrument}/days/1/{END}/{FINAL_START}", token)
        valid, rejected = {}, 0
        for candle in response["candles"]:
            try:
                (row,) = upstox.daily_rows({"candles": [candle]}, FINAL_START, END)
            except (KeyError, TypeError, ValueError, OverflowError):
                rejected += 1
                continue
            if row.date in valid or row.date not in calendar:
                raise ValueError(f"Duplicate or unmatched session for {symbol}")
            valid[row.date] = dict(vars(row))
        if not valid:
            raise ValueError(f"No validated final bars for {symbol}")
        final["series"][symbol] = {
            **prior,
            "rows": [*prior["rows"], *(valid[day] for day in sorted(valid))],
            "invalid_bars_in_recovery": rejected,
        }
        print(f"{symbol}: {len(valid)} validated holdout bars, {rejected} rejected inserts")
    return final


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("development", type=Path)
    parser.add_argument("final", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--master", type=Path)
    args = parser.parse_args()
    token = os.getenv("QUANTENGINE_UPSTOX_ACCESS_TOKEN")
    if not token:
        parser.error("Set QUANTENGINE_UPSTOX_ACCESS_TOKEN in the process environment")
    master = catalogue.parse_master(args.master.read_bytes()) if args.master else catalogue.download_master()
    recovered = recover(
        json.loads(args.development.read_text()),
        json.loads(args.final.read_text()),
        master,
        token,
    )
    write_private(args.destination, recovered)


if __name__ == "__main__":
    main()

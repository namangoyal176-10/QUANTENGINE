"""Parse the documented public NSE beginning-of-day instrument master."""

import gzip
import io
import json
import re

import httpx

MASTER = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
INDEX_CODES = {
    "SENSEX": "SENSEX",
    "INDIAVIX": "INDIAVIX",
    "NIFTYMIDCAP100": "NIFTYMIDCAP100",
    "NIFTYSMLCAP100": "NIFTYSMALLCAP100",
    "NIFTYCONSRDURBL": "NIFTYDURABLES",
    "NIFTY": "NIFTY50",
    "NIFTY50": "NIFTY50",
    "NIFTYNEXT50": "NIFTYNEXT50",
    "NIFTYJR": "NIFTYNEXT50",
    "NIFTY100": "NIFTY100",
    "NIFTY200": "NIFTY200",
    "NIFTY500": "NIFTY500",
    "NIFTYBANK": "NIFTYBANK",
    "NIFTYIT": "NIFTYIT",
    "NIFTYAUTO": "NIFTYAUTO",
    "NIFTYPHARMA": "NIFTYPHARMA",
    "NIFTYMETAL": "NIFTYMETAL",
    "NIFTYFMCG": "NIFTYFMCG",
    "NIFTYENERGY": "NIFTYENERGY",
    "NIFTYREALTY": "NIFTYREALTY",
    "NIFTYMEDIA": "NIFTYMEDIA",
    "NIFTYPSUBANK": "NIFTYPSUBANK",
    "NIFTYFINANCIALSERVICES": "NIFTYFINANCIAL",
    "NIFTYHEALTHCAREINDEX": "NIFTYHEALTHCARE",
    "NIFTYHEALTHCARE": "NIFTYHEALTHCARE",
    "NIFTYFINSERVICE": "NIFTYFINANCIAL",
    "NIFTYCONSUMERDURABLES": "NIFTYDURABLES",
}
SECTORS = {
    "Banking": ("HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "KOTAKBANK"),
    "Technology": ("TCS", "INFY", "WIPRO", "HCLTECH", "TECHM"),
    "Automotive": ("M&M", "MARUTI", "BAJAJ-AUTO", "EICHERMOT", "TMPV", "TMCV"),
    "Consumer staples": ("ITC", "HINDUNILVR", "NESTLEIND", "BRITANNIA"),
    "Healthcare": ("SUNPHARMA", "CIPLA", "DRREDDY", "DIVISLAB"),
    "Metals": ("TATASTEEL", "JSWSTEEL", "HINDALCO"),
    "Energy": ("ONGC", "RELIANCE", "NTPC", "POWERGRID"),
    "Telecom": ("BHARTIARTL",),
    "Industrials": ("LT", "ADANIPORTS", "HAL", "BEL", "BDL"),
    "Consumer discretionary": ("TITAN", "ASIANPAINT", "TRENT"),
    "Financial services": ("BAJFINANCE", "BAJAJFINSV", "POLICYBZR"),
    "Internet services": ("ETERNAL", "SWIGGY", "NAUKRI"),
}
SECTOR_BY_SYMBOL = {symbol: sector for sector, symbols in SECTORS.items() for symbol in symbols}
SECTOR_INDEX = {
    "Banking": "NIFTYBANK",
    "Technology": "NIFTYIT",
    "Automotive": "NIFTYAUTO",
    "Consumer staples": "NIFTYFMCG",
    "Healthcare": "NIFTYPHARMA",
    "Metals": "NIFTYMETAL",
    "Energy": "NIFTYENERGY",
    "Consumer discretionary": "NIFTYDURABLES",
}


def parse_master(raw, exchange="NSE"):
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        content = stream.read(48_000_001)
    if len(content) > 48_000_000:
        raise ValueError("Instrument master is unexpectedly large")
    records = json.loads(content)
    if not isinstance(records, list):
        raise TypeError("Instrument master must contain a list")
    result = {}
    keys = set()
    for row in records:
        if not isinstance(row, dict):
            continue
        key = str(row.get("instrument_key") or "")
        segment = row.get("segment")
        symbol = str(row.get("trading_symbol") or "").upper()
        name = str(row.get("name") or row.get("short_name") or symbol).strip()
        if segment == f"{exchange}_INDEX" and key.startswith(f"{exchange}_INDEX|"):
            index = key.split("|", 1)[1]
            symbol = INDEX_CODES.get(re.sub(r"[^A-Z0-9]", "", index.upper()), "")
            name = index
            kind = "index"
        elif segment == f"{exchange}_EQ" and key.startswith(f"{exchange}_EQ|"):
            security_class = row.get("instrument_type")
            if exchange == "NSE" and security_class != "EQ":
                continue
            if exchange == "BSE":
                if security_class not in {"A", "B", "T", "X", "XT"} or not re.fullmatch(
                    r"INE[A-Z0-9]{9}", key.split("|", 1)[1]
                ):
                    continue
                symbol = f"BSE.{symbol}"
            kind = "equity"
        else:
            continue
        if not re.fullmatch(r"[A-Z0-9&._-]{1,20}", symbol) or len(key) > 120 or key in keys or symbol in result:
            continue
        keys.add(key)
        result[symbol] = {
            "symbol": symbol,
            "name": name[:220] or symbol,
            "instrument_key": key,
            "sector": "Index"
            if kind == "index"
            else SECTOR_BY_SYMBOL.get(symbol.removeprefix("BSE."), "Unclassified"),
            "exchange": exchange,
            "kind": kind,
        }
    if ("NIFTY50" if exchange == "NSE" else "SENSEX") not in result or not any(
        item["kind"] == "equity" for item in result.values()
    ):
        raise ValueError("The master lacks required benchmark or equity metadata")
    return result


def download_master(exchange="NSE"):
    try:
        with httpx.stream("GET", MASTER.replace("/NSE.", f"/{exchange}."), timeout=12.0) as response:
            response.raise_for_status()
            content = bytearray()
            for part in response.iter_bytes():
                content.extend(part)
                if len(content) > 12_000_000:
                    raise ValueError("Instrument master exceeds the download limit")
        return parse_master(bytes(content), exchange)
    except (httpx.HTTPError, OSError, TypeError, ValueError, EOFError) as exc:
        raise LookupError(f"The public Upstox {exchange} instrument master could not be read") from exc


INDEX_LISTS = {f"NIFTY{size}": size for size in (50, 100, 500)}


def parse_constituents(content, minimum):
    import csv

    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
    if not {"ISIN Code", "Symbol", "Industry"}.issubset(reader.fieldnames or []):
        raise ValueError("Index constituent file is missing required columns")
    rows = {}
    for row in reader:
        isin = (row["ISIN Code"] or "").strip()
        if re.fullmatch(r"IN[A-Z0-9]{10}", isin):
            rows[f"NSE_EQ|{isin}"] = (row["Industry"] or "").strip()[:50]
    if not minimum * 0.95 <= len(rows) <= minimum * 1.05:
        raise ValueError("Index constituent file is incomplete")
    return rows


def download_constituents():
    # A deployment may use authorized copies when the publisher's endpoint is unreachable.
    import os
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path

    def fetch(item):
        index, size = item
        try:
            name = f"ind_nifty{size}list.csv"
            directory = os.getenv("QUANTENGINE_INDEX_CONSTITUENTS_DIR")
            if directory:
                with (Path(directory) / name).open(encoding="utf-8-sig") as file:
                    content = file.read(250_001)
            else:
                url = f"https://archives.nseindia.com/content/indices/{name}"
                with httpx.stream("GET", url, timeout=8.0) as response:
                    response.raise_for_status()
                    chunks = bytearray()
                    for chunk in response.iter_bytes():
                        chunks.extend(chunk)
                        if len(chunks) > 250_000:
                            raise ValueError("Unexpected index constituent file size")
                    content = chunks.decode("utf-8-sig")
            if len(content) > 250_000:
                raise ValueError("Unexpected index constituent file size")
            return index, parse_constituents(content, size)
        except (OSError, httpx.HTTPError, ValueError):
            return index, None

    with ThreadPoolExecutor(max_workers=3) as pool:
        return {index: rows for index, rows in pool.map(fetch, INDEX_LISTS.items()) if rows is not None}

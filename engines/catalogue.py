"""Parse the documented public NSE beginning-of-day instrument master."""

import gzip
import io
import json
import re

import httpx

MASTER = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
INDEX_CODES = {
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


def parse_master(raw):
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
        if segment == "NSE_INDEX" and key.startswith("NSE_INDEX|"):
            index = key.split("|", 1)[1]
            symbol = INDEX_CODES.get(re.sub(r"[^A-Z0-9]", "", index.upper()), "")
            name = index
            kind = "index"
        elif segment == "NSE_EQ" and row.get("instrument_type") == "EQ" and key.startswith("NSE_EQ|"):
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
            "sector": "Index" if kind == "index" else SECTOR_BY_SYMBOL.get(symbol, "Unclassified"),
            "exchange": "NSE",
            "kind": kind,
        }
    if "NIFTY50" not in result or not any(item["kind"] == "equity" for item in result.values()):
        raise ValueError("The master lacks required benchmark or equity metadata")
    return result


def download_master():
    try:
        with httpx.stream("GET", MASTER, timeout=12.0) as response:
            response.raise_for_status()
            content = bytearray()
            for part in response.iter_bytes():
                content.extend(part)
                if len(content) > 12_000_000:
                    raise ValueError("Instrument master exceeds the download limit")
        return parse_master(bytes(content))
    except (httpx.HTTPError, OSError, TypeError, ValueError, EOFError) as exc:
        raise LookupError("The public Upstox NSE instrument master could not be read") from exc

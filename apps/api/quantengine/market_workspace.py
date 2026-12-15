"""Account-owned imports, catalogue and licensed provider access."""

import csv
import os
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select, text

from engines import catalogue, market_data, upstox
from quantengine.auth import current, rate_limit, timestamp
from quantengine.db import HistoricalImport, MarketInstrument, ProviderCheck, transaction
from quantengine.live_state import completed_date

router = APIRouter(prefix="/market-data", tags=["market data"])
Mode = Literal["synthetic", "historical", "upstox"]


def is_configured():
    return bool(
        os.getenv("QUANTENGINE_UPSTOX_ACCESS_TOKEN") and os.getenv("QUANTENGINE_UPSTOX_OWNER_ID", "").strip()
    )


def authorized_upstox(account):
    return bool(
        account
        and not account.demo
        and is_configured()
        and account.id == os.getenv("QUANTENGINE_UPSTOX_OWNER_ID", "").strip()
    )


def account_for(request, *, required=False):
    if not required and not request.cookies.get("qe_session"):
        return None
    with transaction(request.app.state.engine) as db:
        try:
            return current(db, request)
        except HTTPException as exc:
            if required or exc.status_code != 401:
                raise
            return None


def legacy_symbols():
    configured = os.getenv("QUANTENGINE_HISTORICAL_DIR")
    if not configured or not os.getenv("QUANTENGINE_HISTORICAL_SOURCE"):
        return set()
    return {p.stem for p in Path(configured).glob("*.csv") if p.stem == market_data.canonical(p.stem)}


def catalogue_item(item):
    return {
        key: getattr(item, key)
        for key in ("symbol", "name", "sector", "instrument_key", "exchange", "kind", "index_memberships")
    }


def fallback(symbol):
    name, sector, _ = market_data.INSTRUMENTS[symbol]
    return {
        "symbol": symbol,
        "name": name,
        "sector": sector,
        "exchange": "NSE",
        "kind": "index" if symbol == "NIFTY50" else "equity",
        "instrument_key": upstox.KEYS.get(symbol),
        "index_memberships": None,
    }


class Feed:
    def __init__(self, request, mode):
        self.db_engine = request.app.state.engine
        self.account = account_for(request) if mode != "synthetic" else None
        self.mode = mode
        if mode == "historical" and self.account and self.account.demo:
            raise HTTPException(403, "Private historical files are unavailable in guest workspaces")
        if mode == "upstox" and not authorized_upstox(self.account):
            if not is_configured():
                raise HTTPException(
                    503, "Upstox is not configured. Open Market Data Settings to set up an Analytics Token."
                )
            raise HTTPException(
                401 if self.account is None else 403, "Upstox is available only to the configured private owner"
            )
        self.series = {}
        self.instruments = {}

    def load_metadata(self, symbols):
        missing = set(symbols).difference(self.instruments)
        if not missing:
            return
        with transaction(self.db_engine) as db:
            for found in db.scalars(select(MarketInstrument).where(MarketInstrument.symbol.in_(missing))):
                self.instruments[found.symbol] = catalogue_item(found)
        for symbol in missing.intersection(market_data.INSTRUMENTS):
            if symbol not in self.instruments:
                self.instruments[symbol] = fallback(symbol)
            self.instruments[symbol]["sector"] = market_data.INSTRUMENTS[symbol][1]

    def metadata(self, symbol):
        symbol = market_data.canonical(symbol)
        self.load_metadata([symbol])
        if symbol not in self.instruments:
            raise HTTPException(
                404, "Unknown NSE symbol. Refresh the instrument catalogue in Market Data Settings."
            )
        return self.instruments[symbol]

    def import_for(self, symbol):
        if self.account and not self.account.demo:
            with transaction(self.db_engine) as db:
                return db.get(HistoricalImport, (self.account.id, symbol))
        return None

    def fetch(self, symbol, *, refresh=False):
        symbol = market_data.canonical(symbol)
        if not refresh and symbol in self.series:
            return self.series[symbol]
        instrument = self.metadata(symbol)
        try:
            if self.mode == "historical":
                imported = self.import_for(symbol)
                if imported:
                    result = (
                        tuple(market_data.Candle(**item) for item in imported.rows),
                        imported.source,
                        imported.version,
                    )
                else:
                    result = market_data.historical(symbol)
            elif self.mode == "upstox":
                if not instrument["instrument_key"]:
                    raise LookupError("No Upstox identifier for this instrument")
                result = upstox.history(
                    symbol,
                    instrument_key=instrument["instrument_key"],
                    refresh=refresh,
                    completed_through=completed_date(
                        self.db_engine, self.account.id, exchange=instrument["exchange"]
                    ),
                )
            else:
                if symbol not in market_data.INSTRUMENTS:
                    raise LookupError(
                        "This symbol has no synthetic series. Select a configured historical source or a demo instrument."
                    )
                result = market_data.series(symbol, self.mode)
        except (KeyError, LookupError) as exc:
            raise HTTPException(503, str(exc)) from exc
        rows, source, version = result
        info = market_data.provenance(rows, self.mode, source, version)
        info.update({"symbol": symbol, "exchange": instrument["exchange"], "quality": market_data.quality(rows)})
        if self.mode == "historical" and imported:
            info["imported_at"] = imported.synced_at
        self.series[symbol] = rows, info
        return rows, info

    def symbols(self):
        if self.mode == "historical":
            available = legacy_symbols()
            if self.account and not self.account.demo:
                with transaction(self.db_engine) as db:
                    available.update(
                        db.scalars(
                            select(HistoricalImport.symbol).where(HistoricalImport.account_id == self.account.id)
                        )
                    )
            return sorted(available) or list(market_data.INSTRUMENTS)
        if self.mode == "upstox":
            return list(dict.fromkeys([*market_data.INSTRUMENTS, *self.account.watchlist[:12]]))
        return list(market_data.INSTRUMENTS)


def refresh_catalogue(engine, instruments, memberships=None):
    memberships = memberships or {}
    with transaction(engine, write=True) as db:
        if engine.dialect.name == "postgresql":
            db.execute(text("LOCK TABLE market_instruments IN SHARE ROW EXCLUSIVE MODE"))
        previous = {item.instrument_key: item for item in db.scalars(select(MarketInstrument))}
        updated = []
        for row in instruments.values():
            key = row["instrument_key"]
            old = previous.get(key)
            existing = old.index_memberships or [] if old else []
            indexes = sorted(
                {index for index in existing if index not in memberships}
                | {index for index, values in memberships.items() if key in values}
            )
            industry = next((values[key] for values in memberships.values() if values.get(key)), None)
            sector = row["sector"]
            if sector == "Unclassified":
                sector = industry or (old.sector if old else sector)
            updated.append({**row, "sector": sector, "index_memberships": indexes})
        exchanges = {row["exchange"] for row in instruments.values()}
        db.execute(delete(MarketInstrument).where(MarketInstrument.exchange.in_(exchanges)))
        checked = timestamp()
        db.add_all(MarketInstrument(**row, synced_at=checked) for row in updated)
    return checked


class Upload(BaseModel):
    symbol: str = Field(min_length=1, max_length=20)
    source: str = Field(min_length=3, max_length=160)
    content: str = Field(min_length=1, max_length=market_data.CSV_LIMIT)
    authorized: Literal[True]


@router.get("/template")
def csv_template():
    return PlainTextResponse(
        ",".join(market_data.CSV_COLUMNS) + "\n",
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="quantengine-daily-ohlcv.csv"'},
    )


@router.post("/imports")
def upload(data: Upload, request: Request):
    account = account_for(request, required=True)
    if account.demo:
        raise HTTPException(403, "Sign in with a registered account to save private imports")
    rate_limit(request, "csv-upload", 35, seconds=60)
    symbol = market_data.canonical(data.symbol)
    Feed(request, "historical").metadata(symbol)
    try:
        rows = market_data.csv_rows(data.content)
    except (ValueError, csv.Error) as exc:
        raise HTTPException(422, str(exc)) from exc
    source = data.source.strip()
    if len(source) < 3:
        raise HTTPException(422, "Provide the actual dataset source")
    version = market_data.content_version(rows)
    details = market_data.quality(rows)
    with transaction(request.app.state.engine, write=True) as db:
        owner = current(db, request, write=True)
        saved = db.get(HistoricalImport, (owner.id, symbol))
        if saved is None:
            saved = HistoricalImport(account_id=owner.id, symbol=symbol)
            db.add(saved)
        saved.source, saved.version, saved.rows = source, version, market_data.chart(rows)
        saved.quality, saved.synced_at = details, timestamp()
        return {
            "symbol": symbol,
            "source": source,
            "version": version,
            "quality": details,
            "synced_at": saved.synced_at,
        }


@router.get("/status")
def status(request: Request):
    account = account_for(request, required=True)
    with transaction(request.app.state.engine) as db:
        imports = db.scalars(
            select(HistoricalImport)
            .where(HistoricalImport.account_id == account.id)
            .order_by(HistoricalImport.symbol)
        ).all()
        checks = db.scalars(select(ProviderCheck).where(ProviderCheck.account_id == account.id)).all()
        master_count, master_at = db.execute(select(func.count(), func.max(MarketInstrument.synced_at))).one()
    can_use_upstox = authorized_upstox(account)
    return {
        "demo_count": len(market_data.INSTRUMENTS),
        "catalogue_count": master_count or len(market_data.INSTRUMENTS),
        "catalogue_synced_at": master_at,
        "upstox": can_use_upstox,
        "server_csv_files": len(legacy_symbols()) if not account.demo else 0,
        "csv_enabled": not account.demo,
        "imports": [
            {
                "symbol": row.symbol,
                "source": row.source,
                "version": row.version,
                "synced_at": row.synced_at,
                "quality": market_data.quality(tuple(market_data.Candle(**item) for item in row.rows)),
            }
            for row in imports
        ],
        "checks": {
            row.provider: {"last_test": row.checked_at, "last_success": row.success_at, "error": row.detail}
            for row in checks
        },
        "timeframes": {
            "synthetic": ["daily", "weekly", "monthly"],
            "historical": ["daily", "weekly", "monthly"],
            "upstox": ["daily", "weekly", "monthly", "15m", "1h"] if can_use_upstox else [],
        },
    }


@router.post("/catalogue/refresh")
def refresh(request: Request):
    account = account_for(request, required=True)
    if account.demo:
        raise HTTPException(403, "Sign in to refresh the shared public instrument catalogue")
    rate_limit(request, "catalogue-refresh", 3, seconds=120)
    try:
        items = catalogue.download_master()
    except LookupError as exc:
        raise HTTPException(503, str(exc)) from exc
    try:
        items.update(catalogue.download_master("BSE"))
    except LookupError:
        pass
    synced = refresh_catalogue(request.app.state.engine, items, catalogue.download_constituents())
    return {"instruments": len(items), "synced_at": synced}


@router.post("/test")
def test_provider(
    request: Request,
    provider: Mode = "historical",
    symbol: str = Query(default="RELIANCE", max_length=20),
    refresh: bool = False,
):
    account_for(request, required=True)
    rate_limit(request, "provider-tests", 20, seconds=60)
    error, data = None, None
    try:
        _, data = Feed(request, provider).fetch(symbol, refresh=refresh)
    except HTTPException as exc:
        error = str(exc.detail)
    checked = timestamp()
    with transaction(request.app.state.engine, write=True) as db:
        owner = current(db, request, write=True)
        state = db.get(ProviderCheck, (owner.id, provider))
        if state is None:
            state = ProviderCheck(account_id=owner.id, provider=provider)
            db.add(state)
        state.checked_at, state.detail = checked, error
        if error is None:
            state.success_at = checked
    return {"ok": error is None, "checked_at": checked, "data": data, "error": error}


@router.get("/catalogue")
def search(
    request: Request,
    q: str = Query(default="", max_length=60),
    sector: str = Query(default="", max_length=50),
    exchange: Literal["", "NSE", "BSE"] = "",
    offset: int = Query(default=0, ge=0, le=10000),
    limit: int = Query(default=30, ge=1, le=80),
    demo_only: bool = False,
    index: Literal["", "NIFTY50", "NIFTY100", "NIFTY500"] = "",
):
    account = account_for(request)
    query_text = q.strip().lower()
    alias = market_data.ALIASES.get(query_text.upper())
    with transaction(request.app.state.engine) as db:
        if not demo_only and db.scalar(select(func.count()).select_from(MarketInstrument)):
            base = select(MarketInstrument)
            if query_text:
                criteria = [
                    func.lower(getattr(MarketInstrument, key)).contains(query_text, autoescape=True)
                    for key in ("symbol", "name", "sector", "exchange")
                ]
                if alias:
                    criteria.append(MarketInstrument.symbol == alias)
                base = base.where(or_(*criteria))
            if sector:
                base = base.where(MarketInstrument.sector == sector)
            if exchange:
                base = base.where(MarketInstrument.exchange == exchange)
            if index:
                # The catalogue is bounded by the provider's equity master; keep SQLite and PostgreSQL parity.
                matched = [
                    item
                    for item in db.scalars(base.order_by(MarketInstrument.symbol))
                    if index in (item.index_memberships or [])
                ]
                total = len(matched)
                records = matched[offset : offset + limit]
            else:
                total = db.scalar(select(func.count()).select_from(base.subquery()))
                records = db.scalars(base.order_by(MarketInstrument.symbol).offset(offset).limit(limit))
            data = [catalogue_item(item) for item in records]
            sectors = list(
                db.scalars(select(MarketInstrument.sector).distinct().order_by(MarketInstrument.sector))
            )
        else:
            items = [fallback(item) for item in sorted(market_data.INSTRUMENTS)]
            sectors = sorted({item["sector"] for item in items})
            filtered = [
                item
                for item in items
                if (not sector or item["sector"] == sector)
                and exchange != "BSE"
                and (
                    query_text in " ".join(item[key] for key in ("symbol", "name", "sector", "exchange")).lower()
                    or item["symbol"] == alias
                )
            ]
            total, data = (0, []) if index else (len(filtered), filtered[offset : offset + limit])
        imported = {}
        if account and not account.demo and data:
            imported = {
                row.symbol: row.quality["last_session"]
                for row in db.scalars(
                    select(HistoricalImport).where(
                        HistoricalImport.account_id == account.id,
                        HistoricalImport.symbol.in_([item["symbol"] for item in data]),
                    )
                )
            }
    legacy = legacy_symbols() if account and not account.demo else set()
    for item in data:
        item["coverage"] = {
            "demo": item["symbol"] in market_data.INSTRUMENTS,
            "imported_as_of": imported.get(item["symbol"]),
            "server_csv_detected": item["symbol"] in legacy,
            "upstox": "available to request"
            if authorized_upstox(account) and item["instrument_key"]
            else "unverified",
        }
    return {"items": data, "total": total, "offset": offset, "sectors": sectors}


@router.get("/events/{symbol}")
def market_events(symbol: str, request: Request):
    instrument = Feed(request, "upstox").metadata(symbol)
    rate_limit(request, "market-events", 24, seconds=60)
    result = {"actions": None, "holidays": None, "errors": []}
    checks = [("holidays", upstox.market_holidays)]
    if instrument["kind"] == "equity" and instrument["instrument_key"]:
        checks.append(("actions", lambda: upstox.corporate_actions(instrument["instrument_key"])))
    for key, fetch in checks:
        try:
            result[key] = fetch()
        except (LookupError, TypeError) as exc:
            result["errors"].append(str(exc))
    return result


class SourcePreference(BaseModel):
    source: Mode


@router.put("/preference")
def source_preference(data: SourcePreference, request: Request):
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        if account.demo and data.source != "synthetic":
            raise HTTPException(403, "Guest workspaces use the simulation dataset")
        if data.source == "upstox" and not authorized_upstox(account):
            raise HTTPException(403, "Upstox is available only to the configured private owner")
        account.profile = {**account.profile, "research_source": data.source}
        return {"preferred": data.source}

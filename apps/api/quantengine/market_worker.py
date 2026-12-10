"""Singleton private Upstox worker. Run separately from the web/API processes."""

import logging
import os
import threading
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
from fastapi import HTTPException
from sqlalchemy import select, text
from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

from engines import catalogue, live_market, market_data, prediction, upstox
from engines.backtesting import signal
from engines.financial_math import TradePlan, calculate, money
from engines.indicators import technical
from quantengine import forecasts, live_state, market_overview
from quantengine.db import Account, MarketInstrument, ShadowForecast, engine, find_account, transaction
from quantengine.market_workspace import authorized_upstox, fallback, refresh_catalogue

LOG = logging.getLogger(__name__)


def calendar_for(day):
    return live_market.schedule(day, upstox.market_timings(day), upstox.market_holidays())


def session_bounds(now, today_calendar):
    """Return the latest completed NSE date and the next conservative prediction cutoff."""
    local_day = now.astimezone(market_data.EXCHANGE_TIMEZONE).date()
    latest = None
    for offset in range(10):
        day = local_day - timedelta(days=offset)
        slots = (today_calendar if not offset else calendar_for(day))["NSE"]["slots"]
        if slots and now >= datetime.fromisoformat(slots[-1]["closes"]) + timedelta(minutes=15):
            latest = day
            break
    if latest is None:
        return None, None
    for offset in range(1, 11):
        day = latest + timedelta(days=offset)
        try:
            slots = (today_calendar if day == local_day else calendar_for(day))["NSE"]["slots"]
        except (LookupError, ValueError):
            return latest, None
        if slots:
            return latest, datetime.fromisoformat(slots[0]["opens"]) - timedelta(minutes=15)
    return latest, None


def instrument_map(database, owner):
    with transaction(database) as db:
        listed = db.scalars(select(MarketInstrument)).all()
        watch = db.get(Account, owner).watchlist
        pending = {
            row.symbol
            for row in db.scalars(
                select(ShadowForecast).where(
                    ShadowForecast.account_id == owner,
                    ShadowForecast.source == "upstox",
                )
            )
            if row.outcome is None
        }
    items = {symbol: fallback(symbol) for symbol in market_data.INSTRUMENTS}
    for symbol, (name, key) in live_market.BENCHMARKS.items():
        items[symbol] = {"name": name, "sector": "Index", "kind": "index", "instrument_key": key}
    priority = list(dict.fromkeys([*market_data.INSTRUMENTS, *watch[:20], *sorted(pending), "NIFTYBANK"]))
    for item in listed:
        if item.symbol in priority or item.kind == "index" or item.index_memberships:
            items[item.symbol] = {
                "name": item.name,
                "sector": item.sector,
                "kind": item.kind,
                "instrument_key": item.instrument_key,
            }
    # Budget one historical request per symbol per close cycle. The streaming universe is broader.
    return items, [symbol for symbol in priority if symbol in items][:40]


def stream(database, owner, stop):
    wait = 2
    previous = live_state.load(database, owner, "stream").get("stream", {})
    quotes = previous.get("quotes", {})
    frame_at = previous.get("frame_at")
    while not stop.is_set():
        try:
            state = live_state.load(database, owner, "calendar").get("calendar", {})
            now = datetime.now(UTC)
            exchanges = [live_market.phase(state, exchange, now) for exchange in ("NSE", "BSE")]
            if not any(value in ("open", "pre_open") for value in exchanges):
                live_state.save(
                    database,
                    owner,
                    "stream",
                    {"connected": False, "quotes": quotes, "frame_at": frame_at, "error": None},
                )
                stop.wait(15)
                continue
            items, _ = instrument_map(database, owner)
            keys = {row["instrument_key"]: symbol for symbol, row in items.items()}
            quotes = {symbol: row for symbol, row in quotes.items() if symbol in items}
            endpoint = upstox.stream_url()
            tls = httpx.create_ssl_context() if endpoint.startswith("wss://") else None
            with connect(
                endpoint, ssl=tls, open_timeout=8, close_timeout=2, max_size=8_000_000, max_queue=64
            ) as socket:
                socket.send(live_market.subscription(keys))
                last_save = last_frame = last_refresh = datetime.now(UTC)
                received = False
                while not stop.is_set():
                    now = datetime.now(UTC)
                    if now - last_refresh >= timedelta(minutes=3):
                        state = live_state.load(database, owner, "calendar").get("calendar", {})
                        revised, _ = instrument_map(database, owner)
                        if keys != {row["instrument_key"]: symbol for symbol, row in revised.items()}:
                            break
                        last_refresh = now
                    if now - last_frame > timedelta(seconds=35) or not any(
                        live_market.phase(state, exchange, now) in ("open", "pre_open")
                        for exchange in ("NSE", "BSE")
                    ):
                        break
                    try:
                        frame = socket.recv(timeout=1)
                    except TimeoutError:
                        frame = None
                    if frame is not None:
                        updates = live_market.decode(frame, now=datetime.now(UTC), subscribed=keys)
                        last_frame = datetime.now(UTC)
                        frame_at = last_frame.isoformat()
                        received = True
                        wait = 2
                        for symbol, row in updates.items():
                            old = quotes.get(symbol)
                            if not old or row["as_of"] >= old["as_of"]:
                                quotes[symbol] = row
                    if now - last_save >= timedelta(seconds=5):
                        live_state.save(
                            database,
                            owner,
                            "stream",
                            {
                                "connected": received,
                                "quotes": quotes,
                                "frame_at": frame_at,
                                "error": None,
                            },
                        )
                        last_save = now
        except (LookupError, WebSocketException, OSError, TypeError, ValueError):
            LOG.warning("Upstox feed disconnected. Retrying without exposing connection details.")
        live_state.save(
            database,
            owner,
            "stream",
            {
                "connected": False,
                "quotes": quotes,
                "frame_at": frame_at,
                "error": "Stream unavailable or awaiting a new session",
            },
        )
        stop.wait(wait)
        wait = min(wait * 2, 120)


def proposed_plan(rows, stats):
    if not stats["atr14"]:
        return None
    entry = money(Decimal(str(rows[-1].close)))
    risk = money(Decimal(str(stats["atr14"])) * Decimal("1.5"))
    if not 0 < risk < entry:
        return None
    plan = TradePlan(
        entry=entry,
        stop=entry - risk,
        target=entry + 2 * risk,
        capital=Decimal(100000),
        risk_pct=Decimal(1),
        per_share_cost=money(entry * Decimal("0.001")),
        fixed_cost=Decimal(20),
        adverse_stop_cost=money(entry * Decimal("0.001")),
    )
    result = calculate(plan)
    return {
        **{
            key: str(getattr(plan, key))
            for key in ("entry", "target", "stop", "per_share_cost", "fixed_cost", "adverse_stop_cost")
        },
        **{
            key: str(result[key]) if result[key] is not None else None
            for key in (
                "costs",
                "reward_to_risk",
                "potential_profit",
                "planned_loss",
            )
        },
        "quantity": result["quantity"],
    }


def daily_research(database, owner, completed, cutoff, items, symbols, previous):
    current = (
        {row["symbol"]: row for row in previous.get("research", []) if "volatility" in row}
        if previous.get("as_of") == str(completed)
        else {}
    )
    benchmark = ()
    if "NIFTY50" in items:
        try:
            benchmark = upstox.history(
                "NIFTY50", instrument_key=items["NIFTY50"]["instrument_key"], completed_through=completed
            )[0]
        except LookupError:
            pass
    for symbol in symbols:
        if symbol in current:
            continue
        try:
            rows, _, version = upstox.history(
                symbol, instrument_key=items[symbol]["instrument_key"], completed_through=completed
            )
        except LookupError:
            continue
        if rows[-1].date != str(completed):
            continue
        stats = technical(rows, extended=True)
        rules = []
        rule_names = ("volume_breakout", "breakout", "ema_cross", "macd", "rsi", "bollinger", "multi_factor")
        if len(rows) >= 100:
            rules = [rule for rule in rule_names if signal(rule, rows[-250:], 20)]
        model_rows = benchmark if symbol != "NIFTY50" else ()
        report = (
            prediction.evaluate(rows, 5, version, "upstox", "logistic", model_rows)
            if symbol != "SENSEX"
            else {
                "validation": None,
                "reason": "The daily model covers NSE instruments",
                "status": "INSUFFICIENT PREDICTIVE EVIDENCE",
                "algorithm": "logistic",
            }
        )
        validated = report["validation"] or {}
        with transaction(database, write=True) as db:
            if not find_account(db, owner, write=True):
                return previous
            forecasts.resolve_trials(db, owner, "upstox", symbol, rows)
            if cutoff and report.get("_shadow_candidate") and not market_data.quality(rows)["large_close_moves"]:
                data = forecasts.Trial(symbol=symbol, mode="upstox", horizon=5, algorithm="logistic")
                try:
                    forecasts.store_trial(db, owner, data, rows, {"dataset_version": version}, report, cutoff)
                except HTTPException as exc:
                    if exc.status_code != 409:
                        raise
        current[symbol] = {
            "symbol": symbol,
            "close": rows[-1].close,
            "change": rows[-1].close / rows[-2].close - 1,
            "volume": rows[-1].volume,
            "previous_close": rows[-2].close,
            "open": rows[-1].open,
            "high": rows[-1].high,
            "low": rows[-1].low,
            "volatility": stats["volatility"],
            "regime": stats["regime"],
            "rules": rules,
            "hypothetical": proposed_plan(rows, stats) if rules and items[symbol]["kind"] == "equity" else None,
            "model": {
                "reason": report["reason"],
                "status": report["status"],
                "algorithm": report["algorithm"],
                "holdout_samples": validated.get("samples"),
                "log_loss": validated.get("log_loss"),
                "baseline_log_loss": validated.get("baseline_log_loss"),
                "drift": (validated.get("drift") or {}).get("flagged"),
            },
        }
    if not current and previous.get("research"):
        return previous
    return {
        "as_of": str(completed),
        "generated_at": datetime.now(UTC).isoformat(),
        "research": list(current.values()),
        "expected": len(symbols),
        "alerts": [
            {"symbol": row["symbol"], "message": f"Completed session matched {', '.join(row['rules'])}"}
            for row in current.values()
            if row["rules"]
        ][:20],
    }


def synchronize(database, owner, stop):
    states = live_state.load(database, owner, "daily", "metadata", "news", "overview", "events")
    while not stop.is_set():
        now = datetime.now(UTC)
        day = now.astimezone(market_data.EXCHANGE_TIMEZONE).date()
        try:
            try:
                today = calendar_for(day)
                live_state.save(
                    database,
                    owner,
                    "calendar",
                    {"date": str(day), "exchanges": today, "refreshed_at": now.isoformat()},
                )
            except (LookupError, ValueError, TypeError, KeyError, OSError, OverflowError):
                today = None
                LOG.warning("Exchange calendar unavailable. Market status may be unknown.")
            prior_metadata = states.get("metadata", {})
            if prior_metadata.get("date") != str(day) or prior_metadata.get("catalogue_version") != 2:
                try:
                    items = catalogue.download_master()
                    try:
                        items.update(catalogue.download_master("BSE"))
                    except LookupError:
                        LOG.warning("BSE master refresh failed. Keeping the previous BSE catalogue.")
                    memberships = catalogue.download_constituents()
                    refresh_catalogue(database, items, memberships)
                    states["metadata"] = {
                        "date": str(day),
                        "catalogue_version": 2,
                        "available_indexes": sorted(memberships),
                    }
                    live_state.save(database, owner, "metadata", states["metadata"])
                except LookupError:
                    LOG.warning("Instrument master refresh failed. Keeping the last successful catalogue.")
            instruments, symbols = instrument_map(database, owner)
            overview = market_overview.collect_quotes(instruments, states.get("overview", {}).get("quotes", {}))
            states["overview"] = overview
            live_state.save(database, owner, "overview", overview)
            recent_news = states.get("news", {})
            if (
                recent_news.get("slot") != int(now.timestamp()) // 900
                or not recent_news.get("items")
                or recent_news.get("format") != 2
            ):
                try:
                    news = market_overview.collect_news(instruments, symbols)
                    states["news"] = {"items": news, "format": 2, "slot": int(now.timestamp()) // 900}
                    live_state.save(database, owner, "news", states["news"])
                except (LookupError, TypeError):
                    live_state.save(database, owner, "news", {**recent_news, "refresh_failed": True})
            if states.get("events", {}).get("date") != str(day):
                try:
                    events = market_overview.upcoming_events(instruments, symbols, day)
                    states["events"] = {"date": str(day), "items": events}
                    live_state.save(database, owner, "events", states["events"])
                except (LookupError, TypeError):
                    LOG.warning("Market events unavailable. Keeping the previous calendar.")
            completed, cutoff = session_bounds(now, today) if today else (None, None)
            if completed:
                bse_slots = today["BSE"]["slots"]
                if completed < day or (
                    bse_slots and now >= datetime.fromisoformat(bse_slots[-1]["closes"]) + timedelta(minutes=15)
                ):
                    symbols.append("SENSEX")
                daily = states.get("daily", {})
                updated = daily_research(database, owner, completed, cutoff, instruments, symbols, daily)
                if {k: v for k, v in updated.items() if k != "generated_at"} != {
                    k: v for k, v in daily.items() if k not in {"generated_at", "saved_at"}
                }:
                    live_state.save(database, owner, "daily", updated)
                    states["daily"] = updated
        except (LookupError, ValueError, TypeError, KeyError, OSError, OverflowError):
            LOG.warning("Upstox synchronization incomplete. Calendar and research will be retried.")
        stop.wait(180)


def main():
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("websockets").setLevel(logging.WARNING)
    owner = os.getenv("QUANTENGINE_UPSTOX_OWNER_ID", "").strip()
    if not owner or not os.getenv("QUANTENGINE_UPSTOX_ACCESS_TOKEN"):
        LOG.error("Configure the private owner ID and Upstox Analytics Token before starting the worker.")
        return 2
    if engine.dialect.name != "postgresql":
        LOG.error("The continuous worker requires PostgreSQL for its singleton lock.")
        return 2
    with engine.connect() as lock:
        if not lock.scalar(text("SELECT pg_try_advisory_lock(49132081)")):
            LOG.error("A QuantEngine market worker is already active.")
            return 2
        with transaction(engine) as db:
            if not authorized_upstox(db.get(Account, owner)):
                LOG.error("The configured Upstox owner must be a registered QuantEngine account.")
                return 2
        stop = threading.Event()
        from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = {pool.submit(synchronize, engine, owner, stop), pool.submit(stream, engine, owner, stop)}
            try:
                done, _ = wait(jobs, return_when=FIRST_COMPLETED)
                for job in done:
                    job.result()
            except KeyboardInterrupt:
                pass
            finally:
                stop.set()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

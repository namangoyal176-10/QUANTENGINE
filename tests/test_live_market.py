import json
import threading
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from quantengine import live_state, market_worker
from quantengine.db import Account, Base, make_engine, transaction
from websockets.sync.server import serve

from engines import live_market, market_data, upstox
from engines.upstox_protocol import market_data_feed_pb2 as protocol

IST = ZoneInfo("Asia/Kolkata")


def ms(value):
    return int(value.timestamp() * 1000)


def timings(day):
    open_at = datetime.combine(day, datetime.min.time(), IST).replace(hour=9, minute=15)
    return [{"exchange": "NSE", "start_time": ms(open_at), "end_time": ms(open_at.replace(hour=15, minute=30))}]


def frame(key, now, *, is_update=True):
    result = protocol.FeedResponse(
        type=protocol.live_feed if is_update else protocol.initial_feed, currentTs=ms(now)
    )
    equity = result.feeds[key].fullFeed.marketFF
    equity.ltpc.ltp = 120
    equity.ltpc.cp = 100
    equity.ltpc.ltt = ms(now)
    equity.vtt = 40000
    equity.marketOHLC.ohlc.add(interval="1d", open=105, high=125, low=95, close=120, vol=40000, ts=ms(now))
    return result.SerializeToString()


def test_schedule_respects_ist_holidays_and_next_exchange_session(monkeypatch):
    now = datetime(2026, 12, 11, 9, 7, tzinfo=IST)
    holiday = now.date() - timedelta(days=1)
    monkeypatch.setattr(
        market_worker,
        "calendar_for",
        lambda day: live_market.schedule(
            day,
            timings(day) if day.weekday() < 5 and day != holiday else [],
            [{"date": str(holiday), "closed_exchanges": ["NSE"], "description": "Scheduled closure"}],
        ),
    )
    calendar = {"date": now.date().isoformat(), "exchanges": market_worker.calendar_for(now.date())}
    assert live_market.phase(calendar, "NSE", now) == "pre_open"
    assert live_market.phase(calendar, "NSE", now.replace(hour=10)) == "open"
    assert live_market.phase(calendar, "NSE", now.replace(hour=16)) == "closed"
    assert live_market.phase(calendar, "NSE", now + timedelta(days=1)) == "unknown"
    assert market_worker.calendar_for(holiday)["NSE"]["holiday"] == "Scheduled closure"
    latest, cutoff = market_worker.session_bounds(now.replace(hour=16), calendar["exchanges"])
    assert latest == now.date()
    assert cutoff.astimezone(IST) == datetime(2026, 12, 14, 9, tzinfo=IST)
    latest, cutoff = market_worker.session_bounds(now, calendar["exchanges"])
    assert latest.isoformat() == "2026-12-09" and cutoff.astimezone(IST).hour == 9


def test_stream_freshness_requires_verified_update_and_exchange_open():
    now = datetime(2026, 12, 11, 10, 7, tzinfo=IST)
    key = upstox.KEYS["INFY"]
    quote = live_market.decode(frame(key, now), now, {key: "INFY"})["INFY"]
    assert quote["bar"]["close"] == 120 and quote["volume"] == 40000
    assert live_market.decode(frame(key, now), now, {}) == {}
    assert live_market.freshness(quote, now=now, session="open", connected=True, entitlement="live") == "Live Data"
    initial = live_market.decode(frame(key, now, is_update=False), now, {key: "INFY"})["INFY"]
    assert (
        live_market.freshness(initial, now=now, session="open", connected=True, entitlement="live")
        == "Delayed Data"
    )
    assert (
        live_market.freshness(
            quote, now=now + timedelta(minutes=2), session="open", connected=True, entitlement="live"
        )
        == "Delayed Data"
    )
    assert (
        live_market.freshness(
            quote, now=now + timedelta(minutes=16), session="open", connected=True, entitlement="live"
        )
        == "Disconnected"
    )
    assert (
        live_market.freshness(quote, now=now, session="open", connected=False, entitlement="live")
        == "Disconnected"
    )
    assert (
        live_market.freshness(quote, now=now, session="closed", connected=True, entitlement="live")
        == "Historical Data"
    )


def test_stream_worker_connects_and_persists_binary_provider_frames(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'socket.db'}")
    Base.metadata.create_all(engine)
    owner = "private-feed-owner"
    with transaction(engine, write=True) as db:
        db.add(Account(id=owner))
    now = datetime.now(UTC)
    day = now.astimezone(IST).date()
    open_at, close_at = now - timedelta(seconds=30), now + timedelta(minutes=5)
    calendar = {
        "date": str(day),
        "exchanges": {"NSE": {"slots": [{"opens": open_at.isoformat(), "closes": close_at.isoformat()}]}},
        "refreshed_at": now.isoformat(),
    }
    live_state.save(engine, owner, "calendar", calendar)
    stop = threading.Event()
    seen = {}
    save = live_state.save

    def capture(database, account, channel, payload):
        save(database, account, channel, payload)
        if payload.get("quotes"):
            seen.update(payload)
            stop.set()

    def provider(socket):
        data = json.loads(socket.recv())
        assert data["method"] == "sub" and data["data"]["mode"] == "full"
        key = upstox.KEYS["INFY"]
        assert key in data["data"]["instrumentKeys"]
        socket.send(frame(key, datetime.now(UTC)))
        stop.wait(10)

    monkeypatch.setattr(live_state, "save", capture)
    with serve(provider, "127.0.0.1", 0) as server:
        monkeypatch.setattr(upstox, "stream_url", lambda: f"ws://127.0.0.1:{server.socket.getsockname()[1]}")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        worker = threading.Thread(target=market_worker.stream, args=(engine, owner, stop), daemon=True)
        worker.start()
        try:
            assert stop.wait(12)
            assert seen["connected"]
            assert seen["quotes"]["INFY"]["price"] == 120
        finally:
            stop.set()
            worker.join(5)
    engine.dispose()


def test_completed_session_plan_uses_shared_cost_and_risk_engine():
    rows = market_data.demo_candles("INFY")
    plan = market_worker.proposed_plan(rows, {"atr14": 10})
    assert plan
    assert float(plan["stop"]) == float(plan["entry"]) - 15
    assert float(plan["target"]) == float(plan["entry"]) + 30
    assert 0 < float(plan["reward_to_risk"]) < 2


def test_upstox_appends_current_day_only_when_requested_as_completed(monkeypatch):
    today = datetime.now(IST).date()
    yesterday = today - timedelta(days=1)
    before = yesterday - timedelta(days=1)
    paths = []

    def candles(day):
        return [f"{day}T00:00:00+05:30", 100, 110, 95, 105, 50000, 0]

    def fetch(path, token):
        paths.append(path)
        if "/intraday/" in path:
            return {"candles": [candles(today)]}
        return {"candles": [candles(yesterday), candles(before)]}

    monkeypatch.setenv("QUANTENGINE_UPSTOX_ACCESS_TOKEN", "test-intraday-token")
    monkeypatch.setattr(upstox, "_data", fetch)
    assert upstox.history("INFY", refresh=True)[0][-1].date == str(yesterday)
    assert len(paths) == 1
    assert upstox.history("INFY", completed_through=today)[0][-1].date == str(today)
    assert "/intraday/" in paths[-1]

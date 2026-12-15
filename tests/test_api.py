import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from quantengine import auth, mail
from quantengine.db import Base, PasswordReset, make_engine, transaction
from quantengine.main import create_app

HEADERS = {"X-Quantengine-Request": "1"}
PASSWORD = "Correct-ocean-14281!"


@pytest.fixture
def app(tmp_path):
    auth.limits.clear()
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    yield create_app(engine)
    engine.dispose()


def register(client, name):
    response = client.post(
        "/auth/register",
        json={"email": f"{name}@example.com", "password": PASSWORD, "name": name, "accepted_terms": True},
    )
    assert response.status_code == 201, response.text
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=lax" in response.headers["set-cookie"]


def test_registration_profile_ownership_and_logout(app):
    with TestClient(app, headers=HEADERS) as a, TestClient(app, headers=HEADERS) as b:
        register(a, "first")
        register(b, "second")
        profile = {
            "name": "First",
            "experience": "new",
            "mode": "beginner",
            "objective": "Learn",
            "starting_capital": 25000,
        }
        assert a.put("/auth/me", json=profile).status_code == 200
        assert a.put("/watchlist/INFY", json={"watched": True}).json() == ["INFY"]
        assert a.post("/academy/markets/answers", json={"answer": 1}).json()["passed"]
        assert b.get("/watchlist").json() == []
        assert b.get("/academy").json()["progress"] == {}
        assert b.get("/paper").json()["cash"] == "100000.00"
        token = a.cookies.get("qe_session")
        assert a.post("/auth/logout").status_code == 204
        assert a.get("/auth/me", headers={"Cookie": f"qe_session={token}"}).status_code == 401
        assert (
            a.post(
                "/auth/login", json={"email": "first@example.com", "password": PASSWORD, "remember": True}
            ).status_code
            == 200
        )
        assert a.get("/auth/me").json()["profile"]["name"] == "First"
        assert a.get("/paper").json()["cash"] == "100000.00"
        assert (
            a.request("DELETE", "/auth/me", json={"email": "first@example.com", "password": PASSWORD}).status_code
            == 204
        )
        assert a.get("/paper").status_code == 401


def test_paper_orders_reconcile_and_duplicate_is_atomic(app):
    with TestClient(app, headers=HEADERS) as trader, TestClient(app, headers=HEADERS) as other:
        register(trader, "paper-trader")
        register(other, "other-trader")
        params = {"key": str(uuid4()), "symbol": "INFY", "side": "buy", "shares": 3}
        token = trader.cookies.get("qe_session")

        def order(_):
            with TestClient(app, headers={**HEADERS, "Cookie": f"qe_session={token}"}) as client:
                return client.post("/paper/orders", json=params)

        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(order, range(4)))
        assert [result.status_code for result in responses] == [200] * 4
        assert all(result.json() == responses[0].json() for result in responses)
        assert trader.post("/paper/orders", json={**params, "shares": 4}).status_code == 409
        paper = trader.get("/paper").json()
        assert len(paper["fills"]) == 1 and paper["holdings"][0]["shares"] == 3
        assert paper["reconciled"] and Decimal(paper["cash"]) < Decimal(100000)
        assert other.get("/paper").json()["holdings"] == []
        sell = {**params, "key": str(uuid4()), "side": "sell"}
        assert other.post("/paper/orders", json=sell).status_code == 409
        assert trader.post("/paper/orders", json=sell).status_code == 200
        final = trader.get("/paper").json()
        assert not final["holdings"] and final["reconciled"]
        assert Decimal(final["cash"]) == Decimal(100000) + Decimal(final["realized"])
        assert (
            trader.post("/paper/orders", json={**params, "key": str(uuid4()), "shares": 10000}).status_code == 409
        )


def test_private_replay_has_no_future_and_checks_owner(app):
    with TestClient(app, headers=HEADERS) as a, TestClient(app, headers=HEADERS) as b:
        register(a, "workspace-alpha")
        register(b, "workspace-beta")
        initial = a.post("/replays", json={"symbol": "RELIANCE", "length": 15}).json()
        path = f"/replays/{initial['id']}"
        assert b.get(path).status_code == 404
        assert len(initial["candles"]) == 21
        assert a.put(f"{path}/order", json={"side": "buy", "shares": 2}).json()["pending"]["shares"] == 2
        assert not a.get(path).json()["events"]
        step = a.post(f"{path}/advance?expected_remaining=15").json()
        assert len(step["candles"]) == 22 and step["shares"] == 2
        assert step["events"][0]["date"] == step["candles"][-1]["date"]
        assert step["remaining"] == 14
        assert a.post(f"{path}/advance?expected_remaining=15").json() == step


def test_provenance_pretrade_and_request_origin(app, monkeypatch):
    monkeypatch.delenv("QUANTENGINE_HISTORICAL_DIR", raising=False)
    with TestClient(app, headers=HEADERS) as client:
        assert client.post("/auth/logout", headers={"Origin": "https://unrelated.example"}).status_code == 403
        register(client, "research")
        assert client.get("/stocks/TCS?mode=historical").status_code == 503
        series = client.get("/stocks/TCS?limit=20").json()
        assert len(series["candles"]) == 20 and series["data"]["kind"] == "synthetic"
        result = client.post(
            "/pretrade",
            json={
                "symbol": "TCS",
                "plan": {"entry": 500, "target": 530, "stop": 485, "capital": 100000, "risk_pct": 1},
            },
        ).json()
        assert result["outcome"] == "NO TRADE"
        assert result["plan"]["quantity"] == 66
        assert result["plan"]["expectancy"] is None
        assert client.get("/predictions/TCS?horizon=3").status_code == 422
        assert client.get("/predictions/TCS?horizon=5").status_code == 200


def test_scanner_filters_sector_sorts_and_discloses_signal_basis(app):
    with TestClient(app, headers=HEADERS) as client:
        register(client, "scanner")
        result = client.get("/scanner?sector=Technology&order_by=symbol").json()
        assert [item["symbol"] for item in result["candidates"]] == ["INFY", "TCS"]
        assert all(item["reasons"] and item["data"]["kind"] == "synthetic" for item in result["candidates"])
        high_volume = client.get("/scanner?condition=unusual-volume").json()
        assert all(item["relative_volume"] >= 1.5 for item in high_volume["candidates"])


def test_conditional_orders_reserve_capital_and_fill_once(app):
    from quantengine.paper import START, paper_candle

    with TestClient(app, headers=HEADERS) as a, TestClient(app, headers=HEADERS) as b:
        register(a, "workspace-alpha")
        register(b, "workspace-beta")
        key = str(uuid4())
        limit = max(paper_candle("INFY", START + 1).open, paper_candle("INFY", START + 1).close)
        buy = {"key": key, "symbol": "INFY", "shares": 30, "side": "buy", "kind": "limit", "limit": str(limit)}
        expected = a.post("/paper/orders", json=buy)
        assert expected.status_code == 200, expected.text
        assert expected.json()["status"] == "open"
        assert a.post("/paper/orders", json=buy).json() == expected.json()
        wallet = a.get("/paper").json()
        assert wallet["cash"] == "100000.00" and Decimal(wallet["available_cash"]) < Decimal(wallet["cash"])
        assert not wallet["holdings"]
        assert b.delete(f"/paper/orders/{key}").status_code == 404
        assert a.post("/paper/orders", json={**buy, "key": str(uuid4())}).status_code == 409
        path = f"/paper/advance?expected_cursor={START}"
        assert len(a.post(path).json()["fills"]) == 1
        assert a.post(path).json()["fills"] == []
        wallet = a.get("/paper").json()
        assert wallet["holdings"][0]["shares"] == 30 and wallet["reserved_cash"] == "0.00" and wallet["reconciled"]
        assert a.post("/paper/orders", json=buy).json()["status"] == "filled"
        sell = {
            "key": str(uuid4()),
            "symbol": "INFY",
            "shares": 30,
            "side": "sell",
            "kind": "target",
            "limit": "999999",
        }
        assert a.post("/paper/orders", json=sell).json()["status"] == "open"
        assert a.get("/paper").json()["holdings"][0]["available_shares"] == 0
        assert (
            a.post(
                "/paper/orders", json={**sell, "key": str(uuid4()), "kind": "market", "limit": None}
            ).status_code
            == 409
        )
        assert a.delete(f"/paper/orders/{sell['key']}").json()["status"] == "cancelled"
        assert a.get("/paper").json()["holdings"][0]["available_shares"] == 30


@pytest.fixture
def resend_messages(monkeypatch):
    monkeypatch.setenv("QUANTENGINE_RESEND_API_KEY", "re_fixture_only")
    monkeypatch.setenv("QUANTENGINE_RESEND_FROM", "QuantEngine AI <support@example.com>")
    monkeypatch.setenv("QUANTENGINE_PUBLIC_ORIGIN", "http://localhost:3000")
    received = []

    def send(request):
        assert request.method == "POST" and str(request.url) == mail.RESEND_EMAILS
        assert request.headers["authorization"] == "Bearer re_fixture_only"
        received.append(json.loads(request.content))
        return httpx.Response(200, json={"id": str(uuid4())})

    monkeypatch.setattr(mail, "http_client", lambda: httpx.Client(transport=httpx.MockTransport(send)))
    return received


def email_token(message, path):
    return message["text"].split(f"/{path}#token=", 1)[1].split()[0]


def test_password_reset_is_single_use_and_revokes_sessions(app, resend_messages):
    with TestClient(app, headers=HEADERS) as client:
        email = "recovery@example.com"
        registration = client.post(
            "/auth/register",
            json={"email": email, "password": PASSWORD, "name": "Recovery", "accepted_terms": True},
        )
        assert registration.json() == {"verification_required": True}
        assert (
            client.post(
                "/auth/verification/confirm", json={"token": email_token(resend_messages[-1], "verify-email")}
            ).status_code
            == 204
        )
        assert client.post("/auth/login", json={"email": email, "password": PASSWORD}).is_success
        response = client.post("/auth/password/request", json={"email": email})
        assert response.status_code == 202
        assert (
            response.json() == client.post("/auth/password/request", json={"email": "unknown@example.com"}).json()
        )
        old_cookie = client.cookies.get("qe_session")
        assert resend_messages[-2]["subject"] == "Welcome to QuantEngine AI"
        reset_message = resend_messages[-1]
        assert "15 minutes" in reset_message["html"] and "15 minutes" in reset_message["text"]
        payload = {"token": email_token(reset_message, "reset-password"), "password": "Another-strong-phrase!"}
        with transaction(app.state.engine) as db:
            assert db.get(PasswordReset, payload["token"]) is None
            saved = db.get(PasswordReset, auth.digest(payload["token"]))
            assert 895 <= saved.expires - auth.timestamp() <= 900
        assert client.post("/auth/password/reset", json=payload).status_code == 204
        assert resend_messages[-1]["subject"] == "Your QuantEngine AI password changed"
        with transaction(app.state.engine) as db:
            assert db.get(PasswordReset, auth.digest(payload["token"])) is None
        assert client.get("/auth/me", headers={"Cookie": f"qe_session={old_cookie}"}).status_code == 401
        assert client.post("/auth/password/reset", json=payload).status_code == 400
        assert client.post("/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401
        assert (
            client.post("/auth/login", json={"email": email, "password": payload["password"]}).status_code == 200
        )


def test_provider_authorization_and_tata_alias(app, monkeypatch):
    from engines import upstox

    monkeypatch.setenv("QUANTENGINE_UPSTOX_ACCESS_TOKEN", "mock-provider-token")
    monkeypatch.setenv("QUANTENGINE_UPSTOX_OWNER_ID", "pending-owner")
    monkeypatch.setattr(
        upstox, "snapshot", lambda symbol: {"price": 100, "as_of": "2026-12-10T09:00:00+00:00", "symbol": symbol}
    )
    with TestClient(app, headers=HEADERS) as client:
        assert client.get("/stocks/TCS/quote").status_code == 401
        register(client, "unlicensed")
        assert client.get("/instruments?q=TATAMOTORS").json()[0]["symbol"] == "TMPV"
        assert client.get("/stocks/TATAMOTORS").json()["symbol"] == "TMPV"
        assert client.get("/stocks/TCS/quote").status_code == 403
        register(client, "licensed")
        monkeypatch.setenv("QUANTENGINE_UPSTOX_OWNER_ID", client.get("/auth/me").json()["workspace_id"])
        assert client.get("/market-integrations").json()["upstox"]
        assert client.get("/stocks/TATAMOTORS/quote").json()["symbol"] == "TMPV"


def test_prediction_is_recorded_without_publishing_probabilities(app):
    with TestClient(app, headers=HEADERS) as client:
        register(client, "predictions")
        report = client.get("/predictions/INFY?horizon=5").json()
        assert report["probabilities"] is None and report["validation"] is not None
        assert client.get("/prediction-history/INFY").json() == [report]
        assert not client.get("/prediction-history/TCS").json()


def test_csv_import_repairs_unconfigured_source_and_remains_private(app, monkeypatch):
    for key in ("QUANTENGINE_HISTORICAL_DIR", "QUANTENGINE_HISTORICAL_SOURCE"):
        monkeypatch.delenv(key, raising=False)
    rows = "date,open,high,low,close,volume\n2025-10-01,100,110,98,105,1000\n2025-10-03,105,120,104,115,2000\n"
    payload = {"symbol": "RELIANCE", "source": "Authorized unit test fixture", "content": rows, "authorized": True}
    with TestClient(app, headers=HEADERS) as a, TestClient(app, headers=HEADERS) as b:
        register(a, "csv-owner")
        register(b, "csv-other")
        assert a.get("/stocks/RELIANCE?mode=historical").status_code == 503
        assert a.post("/market-data/imports", json={**payload, "authorized": False}).status_code == 422
        assert (
            a.post(
                "/market-data/imports", json={**payload, "content": rows.replace("2025-10-03", "2025-10-01")}
            ).status_code
            == 422
        )
        saved = a.post("/market-data/imports", json=payload)
        assert saved.status_code == 200, saved.text
        assert saved.json()["quality"]["observations"] == 2
        chart = a.get("/stocks/RELIANCE?mode=historical").json()
        assert (chart["data"]["kind"], chart["data"]["source"], chart["close"]) == (
            "historical",
            payload["source"],
            115,
        )
        assert chart["data"]["freshness"] == "stale"
        assert a.post("/market-data/test?provider=historical").json()["ok"]
        assert a.get("/market-data/status").json()["checks"]["historical"]["last_success"]
        assert b.get("/stocks/RELIANCE?mode=historical").status_code == 503
        assert b.get("/market-data/status").json()["imports"] == []
        assert b.post("/market-data/test?provider=historical").json()["data"] is None
        assert (
            a.get("/market-data/catalogue?q=reliance").json()["items"][0]["coverage"]["imported_as_of"]
            == "2025-10-03"
        )
        assert b.get("/market-data/catalogue?q=reliance").json()["items"][0]["coverage"]["imported_as_of"] is None


def test_catalogue_search_through_synced_company_and_coverage(app, monkeypatch):
    from engines import catalogue

    items = {
        "AXISBANK": {
            "symbol": "AXISBANK",
            "kind": "equity",
            "exchange": "NSE",
            "name": "Axis Bank",
            "instrument_key": "NSE_EQ|fixture23",
            "sector": "Banking",
        }
    }
    monkeypatch.setattr(catalogue, "download_master", lambda exchange="NSE": items if exchange == "NSE" else {})
    monkeypatch.setattr(
        catalogue, "download_constituents", lambda: {"NIFTY100": {items["AXISBANK"]["instrument_key"]: "Banking"}}
    )
    with TestClient(app, headers=HEADERS) as client:
        assert client.post("/market-data/catalogue/refresh").status_code == 401
        register(client, "catalogue-owner")
        assert client.post("/market-data/catalogue/refresh").json()["instruments"] == 1
        search = client.get("/market-data/catalogue?q=axis&sector=Banking&limit=1").json()
        assert search["total"] == 1
        assert search["items"][0]["symbol"] == "AXISBANK"
        assert not search["items"][0]["coverage"]["demo"]
        assert client.get("/market-data/catalogue?index=NIFTY100").json()["total"] == 1
        assert client.get("/market-data/catalogue?index=NIFTY50").json()["total"] == 0
        assert client.get("/market-data/catalogue?offset=1").json()["items"] == []


def test_forward_recording_refuses_stale_history(app):
    rows = "date,open,high,low,close,volume\n2025-10-01,100,110,98,105,1000\n2025-10-03,105,120,104,115,2000\n"
    with TestClient(app, headers=HEADERS) as client:
        register(client, "forecast-owner")
        assert client.post(
            "/market-data/imports",
            json={"symbol": "TCS", "source": "Stale unit fixture", "content": rows, "authorized": True},
        ).is_success
        response = client.post(
            "/forward-evaluation/record",
            json={"symbol": "TCS", "mode": "historical", "horizon": 5, "algorithm": "lightgbm"},
        )
        assert response.status_code == 409
        assert client.get("/forward-evaluation/TCS").json() == []


def test_mode_is_persisted_without_replacing_identity_wallet_or_progress(app):
    credentials = {"email": "mode-workspace@example.com", "password": PASSWORD}
    with TestClient(app, headers=HEADERS) as client:
        assert client.put("/auth/mode", json={"mode": "beginner"}).status_code == 401
        registered = client.post(
            "/auth/register", json={**credentials, "mode": "beginner", "name": "Mode test", "accepted_terms": True}
        ).json()
        assert registered["profile"]["mode"] == "beginner"
        assert client.put("/watchlist/INFY", json={"watched": True}).status_code == 200
        assert client.post("/academy/markets/answers", json={"answer": 1}).json()["passed"]
        fill = client.post(
            "/paper/orders", json={"symbol": "INFY", "shares": 1, "side": "buy", "key": str(uuid4())}
        )
        assert fill.is_success
        wallet = client.get("/paper").json()
        cookie = client.cookies.get("qe_session")
        changed = client.put("/auth/mode", json={"mode": "professional"}).json()
        assert changed["profile"]["mode"] == "professional"
        assert changed["workspace_id"] == registered["workspace_id"]
        assert client.cookies.get("qe_session") == cookie
        assert client.put("/auth/mode", json={"mode": "advanced"}).status_code == 422
        assert client.get("/paper").json() == wallet
        assert client.get("/watchlist").json() == ["INFY"]
        assert client.get("/academy").json()["progress"]["markets"]["passed"]
        assert client.post("/auth/logout").status_code == 204
        assert client.post("/auth/login", json=credentials).json()["profile"]["mode"] == "professional"
        assert (
            client.post("/auth/login", json={**credentials, "mode": "beginner"}).json()["profile"]["mode"]
            == "beginner"
        )
        assert client.get("/paper").json() == wallet


def test_legacy_demo_session_does_not_grant_access(app):
    from quantengine.db import Account, LoginSession, transaction

    token = "a" * 43
    with transaction(app.state.engine, write=True) as db:
        db.add(Account(id="legacy-demo", demo=True))
        db.flush()
        db.add(LoginSession(token=auth.digest(token), account_id="legacy-demo", expires=auth.timestamp() + 1000))
    with TestClient(app, headers={**HEADERS, "Cookie": f"qe_session={token}"}) as client:
        assert client.get("/auth/me").status_code == 401
        for endpoint in (
            "/stocks/INFY",
            "/markets",
            "/scanner",
            "/strategies",
            "/academy",
            "/paper",
            "/live-market",
            "/market-data/status",
            "/market-data/catalogue",
            "/saved-strategies",
            "/prediction-history/INFY",
        ):
            assert client.get(endpoint).status_code == 401


def test_live_dashboard_isolates_private_quotes_from_other_accounts_and_demo(app, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from quantengine import live_state

    now = datetime.now(UTC)
    with TestClient(app, headers=HEADERS) as owner, TestClient(app, headers=HEADERS) as guest:
        register(owner, "private-live-owner")
        account_id = owner.get("/auth/me").json()["workspace_id"]
        monkeypatch.setenv("QUANTENGINE_UPSTOX_OWNER_ID", account_id)
        monkeypatch.setenv("QUANTENGINE_UPSTOX_ACCESS_TOKEN", "private-fixture")
        monkeypatch.setenv("QUANTENGINE_UPSTOX_QUOTE_ENTITLEMENT", "live")
        from engines.market_data import EXCHANGE_TIMEZONE

        live_state.save(
            app.state.engine,
            account_id,
            "calendar",
            {
                "date": str(now.astimezone(EXCHANGE_TIMEZONE).date()),
                "exchanges": {
                    "NSE": {
                        "slots": [
                            {
                                "opens": (now - timedelta(seconds=10)).isoformat(),
                                "closes": (now + timedelta(minutes=5)).isoformat(),
                            }
                        ]
                    }
                },
            },
        )
        live_state.save(
            app.state.engine,
            account_id,
            "stream",
            {
                "connected": True,
                "quotes": {
                    "NIFTY50": {"price": 12345, "as_of": now.isoformat(), "change": 0.01, "stream_update": True}
                },
            },
        )
        result = owner.get("/live-market?mode=upstox").json()
        assert result["data_status"] == "Live Data"
        assert result["benchmarks"][0]["quote"]["price"] == 12345
        assert guest.get("/live-market").status_code == 401
        register(guest, "second-live-owner")
        disconnected = guest.get("/live-market?mode=upstox").json()
        assert disconnected["data_status"] == "Disconnected"
        assert disconnected["benchmarks"][0]["quote"] is None
        assert guest.get("/live-market").json()["data_status"] == "Demo Data"


def test_verification_blocks_login_and_uses_single_use_links(app, resend_messages):
    credentials = {"email": "verify@example.com", "password": PASSWORD}
    registration = {**credentials, "name": "Verify", "accepted_terms": True}
    with TestClient(app, headers=HEADERS) as client:
        assert client.post("/auth/register", json={**registration, "accepted_terms": False}).status_code == 422
        response = client.post("/auth/register", json=registration)
        assert response.status_code == 201 and "set-cookie" not in response.headers
        assert client.post("/auth/register", json=registration).status_code == 409
        assert client.post("/auth/login", json=credentials).status_code == 403
        first = email_token(resend_messages[-1], "verify-email")
        assert client.post("/auth/verification/resend", json={"email": credentials["email"]}).status_code == 202
        assert client.post("/auth/verification/confirm", json={"token": first}).status_code == 400
        payload = {"token": email_token(resend_messages[-1], "verify-email")}
        assert client.post("/auth/verification/confirm", json=payload).status_code == 204
        assert client.post("/auth/verification/confirm", json=payload).status_code == 400
        assert client.post("/auth/login", json=credentials).json()["profile"]["mode"] == "beginner"


def test_password_change_and_strategy_ownership(app):
    with TestClient(app, headers=HEADERS) as owner, TestClient(app, headers=HEADERS) as other:
        register(owner, "strategy-owner")
        register(other, "strategy-other")
        preset = owner.post(
            "/saved-strategies", json={"name": "Opening range", "symbol": "INFY", "strategies": ["breakout"]}
        )
        assert preset.status_code == 201
        assert other.get("/saved-strategies").json() == []
        assert other.delete(f"/saved-strategies/{preset.json()['id']}").status_code == 404
        assert owner.get("/saved-strategies").json() == [preset.json()]
        token = owner.cookies.get("qe_session")
        new = "ANew-Workspace-Phrase-482!"
        assert (
            owner.post("/auth/password/change", json={"current": "incorrect", "password": new}).status_code == 403
        )
        assert owner.post("/auth/password/change", json={"current": PASSWORD, "password": new}).status_code == 204
        assert owner.cookies.get("qe_session") != token
        assert owner.get("/auth/me", headers={"Cookie": f"qe_session={token}"}).status_code == 401
        assert owner.get("/saved-strategies").json() == [preset.json()]
        assert (
            owner.post(
                "/auth/login", json={"email": "strategy-owner@example.com", "password": PASSWORD}
            ).status_code
            == 401
        )


def test_optional_oauth_state_is_bound_to_browser_and_consumed_once(app, monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    from quantengine import oauth

    with TestClient(app, headers=HEADERS, follow_redirects=False) as client:
        assert client.get("/auth/oauth/google/start").status_code == 404
        monkeypatch.setenv("QUANTENGINE_GOOGLE_CLIENT_ID", "fixture-client")
        monkeypatch.setenv("QUANTENGINE_GOOGLE_CLIENT_SECRET", "fixture-secret")
        monkeypatch.setenv("QUANTENGINE_PUBLIC_ORIGIN", "http://localhost:3000")
        assert client.get("/auth/integrations").json()["google"]
        monkeypatch.setattr(
            oauth, "verified_identity", lambda *_: ("stable-provider-id", "social@example.com", "Social")
        )
        launch = client.get("/auth/oauth/google/start?accepted_terms=true")
        params = parse_qs(urlsplit(launch.headers["location"]).query)
        assert params["code_challenge_method"] == ["S256"]
        flow_cookie = client.cookies.get("qe_oauth_google")
        callback = f"/auth/oauth/google/callback?code=fixture-code&state={params['state'][0]}"
        assert client.get(callback).headers["location"] == "/login?oauth_error=invalid"
        tampered = flow_cookie[:-1] + "0"
        assert (
            client.get(callback, headers={"Cookie": f"qe_oauth_google={tampered}"}).headers["location"]
            == "/login?oauth_error=invalid"
        )
        response = client.get(callback, headers={"Cookie": f"qe_oauth_google={flow_cookie}"})
        assert response.headers["location"] == "/terminal/beginner"
        session = client.get("/auth/me").json()
        assert session["email"] == "social@example.com" and not session["password_enabled"]
        assert (
            client.get(callback, headers={"Cookie": f"qe_oauth_google={flow_cookie}"}).headers["location"]
            == "/login?oauth_error=invalid"
        )


def test_owner_defaults_to_private_source_and_can_explicitly_choose_demo(app, monkeypatch):
    with TestClient(app, headers=HEADERS) as owner, TestClient(app, headers=HEADERS) as other:
        register(owner, "feed-owner-choice")
        register(other, "other-feed-choice")
        monkeypatch.setenv("QUANTENGINE_UPSTOX_OWNER_ID", owner.get("/auth/me").json()["workspace_id"])
        monkeypatch.setenv("QUANTENGINE_UPSTOX_ACCESS_TOKEN", "fixture-key")
        assert owner.get("/market-integrations").json() == {"upstox": True, "preferred": "upstox"}
        assert other.get("/market-integrations").json() == {"upstox": False, "preferred": "synthetic"}
        assert other.put("/market-data/preference", json={"source": "upstox"}).status_code == 403
        assert owner.put("/market-data/preference", json={"source": "synthetic"}).is_success
        assert owner.get("/market-integrations").json()["preferred"] == "synthetic"


def test_historical_paper_replay_uses_frozen_authorized_next_open(app):
    from engines.market_data import demo_candles

    rows = demo_candles("INFY")[-60:]
    csv_text = "date,open,high,low,close,volume\n" + "\n".join(
        f"{row.date},{row.open},{row.high},{row.low},{row.close},{row.volume}" for row in rows
    )
    with TestClient(app, headers=HEADERS) as owner, TestClient(app, headers=HEADERS) as other:
        register(owner, "historical-replay")
        register(other, "other-historical-replay")
        assert owner.post(
            "/market-data/imports",
            json={"symbol": "INFY", "source": "Authorized test fixture", "content": csv_text, "authorized": True},
        ).is_success
        result = owner.post("/replays", json={"symbol": "INFY", "mode": "historical", "length": 15})
        assert result.status_code == 201, result.text
        replay = result.json()
        assert replay["price_source"] == "Authorized test fixture"
        assert replay["candles"][-1]["date"] == rows[-16].date
        assert other.get(f"/replays/{replay['id']}").status_code == 404
        route = f"/replays/{replay['id']}"
        assert owner.put(f"{route}/order", json={"side": "buy", "shares": 1}).is_success
        updated = owner.post(f"{route}/advance?expected_remaining=15").json()
        assert updated["candles"][-1]["date"] == rows[-15].date
        assert Decimal(updated["events"][0]["price"]) == Decimal(str(rows[-15].open)).quantize(Decimal(".01"))
        assert owner.get("/paper").json()["cash"] == "100000.00"


def test_recovery_honestly_reports_unconfigured_delivery(app, monkeypatch):
    monkeypatch.delenv("QUANTENGINE_RESEND_API_KEY", raising=False)
    with TestClient(app, headers=HEADERS) as client:
        assert not client.get("/auth/integrations").json()["password_reset"]
        response = client.post("/auth/password/request", json={"email": "anyone@example.com"})
        assert response.status_code == 503


def test_recovery_expiration_and_address_throttle(app, monkeypatch):
    with TestClient(app, headers=HEADERS) as client:
        register(client, "short-reset")
        monkeypatch.setenv("QUANTENGINE_RESEND_API_KEY", "re_fixture_only")
        monkeypatch.setenv("QUANTENGINE_RESEND_FROM", "support@example.com")
        monkeypatch.setenv("QUANTENGINE_PUBLIC_ORIGIN", "http://localhost:3000")
        sent = []
        monkeypatch.setattr(mail, "send_reset", lambda mailbox, email, token, minutes: not sent.append(token))
        for _ in range(3):
            assert (
                client.post("/auth/password/request", json={"email": "short-reset@example.com"}).status_code == 202
            )
            assert (
                client.post("/auth/password/request", json={"email": "unknown-short@example.com"}).status_code
                == 202
            )
        for email in ("short-reset@example.com", "unknown-short@example.com"):
            assert client.post("/auth/password/request", json={"email": email}).status_code == 429
        assert len(sent) == 3
        later = auth.timestamp() + 901
        monkeypatch.setattr(auth, "timestamp", lambda: later)
        response = client.post(
            "/auth/password/reset", json={"token": sent[-1], "password": "Expired-test-password!"}
        )
        assert response.status_code == 400
        assert client.get("/auth/me").is_success


def test_resend_rejection_preserves_public_response_and_discards_failed_token(app, monkeypatch):
    with TestClient(app, headers=HEADERS) as client:
        register(client, "provider-reject")
        monkeypatch.setenv("QUANTENGINE_RESEND_API_KEY", "re_fixture_only")
        monkeypatch.setenv("QUANTENGINE_RESEND_FROM", "support@example.com")
        monkeypatch.setenv("QUANTENGINE_PUBLIC_ORIGIN", "http://localhost:3000")
        monkeypatch.setattr(
            mail,
            "http_client",
            lambda: httpx.Client(
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(403, json={"message": "sender rejected"})
                )
            ),
        )
        actual = client.post("/auth/password/request", json={"email": "provider-reject@example.com"})
        unknown = client.post("/auth/password/request", json={"email": "unknown-provider@example.com"})
        assert actual.status_code == 202 and actual.json() == unknown.json()
        with transaction(app.state.engine) as db:
            from sqlalchemy import select

            assert db.scalars(select(PasswordReset)).first() is None


def test_transactional_email_has_an_escaped_html_and_plain_text_link():
    link = "https://app.example.com/verify-email#token=example"
    html, plain = mail.render_message("Welcome, <Tester>", "Complete verification", (link, "Verify email"), None)
    assert "Welcome, &lt;Tester&gt;" in html
    assert html.count(f'href="{link}"') == 2
    assert "If the button doesn’t work" in html and link in plain


def test_resend_test_sender_is_limited_to_loopback(monkeypatch):
    monkeypatch.setenv("QUANTENGINE_RESEND_API_KEY", "re_fixture_only")
    monkeypatch.setenv("QUANTENGINE_RESEND_FROM", "QuantEngine AI <onboarding@resend.dev>")
    monkeypatch.setenv("QUANTENGINE_PUBLIC_ORIGIN", "https://app.example.com")
    assert mail.configuration() is None
    monkeypatch.setenv("QUANTENGINE_PUBLIC_ORIGIN", "http://127.0.0.1:3000")
    assert mail.configuration() is not None


def test_gateway_rejects_direct_and_cross_origin_auth_requests(tmp_path, monkeypatch):
    secret = "fixture-gateway-secret-with-at-least-32-characters"
    origin = "https://terminal.example.com"
    monkeypatch.setenv("QUANTENGINE_PROXY_SECRET", secret)
    monkeypatch.setenv("QUANTENGINE_ORIGINS", origin)
    monkeypatch.setenv("QUANTENGINE_SECURE_COOKIE", "1")
    db = make_engine(f"sqlite:///{tmp_path / 'gateway.db'}")
    Base.metadata.create_all(db)
    payload = {
        "email": "gateway@example.com",
        "password": "Auth-fixture-password-42!",
        "name": "Gateway",
        "accepted_terms": True,
    }
    with TestClient(create_app(db), base_url=origin) as browser:
        headers = {"X-QuantEngine-Request": "1", "Origin": origin}
        assert browser.post("/auth/register", json=payload, headers=headers).status_code == 403
        headers["X-QuantEngine-Proxy"] = secret
        assert (
            browser.post(
                "/auth/register", json=payload, headers={**headers, "Origin": "https://other.example.com"}
            ).status_code
            == 403
        )
        result = browser.post("/auth/register", json=payload, headers=headers)
        assert result.status_code == 201
        cookie = result.headers["set-cookie"].lower()
        assert all(attribute in cookie for attribute in ("secure", "httponly", "samesite=lax", "path=/"))
        assert "domain=" not in cookie
        assert browser.get("/auth/me", headers=headers).status_code == 200
        assert browser.post("/auth/logout", headers=headers).status_code == 204
        assert browser.get("/auth/me", headers=headers).status_code == 401
    db.dispose()


def test_restricted_demo_requires_operator_provisioned_account(app, monkeypatch):
    monkeypatch.setenv("QUANTENGINE_RESTRICTED_DEMO", "1")
    monkeypatch.setenv("QUANTENGINE_SECURE_COOKIE", "1")
    with transaction(app.state.engine, write=True) as db:
        for name in ("private", "restricted"):
            account = auth.new_account(f"{name}@example.com", name, auth.hasher.hash(PASSWORD))
            if name == "restricted":
                account.profile = {**account.profile, "restricted_demo_access": True}
            db.add(account)
    with TestClient(app, base_url="https://example.com", headers=HEADERS) as browser:
        options = browser.get("/auth/integrations").json()
        assert options["restricted_demo"] is True
        assert not any(options[key] for key in ("google", "github", "email_verification", "password_reset"))
        credentials = {"email": "private@example.com", "password": PASSWORD}
        assert browser.post("/auth/login", json=credentials).status_code == 401
        assert (
            browser.post(
                "/auth/register", json={**credentials, "name": "Private", "accepted_terms": True}
            ).status_code
            == 403
        )
        assert browser.post("/auth/password/request", json={"email": credentials["email"]}).status_code == 503
        assert (
            browser.post("/auth/password/reset", json={"token": "a" * 43, "password": PASSWORD}).status_code == 403
        )
        assert browser.post("/auth/verification/confirm", json={"token": "a" * 43}).status_code == 403
        assert browser.get("/paper").status_code == 401
        login = browser.post("/auth/login", json={**credentials, "email": "restricted@example.com"})
        assert login.status_code == 200
        assert all(flag in login.headers["set-cookie"].lower() for flag in ("secure", "httponly", "samesite=lax"))
        assert browser.get("/paper").status_code == 200
        assert browser.post("/auth/logout").status_code == 204
        assert browser.get("/paper").status_code == 401


def test_anonymous_and_existing_guest_sessions_cannot_access_workspace(app):
    from quantengine.db import Account, LoginSession

    token = "x" * 43
    with transaction(app.state.engine, write=True) as db:
        db.add(
            Account(id="expired-guest-feature", demo=True, profile={"guest_workspace": True, "mode": "beginner"})
        )
        db.flush()
        db.add(
            LoginSession(
                token=auth.digest(token), account_id="expired-guest-feature", expires=auth.timestamp() + 300
            )
        )
    with TestClient(app, headers=HEADERS) as client:
        paths = (
            "/auth/me",
            "/markets",
            "/paper",
            "/watchlist",
            "/academy",
            "/live-market",
            "/market-data/catalogue",
        )
        assert client.post("/auth/demo").status_code == 404
        for path in paths:
            assert client.get(path).status_code == 401
        client.cookies.set("qe_session", token)
        for path in paths:
            assert client.get(path).status_code == 401
        assert client.put("/auth/mode", json={"mode": "professional"}).status_code == 401
        assert client.post("/auth/logout").status_code == 204
        with transaction(app.state.engine) as db:
            assert db.get(LoginSession, auth.digest(token)) is None


def test_rbi_press_links_use_https_and_ignore_non_rbi_links():
    from datetime import UTC, datetime

    from quantengine.market_overview import parse_rbi_releases

    feed = b"""<rss><channel>
    <item><title>Policy update</title><link>http://www.rbi.org.in/release</link>
    <pubDate>Fri, 11 Dec 2026 19:10:00</pubDate></item>
    <item><title>Untrusted link</title><link>https://www.rbi.org.in@example.com/release</link>
    <pubDate>Fri, 11 Dec 2026 19:10:00</pubDate></item>
    </channel></rss>"""
    articles = parse_rbi_releases(feed, datetime(2026, 12, 12, 1, tzinfo=UTC))
    assert len(articles) == 1
    assert articles[0]["url"] == "https://www.rbi.org.in/release"
    assert articles[0]["publisher"] == "Reserve Bank of India"


def test_public_news_uses_dated_archive_on_provider_failure(monkeypatch):
    from quantengine import live_dashboard

    def unavailable():
        raise httpx.ConnectError("RBI test fixture unavailable")

    monkeypatch.setattr(live_dashboard, "rbi_releases", unavailable)
    result = live_dashboard.public_news(-1)
    assert result["archived"] and result["refresh_failed"]
    assert "saved_at" not in result
    assert result["items"]
    assert all(row["url"].startswith("https://www.rbi.org.in/") and row["as_of"] for row in result["items"])


def test_oauth_signup_keeps_existing_password_login_and_blocks_password_registration(app, monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    from quantengine import oauth

    with TestClient(app, headers=HEADERS, follow_redirects=False) as client:
        register(client, "existing-password")
        client.post("/auth/logout")
        monkeypatch.setenv("QUANTENGINE_OAUTH_ONLY_SIGNUP", "1")
        monkeypatch.setenv("QUANTENGINE_GITHUB_CLIENT_ID", "fixture-client")
        monkeypatch.setenv("QUANTENGINE_GITHUB_CLIENT_SECRET", "fixture-secret")
        monkeypatch.setenv("QUANTENGINE_PUBLIC_ORIGIN", "http://localhost:3000")
        monkeypatch.delenv("QUANTENGINE_RESEND_API_KEY", raising=False)
        options = client.get("/auth/integrations").json()
        assert options["oauth_only_signup"] and options["github"] and not options["password_reset"]
        new_password = {"email": "pass@example.com", "password": PASSWORD, "name": "Pass", "accepted_terms": True}
        assert client.post("/auth/register", json=new_password).status_code == 403
        assert (
            client.post("/auth/password/request", json={"email": "existing-password@example.com"}).status_code
            == 503
        )
        credentials = {"email": "existing-password@example.com", "password": PASSWORD}
        assert client.post("/auth/login", json=credentials).status_code == 200
        assert client.post("/auth/logout").status_code == 204

        def complete(accepted=True):
            path = "/auth/oauth/github/start" + ("?accepted_terms=true" if accepted else "")
            response = client.get(path)
            state = parse_qs(urlsplit(response.headers["location"]).query)["state"][0]
            cookie = client.cookies.get("qe_oauth_github")
            return client.get(
                f"/auth/oauth/github/callback?code=fixture&state={state}",
                headers={"Cookie": f"qe_oauth_github={cookie}"},
            )

        monkeypatch.setattr(oauth, "verified_identity", lambda *_: ("existing", credentials["email"], "Existing"))
        assert complete().headers["location"] == "/login?oauth_error=existing"
        assert client.get("/paper").status_code == 401

        monkeypatch.setattr(oauth, "verified_identity", lambda *_: ("new", "provider@example.com", "Provider"))
        assert complete(accepted=False).headers["location"] == "/login?oauth_error=register"
        assert complete().headers["location"] == "/terminal/beginner"
        profile = client.get("/auth/me").json()
        assert profile["email"] == "provider@example.com" and not profile["password_enabled"]
        assert client.get("/paper").status_code == 200
        assert client.post("/auth/logout").status_code == 204
        assert client.get("/paper").status_code == 401
        assert complete(accepted=False).headers["location"] == "/terminal/beginner"
        assert client.get("/auth/me").json()["workspace_id"] == profile["workspace_id"]


def test_oauth_only_production_requires_provider_credentials(monkeypatch):
    from types import SimpleNamespace

    database = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    origin = "https://workspace.example.com"
    for key, value in {
        "DEPLOYMENT": "production",
        "OAUTH_ONLY_SIGNUP": "1",
        "PUBLIC_ORIGIN": origin,
        "ORIGINS": origin,
        "SECURE_COOKIE": "1",
        "PROXY_SECRET": "test-proxy-secret-that-is-at-least-32-characters",
    }.items():
        monkeypatch.setenv(f"QUANTENGINE_{key}", value)
    for key in ("RESTRICTED_DEMO", "GOOGLE_CLIENT_ID", "GITHUB_CLIENT_ID", "RESEND_API_KEY"):
        monkeypatch.delenv(f"QUANTENGINE_{key}", raising=False)
    with pytest.raises(RuntimeError, match="requires a configured OAuth client"):
        create_app(database)
    monkeypatch.setenv("QUANTENGINE_GITHUB_CLIENT_ID", "fixture-client")
    monkeypatch.setenv("QUANTENGINE_GITHUB_CLIENT_SECRET", "fixture-secret")
    assert create_app(database).state.engine is database
    monkeypatch.delenv("QUANTENGINE_OAUTH_ONLY_SIGNUP")
    with pytest.raises(RuntimeError, match="Production email requires"):
        create_app(database)

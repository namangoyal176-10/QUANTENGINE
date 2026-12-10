from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from quantengine.db import Base, make_engine
from quantengine.main import create_app

HEADERS = {"X-Quantengine-Request": "1"}
PASSWORD = "Correct-ocean-14281!"


@pytest.fixture
def app(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    yield create_app(engine)
    engine.dispose()


def register(client, name):
    response = client.post("/auth/register", json={"email": f"{name}@example.com", "password": PASSWORD})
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
        assert a.get("/paper").json()["cash"] == "25000.00"
        assert (
            a.request("DELETE", "/auth/me", json={"email": "first@example.com", "password": PASSWORD}).status_code
            == 204
        )
        assert a.get("/paper").status_code == 401


def test_paper_orders_reconcile_and_duplicate_is_atomic(app):
    with TestClient(app, headers=HEADERS) as trader, TestClient(app, headers=HEADERS) as other:
        assert trader.post("/auth/demo").status_code == 200
        assert other.post("/auth/demo").status_code == 200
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
        a.post("/auth/demo")
        b.post("/auth/demo")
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
        assert client.post("/auth/demo", headers={"Origin": "https://unrelated.example"}).status_code == 403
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
        result = client.get("/scanner?sector=Technology&order_by=symbol").json()
        assert [item["symbol"] for item in result["candidates"]] == ["INFY", "TCS"]
        assert all(item["reasons"] and item["data"]["kind"] == "synthetic" for item in result["candidates"])
        high_volume = client.get("/scanner?condition=unusual-volume").json()
        assert all(item["relative_volume"] >= 1.5 for item in high_volume["candidates"])

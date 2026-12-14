from datetime import date
from unittest.mock import MagicMock

import pytest
from quantengine.shadow_metrics import summarize

from scripts import catboost_shadow_worker as local
from scripts import cloud_shadow_worker as cloud


def test_prospective_metrics_keep_holds_and_actionable_predictions_separate():
    common = {"target": "2026-12-14", "model": "frozen", "n": 1, "accepted": 1, "confidence": 0.85}
    metrics = summarize(
        [
            {**common, "predicted": 1, "observed": 1, "baseline": 0, "pnl": 0},
            {**common, "predicted": 2, "observed": 0, "baseline": 0, "pnl": -12.5},
            {**common, "predicted": 0, "observed": 0, "baseline": 1, "pnl": 0, "accepted": 0, "confidence": 0.51},
        ]
    )
    assert metrics["overall"]["n"] == 3 and metrics["overall"]["incorrect"] == 1
    assert metrics["hold"]["accuracy"] == 1 and metrics["actionable"]["accuracy"] == 0
    assert metrics["coverage"] == pytest.approx(2 / 3)
    assert metrics["accepted"]["baseline"] == 0.5
    assert metrics["history"][0]["version"] == "frozen" and metrics["net_paper_inr"] == -12.5
    assert metrics["curve"][-1]["accuracy"] is None


def test_worker_suppresses_overlap_and_preserves_a_failed_heartbeat(tmp_path, monkeypatch):
    connection = MagicMock()
    connection.execute.return_value.fetchone.return_value = (False,)
    archive = MagicMock()
    assert cloud.cycle(connection, archive, tmp_path, "", "", "") == {"status": "busy"}
    archive.restore.assert_not_called()
    connection.execute.return_value.fetchone.return_value = (True,)

    def fail(*args, **kwargs):
        raise LookupError("private request details")

    monkeypatch.setattr(cloud, "run", fail)
    with pytest.raises(LookupError):
        cloud.cycle(connection, archive, tmp_path, "", "", "")
    assert any(
        "INSERT INTO runs" in call.args[0] and call.args[-1][0].obj == {"reason": "LookupError"}
        for call in connection.execute.call_args_list
    )
    assert "pg_advisory_unlock" in connection.execute.call_args.args[0]


def test_cloud_archive_retains_an_existing_market_update(tmp_path):
    client = MagicMock()
    client.get_paginator.return_value.paginate.return_value = [
        {"Contents": [{"Key": "qe/updates/2026-12-14.json"}]}
    ]
    for name in ("2026-12-14.json", "2026-12-15.json"):
        (tmp_path / name).write_text("{}")
    cloud.PrivateArchive(client, "private", "qe").sync_market(tmp_path)
    client.put_object.assert_called_once_with(
        Bucket="private",
        Key="qe/updates/2026-12-15.json",
        Body=b"{}",
        IfNoneMatch="*",
        ServerSideEncryption="AES256",
    )


def test_closed_session_fallback_requires_verified_close_and_dated_benchmark(monkeypatch):
    day = date(2026, 12, 14)
    monkeypatch.setattr(local.upstox, "market_timings", lambda d: [])
    monkeypatch.setattr(local.upstox, "market_holidays", list)
    monkeypatch.setattr(local.time, "sleep", lambda n: None)
    monkeypatch.setattr(
        local.live_market,
        "schedule",
        lambda *args: {
            "NSE": {"slots": [{"closes": "2000-01-01T10:00:00+00:00"}]},
            "BSE": {"slots": []},
        },
    )
    calls = []

    def get(path, token):
        calls.append(path)
        return {"candles": [[f"{day}T00:00:00+05:30", 100, 102, 99, 101, 1000]]}

    monkeypatch.setattr(local.upstox, "_data", get)
    data = local.collect_closed_today(
        {
            "NIFTY50": {"key": "NSE_INDEX|Nifty 50", "sector": None},
            "SENSEX": {"key": "BSE_INDEX|SENSEX", "sector": None},
        },
        "fixture",
        day,
    )
    assert len(calls) == 1 and "intraday" in calls[0]
    assert data["series"]["NIFTY50"]["rows"][0]["date"] == str(day)
    assert not data["series"]["SENSEX"]["rows"]


def test_journal_bulk_writes_are_parameterized_and_bounded():
    connection = MagicMock()
    rows = [(f"symbol-{i}", i) for i in range(257)]
    cloud.Journal(connection).executemany("INSERT INTO fixture VALUES(?,?)", iter(rows))
    first, last = connection.execute.call_args_list
    assert first.args[0].count("(%s,%s)") == 256
    assert len(first.args[1]) == 512 and first.kwargs == {"prepare": False}
    assert last.args[1] == rows[-1]

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from scripts.catboost_replication import date_bootstrap, frozen_rules, threshold_row
from scripts.catboost_shadow_worker import calculate_trade, connect, issue, monitor, settle


def test_matched_baseline_and_hold_are_measured_on_same_rows():
    dates = np.array(["2020-01-01", "2020-01-02", "2020-01-03"])
    actual = np.array([1, 2, 0])
    prediction = np.array([[0.1, 0.85, 0.05], [0.05, 0.90, 0.05], [0.4, 0.35, 0.25]])
    result = threshold_row(0.8, actual, prediction, np.ones(3, bool), dates, {"persistent": prediction})
    assert result["n"] == 2 and result["predicted"] == [0, 2, 0]
    assert result["baselines"]["persistent"]["correct"] == 1
    assert result["baselines"]["persistent"]["difference_interval"]["low"] == 0


def test_sparse_high_accuracy_does_not_qualify():
    row = {
        "threshold": 0.8,
        "n": 2,
        "coverage": 0.01,
        "accuracy": 1.0,
        "interval": {"days": 2, "low": 0.9},
        "baselines": {"prior": {"accuracy": 0.4}},
    }
    assert frozen_rules([row])["eligible"] is False
    assert date_bootstrap(np.array([]), np.array([]), np.array([])) is None


def test_prospective_issue_is_immutable_and_hold_has_no_fill(tmp_path):
    issued = datetime(2026, 12, 13, 19, tzinfo=UTC)
    cutoff = issued + timedelta(hours=8)
    source, target = "2026-12-11", "2026-12-14"
    bars = {
        "series": {
            "NIFTY50": {"sector": None, "rows": [{"date": target}]},
            "ABC": {"sector": "Sector", "rows": [{"date": target, "close": 100}]},
        }
    }
    with connect(tmp_path / "journal.sqlite3") as engine:
        with pytest.raises(ValueError):
            issue(engine, source, target, cutoff, cutoff, "model", 0.8, [])
        assert issue(engine, source, target, issued, cutoff, "model", 0.8, [("ABC", 100, 20000, 1, 0.9, 1, 1, 0)])
        assert not issue(engine, source, target, issued, cutoff, "other", 0.7, [])
        settle(engine, bars, target, cutoff + timedelta(hours=8))
        settle(engine, bars, target, cutoff + timedelta(hours=9))
        report = monitor(engine)
        assert report["resolve_count"] == 1 and report["correct"] == 1
        assert report["matured_logged_sessions"] == 1
        assert report["paper_fills"] == 0
        assert not report["enough_evidence_to_review"]


def test_paper_trade_includes_costs_and_volume_limit():
    assert calculate_trade({"open": 100, "close": 100, "low": 99}, 99) == (0.0, False)
    pnl, filled = calculate_trade({"open": 100, "close": 100, "low": 99}, 1000)
    assert filled and pnl < 0

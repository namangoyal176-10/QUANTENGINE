from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from engines.targeted_research import coverage_study, select_gate
from scripts import candidate_retrain_worker
from scripts.run_targeted_research import top_signals, tune


def test_research_tuning_rejects_any_reserved_candle():
    with pytest.raises(ValueError, match="pre-holdout"):
        tune({"end": "2014-12-31", "series": {"NIFTY50": {"rows": [{"date": "2015-01-01"}]}}}, "fixture")


def test_coverage_reports_mutually_exclusive_abstention_reasons():
    probabilities = np.array([[0.40, 0.36, 0.24], [0.10, 0.20, 0.70], [0.13, 0.13, 0.74], [0.34, 0.33, 0.33]])
    outcome = np.array([0, 2, 2, 1])
    benchmark = np.array([1, 1, 1, 1])
    rows = coverage_study(outcome, probabilities, np.array([True, True, False, True]), benchmark)
    check = next(row for row in rows if row["threshold"] == 0.38 and row["margin"] == 0.08)
    assert check["coverage"] == 0.25
    assert [check[k] for k in ("quality_veto", "confidence_veto", "margin_veto")] == [1, 1, 1]
    assert check["accuracy"] == 1
    assert check["baseline"] == 0
    assert select_gate(rows)["supported"]


def test_paper_ranking_caps_buys_without_turning_hold_into_a_trade():
    from types import SimpleNamespace

    rows = pd.DataFrame({"date": ["2015-01-01"] * 6, "symbol": list("ABCDEF")})
    scores = np.array([2.0, 4.0, 2.0, 5.0, 4.0, 3.0])
    actions = np.array([2, 2, 2, 1, 2, -1])
    assert set(top_signals(SimpleNamespace(rows=rows), actions, scores)) == {"A", "B", "E"}


def test_monthly_retraining_records_once_and_checks_model_state(tmp_path, monkeypatch):
    snapshot = tmp_path / "data.json"
    snapshot.write_text('{"end":"2014-12-31"}')
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}")
    registry = tmp_path / "registry"
    calls = []

    def train(*args, **kwargs):
        from types import SimpleNamespace

        calls.append((args, kwargs))
        version = Path(args[0][-3]) / "version-test"
        version.mkdir()
        (version / "metadata.json").write_text('{"version":"version-test","state":"research-only","models":{}}')
        return SimpleNamespace(stdout="Saved research-only candidate version version-test")

    monkeypatch.setattr(candidate_retrain_worker.subprocess, "run", train)
    assert "version-test" in candidate_retrain_worker.run_month(snapshot, manifest, registry, date(2014, 12, 31))
    assert "already trained" in candidate_retrain_worker.run_month(
        snapshot, manifest, registry, date(2014, 12, 31)
    )
    assert "unavailable" in candidate_retrain_worker.run_month(snapshot, manifest, registry, date(2015, 1, 31))
    assert len(calls) == 1

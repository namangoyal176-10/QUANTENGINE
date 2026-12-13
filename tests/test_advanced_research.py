import json

import numpy as np
import pytest

from engines.advanced_candidates import adaptive_weights, ensemble
from engines.advanced_decisions import confidence_table, research_actions
from engines.research_registry import RELEASE_GATES, observe_drift, promote, record_challenger, rollback


def test_higher_confidence_counts_coverage_without_claiming_overall_accuracy():
    proba = np.array([[0.91, 0.05, 0.04], [0.10, 0.71, 0.19], [0.20, 0.20, 0.60], [0.1, 0.2, 0.7]])
    eligible = np.array([True, True, False, True])
    actual = np.array([0, 0, 2, 0])
    actions = research_actions(proba, eligible, validated=True)
    assert actions.tolist() == ["STRONG SELL", "HOLD", "NO TRADE", "BUY"]
    assert set(research_actions(proba, eligible)) == {"NO TRADE"}
    assert confidence_table(proba, actual, eligible)[-1] == {
        "threshold": 0.9,
        "n": 1,
        "correct": 1,
        "wrong": 0,
        "coverage": 0.25,
        "accuracy": 1.0,
    }


def test_adaptive_stacking_is_a_probability_mixture():
    forecasts = np.array([[[0.1, 0.1, 0.8], [0.2, 0.3, 0.5]], [[0.2, 0.2, 0.6], [0.5, 0.3, 0.2]]])
    regimes = np.array([0, 1])
    weights = adaptive_weights(np.array([2, 0]), forecasts, regimes)
    np.testing.assert_allclose(ensemble(forecasts, regimes, weights, adaptive=True).sum(axis=1), 1)
    assert weights["regimes"] == {}


def test_registry_keeps_rejected_candidates_private_and_rolls_back_metadata(tmp_path):
    _, denied = record_challenger(tmp_path, {"gates": {"test_suite": True}})
    with pytest.raises(ValueError, match="release evidence"):
        promote(tmp_path, denied)
    gates = dict.fromkeys(RELEASE_GATES, True)
    _, first = record_challenger(tmp_path, {"gates": gates, "version": 1})
    _, second = record_challenger(tmp_path, {"gates": gates, "version": 2})
    assert promote(tmp_path, first) == first
    assert promote(tmp_path, second) == second
    assert rollback(tmp_path) == first
    assert json.loads((tmp_path / "registry.json").read_text())["champion"] == first
    assert (tmp_path / "registry.json").stat().st_mode & 0o777 == 0o600


def test_two_matured_drift_alerts_roll_back_without_counting_duplicate_windows(tmp_path):
    gates = dict.fromkeys(RELEASE_GATES, True)
    _, before = record_challenger(tmp_path, {"gates": gates, "version": "before"})
    _, after = record_challenger(tmp_path, {"gates": gates, "version": "after"})
    promote(tmp_path, before)
    promote(tmp_path, after)
    assert observe_drift(tmp_path, after, "2026-01-01", 100, True) == after
    assert observe_drift(tmp_path, after, "2026-01-01", 100, True) == after
    assert observe_drift(tmp_path, after, "2026-02-01", 99, True) == after
    assert observe_drift(tmp_path, after, "2026-02-01", 100, True) == before
    with pytest.raises(ValueError):
        promote(tmp_path, after)

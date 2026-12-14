from types import SimpleNamespace

import numpy as np
import pytest

from engines import prediction, walk_forward


def test_fit_and_calibration_never_read_labels_at_the_test_boundary():
    fitted = []

    class Estimator:
        def fit(self, values, labels):
            fitted.append((values[:, 0].tolist(), labels.tolist()))
            return self

    values = np.repeat(np.arange(150)[:, None], 3, axis=1)
    labels = np.arange(150) % 3

    def scores(model, batch):
        fitted.append(batch[:, 0].tolist())
        return batch

    result = prediction.fit_calibrated(values, labels, 5, 70, 120, Estimator, scores)
    assert result is not None
    assert fitted[0][0] == list(range(64))
    assert fitted[1] == list(range(70, 114))
    assert fitted[0][0][-1] + 5 < 70
    assert fitted[1][-1] + 5 < 120


def test_virtual_policy_enters_next_open_with_costs_and_no_overlap():
    rows = [
        SimpleNamespace(date=f"2026-01-0{i + 1}", open=price, close=close, volume=10_000)
        for i, (price, close) in enumerate(((10, 10), (100, 90), (90, 110), (120, 120), (120, 125)))
    ]
    curve, profits = walk_forward.trades(rows, {0, 1, 3}, horizon=2, start=0, end=4)
    shares = 100
    expected = shares * (110 * (1 - 0.0005) * (1 - 0.001) - 100 * (1 + 0.0005) * (1 + 0.001))
    assert profits == pytest.approx([expected])
    result = walk_forward.summarize_portfolio([(curve, profits)], list(curve))
    assert result["win_rate"] == 1
    assert result["net_return"] == pytest.approx(expected / 100_000)
    assert result["max_drawdown"] > 0.01


def test_abstentions_are_not_hold_predictions():
    actual = np.array([1, 2, 0])
    probabilities = np.array([[0.25, 0.50, 0.25], [0.1, 0.2, 0.7], [0.8, 0.1, 0.1]])
    summary = walk_forward.summarize_predictions(actual, probabilities, np.full((3, 3), 1 / 3), actual.copy())
    assert summary["correct"] == 3
    assert summary["withheld"] == 1
    assert summary["retained_correct"] == 2
    assert summary["per_class"]["sideways"]["precision"] == 1
    assert summary["ece"] == pytest.approx(1 / 3)

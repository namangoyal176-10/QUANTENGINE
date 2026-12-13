import numpy as np
import pandas as pd
import pytest

from engines.prediction_research import NO_TRADE, decisions, paired_interval, partition, promotion_checks
from engines.research_features import HORIZONS, build_panel, feature_columns
from engines.research_trading import portfolio, transaction_charge
from scripts.run_prediction_research import tune


def history(count=395):
    index = pd.bdate_range("2019-01-01", periods=count).strftime("%Y-%m-%d").tolist()
    rows = [
        {
            "date": day,
            "open": 100 + i / 10,
            "high": 101 + i / 10,
            "low": 99 + i / 10,
            "close": 100 + i / 10,
            "volume": 50000,
        }
        for i, day in enumerate(index)
    ]
    return index, rows


def snapshot(rows):
    return {
        "series": {
            "NIFTY50": {"status": "OK", "sector": None, "rows": rows},
            "TEST": {"status": "OK", "sector": "Example", "rows": rows},
        },
    }


def test_appending_or_changing_future_candles_does_not_change_prior_features():
    dates, rows = history()
    end = dates[300]
    short, *_ = build_panel(snapshot(rows[:301]), {}, "2019-12-31")
    changed = [
        {**row, **{name: row[name] * 7 for name in ("open", "close", "high", "low")}} if row["date"] > end else row
        for row in rows
    ]
    long, *_ = build_panel(snapshot(changed), {}, "2019-12-31")
    columns = feature_columns(short)
    pd.testing.assert_frame_equal(short[columns], long.loc[long["date"].le(end), columns])
    assert long.loc[long["date"].eq(end), "target_5"].item() > 5


def test_partition_purges_every_fit_and_calibration_boundary():
    dates, rows = history()
    panel, *_ = build_panel(snapshot(rows), {}, "2019-12-31")
    for horizon in HORIZONS:
        split = partition(panel, horizon, "legacy", dates[320], dates[380], final=True)
        maturity = f"maturity_{horizon}"
        assert split.fit.rows[maturity].max() < split.calibration.rows["date"].min()
        assert split.calibration.rows[maturity].max() < dates[320]
        assert split.test.rows["date"].max() == dates[380 - horizon]
        assert split.fit.known.all() and split.calibration.known.all()


def test_no_trade_is_distinct_from_hold_and_rejects_weak_or_invalid_evidence():
    probability = np.array([[0.21, 0.62, 0.17], [0.45, 0.46, 0.09], [0.05, 0.1, 0.85]])
    assert decisions(probability, np.array([True, True, False]), 0.45, 0.08).tolist() == [1, NO_TRADE, NO_TRADE]


def test_test_period_refused_during_tuning():
    with pytest.raises(ValueError, match="reserved final"):
        tune({"end": "2024-07-01", "series": {}})


def test_bootstrap_keeps_stock_signals_clustered_by_session():
    dates = np.repeat(np.arange(50), 4)
    model = np.tile([1, 0, 0, 0], 50)
    baseline = np.tile([1, 1, 0, 0], 50)
    assert paired_interval(dates, model, baseline) == [-0.25, -0.25]


def test_costed_simulation_enters_next_session_and_marks_drawdown():
    candles = pd.DataFrame(
        {"open": [10, 100, 90, 120], "close": [10, 90, 110, 120], "volume": [10000] * 4},
        index=["2025-01-01", "2025-01-02", "2025-01-03", "2025-01-04"],
    )
    result = portfolio({"TEST": candles}, {"TEST": {"2025-01-01", "2025-01-02"}}, "2025-01-01", "2025-01-04", 2)
    entry, exit = 100 * 100 * 1.001, 100 * 110 * 0.999
    pnl = exit - transaction_charge(exit, False, False) - entry - transaction_charge(entry, True, False)
    assert result["trades"] == 1
    assert result["net_return"] == pytest.approx(pnl / 100000)
    assert result["max_drawdown"] > 0.01
    assert transaction_charge(25000, False, True) < transaction_charge(25000, False, False)


def test_promotion_requires_probability_and_trading_improvement():
    baseline = {"accuracy": 0.39, "log_loss": 1.1, "brier": 0.66}
    candidate = {"accuracy": 0.40, "log_loss": 1.2, "brier": 0.65, "coverage": 0.12}
    checks = promotion_checks(
        candidate, {"baseline": baseline}, [0.001, 0.02], {"net_return": 0.01}, {"net_return": -0.01}, True
    )
    assert not checks["beats_all_baselines_on_log_loss"]
    assert not checks["positive_cost_and_stress_returns"]
    assert checks["supported_abstention_and_coverage"]


def test_provider_recovery_preserves_frozen_prefix_and_exposes_bad_bars(monkeypatch):
    from scripts.recover_research_history import recover

    past = {"date": "2024-06-28", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 100}
    first = {"status": "OK", "sector": "Example", "rows": [past]}
    development = {"end": "2024-06-28", "series": {"TEST": first}}
    final = {
        "end": "2025-06-30",
        "series": {"NIFTY50": {"rows": [{"date": "2024-07-01"}]}, "TEST": {"status": "Unavailable"}},
    }
    master = {"TEST": {"instrument_key": "NSE_EQ|TEST"}}
    monkeypatch.setattr(
        "engines.upstox._data",
        lambda *_: {
            "candles": [
                ["2024-07-01T00:00:00+05:30", 10, 11, 9, 10, 100],
                ["2024-07-02T00:00:00+05:30", 10, 9, 8, 10, 100],
            ]
        },
    )
    repaired = recover(development, final, master, "fixture")["series"]["TEST"]
    assert repaired["rows"][0] == past
    assert repaired["rows"][1]["date"] == "2024-07-01"
    assert repaired["invalid_bars_in_recovery"] == 1
    assert development["series"]["TEST"]["rows"] == [past]


def test_research_artifact_and_scoring_receipt_are_exclusive(tmp_path):
    from scripts.research_prediction_data import write_private

    destination = tmp_path / "receipt.json"
    write_private(destination, {"proof": "first"})
    with pytest.raises(FileExistsError):
        write_private(destination, {"proof": "second"})
    assert destination.stat().st_mode & 0o777 == 0o600
    assert destination.read_text() == '{"proof": "first"}'

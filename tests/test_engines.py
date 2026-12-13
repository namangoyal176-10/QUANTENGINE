from dataclasses import replace
from datetime import date, timedelta

import pytest

from engines.backtesting import BacktestConfig, compare, exit_price, run
from engines.execution import ExchangeCommand, match
from engines.indicators import ema, rsi, sma, technical
from engines.market_data import Candle, demo_candles, historical
from engines.prediction import evaluate
from engines.risk import portfolio


def test_indicators_and_causal_resistance():
    assert sma([1, 2, 3], 2) == 2.5
    assert ema([1, 2, 3], 2) == 2.5
    assert rsi(list(range(15))) == 100
    assert rsi([5] * 15) == 50
    assert rsi([1, 2]) is None
    rows = demo_candles("RELIANCE")[:100]
    values = technical(rows)
    assert values["support"] == min(row.low for row in rows[-21:-1])
    assert values["resistance"] == max(row.high for row in rows[-21:-1])


def test_simulation_exit_order_and_gap():
    row = Candle("2024-01-02", 100, 120, 80, 100, 1000)
    assert exit_price(row, 90, 110, False) == (90, "stop")
    assert exit_price(replace(row, open=82), 90, 110, False) == (82, "stop gap")
    assert exit_price(replace(row, open=115), 90, 110, False) == (110, "target gap")


def test_backtest_causality_and_comparison():
    rows = demo_candles("RELIANCE")
    altered_future = rows[:300] + tuple(replace(candle, close=candle.close * 3) for candle in rows[300:])
    config = BacktestConfig()
    assert run(rows, "breakout", config, end=300) == run(altered_future, "breakout", config, end=300)
    result = compare(rows[:420], ["breakout", "ema", "reversion"], config, "synthetic")
    assert result["outcome"] == "NO VALIDATED STRATEGY"
    for item in result["reports"]:
        assert item["development"]["equity"][-1]["date"] < item["holdout"]["equity"][0]["date"]
        assert all(fill["entry_date"] <= fill["exit_date"] for fill in item["holdout"]["trades"])


def test_historical_csv_checks_duplicates(tmp_path, monkeypatch):
    monkeypatch.setenv("QUANTENGINE_HISTORICAL_DIR", str(tmp_path))
    monkeypatch.setenv("QUANTENGINE_HISTORICAL_SOURCE", "test source")
    p = tmp_path / "TCS.csv"
    p.write_text("date,open,high,low,close,volume\n2024-01-02,100,102,98,101,123\n2024-01-03,101,104,99,103,135\n")
    rows, source, version = historical("TCS")
    assert len(rows) == 2 and source == "test source" and version
    p.write_text(p.read_text() + "2024-01-03,103,104,99,103,135\n")
    with pytest.raises(LookupError):
        historical("TCS")


def test_baseline_withholds_synthetic_forecasts_and_produces_holdout_scores():
    rows = demo_candles("INFY")
    result = evaluate(rows, 5, "fixture", "synthetic")
    assert result["probabilities"] is None
    assert result["validation"]["holdout_start"] < rows[-1].date
    assert result["validation"]["samples"] > 100
    assert result["validation"]["log_loss"] > 0
    assert 0 < result["validation"]["brier"] < 2
    assert result["validation"]["reliability"]


def test_exchange_price_time_partial_cancel_and_duplicate():
    commands = [
        {"command": "limit", "id": "expensive", "side": "sell", "quantity": 10, "ticks": 1001},
        {"command": "limit", "id": "first", "side": "sell", "quantity": 8, "ticks": 1000},
        {"command": "limit", "id": "second", "side": "sell", "quantity": 8, "ticks": 1000},
        {"command": "market", "id": "buyer", "side": "buy", "quantity": 10},
        {"command": "cancel", "id": "second"},
        {"command": "market", "id": "buyer", "side": "buy", "quantity": 1},
    ]
    result = match([ExchangeCommand.model_validate(command) for command in commands])
    fills = [(event["maker"], event["quantity"]) for event in result["events"] if event["type"] == "fill"]
    assert fills == [("first", 8), ("second", 2)]
    assert result["asks"] == [{"id": "expensive", "quantity": 10, "ticks": 1001}]
    assert result["bids"] == []
    assert result["events"][-1]["reason"] == "Duplicate order ID"
    assert any(event["type"] == "cancelled" and event["quantity"] == 6 for event in result["events"])


def test_portfolio_stress_and_bootstrap_reproducibility():
    args = ({"INFY": 1500, "TCS": 3500}, 10000, 5000)
    result = portfolio(*args)
    assert result == portfolio(*args)
    assert result["sectors"] == {"Technology": 0.5}
    assert result["stress"]["Equities down 10%"] == -0.05
    assert result["bootstrap"]["p05"] < result["bootstrap"]["p95"]
    assert -1 <= result["correlations"][0]["value"] <= 1


def test_advanced_indicators_have_independent_constant_and_trending_references():
    rows = tuple(
        Candle((date(2024, 1, 1) + timedelta(days=i)).isoformat(), 100, 100, 100, 100, 1) for i in range(1, 42)
    )
    neutral = technical(rows, extended=True)
    assert neutral["adx14"] == 0
    assert neutral["stochastic_k"] is None
    assert neutral["macd_signal"] == neutral["macd_histogram"] == 0
    up = tuple(replace(row, open=101 + i, close=101 + i, high=101 + i, low=100 + i) for i, row in enumerate(rows))
    bullish = technical(up, extended=True)
    assert bullish["adx14"] == bullish["stochastic_k"] == bullish["stochastic_d"] == 100


def test_entry_size_uses_previous_completed_volume(monkeypatch):
    monkeypatch.setattr("engines.backtesting.signal", lambda *_: True)
    rows = demo_candles("INFY")[:35]
    rows = (*rows[:32], replace(rows[32], volume=100), replace(rows[33], volume=0), rows[34])
    report = run(rows, "ema", BacktestConfig(max_hold=1, stop_pct=20, target_pct=50))
    assert len(report["trades"]) == 1
    assert report["trades"][0]["shares"] == 1
    assert report["trades"][0]["entry_date"] == rows[33].date


def test_paper_bracket_open_gap_and_ambiguous_bar():
    from quantengine.paper import trigger

    order = {"side": "sell", "stop": "95", "limit": "110"}
    assert trigger(order, Candle("2025-01-01", 90, 115, 89, 105, 3000)) == 9000
    assert trigger(order, Candle("2025-01-02", 112, 115, 94, 101, 3000)) == 11200
    assert trigger(order, Candle("2025-01-03", 102, 115, 94, 101, 3000)) == 9500


def test_aggregate_derives_week_and_month_ohlcv_without_changing_daily():
    from engines.market_data import aggregate

    rows = (
        Candle("2025-01-02", 100, 105, 99, 103, 5),
        Candle("2025-01-03", 103, 109, 102, 108, 7),
        Candle("2025-01-06", 108, 111, 107, 110, 10),
    )
    assert aggregate(rows, "daily") == rows
    assert aggregate(rows, "weekly")[0] == Candle("2024-12-30", 100, 109, 99, 108, 12)
    assert aggregate(rows, "monthly") == (Candle("2025-01-01", 100, 111, 99, 110, 22),)


def test_feature_rows_are_unchanged_by_future_equity_or_benchmark_values():
    import numpy as np

    from engines.prediction import WARMUP, feature_matrix

    equity = demo_candles("RELIANCE")[:110]
    benchmark = demo_candles("NIFTY50")[:110]
    full, _ = feature_matrix(equity, benchmark, benchmark)
    changed = (*benchmark[:85], *(replace(row, close=row.close * 4) for row in benchmark[85:]))
    altered, _ = feature_matrix(equity, changed, changed)
    prefix, _ = feature_matrix(equity[:85], benchmark[:85], benchmark[:85])
    np.testing.assert_allclose(full[: 85 - WARMUP], altered[: 85 - WARMUP], equal_nan=True)
    np.testing.assert_allclose(prefix, full[: 85 - WARMUP], equal_nan=True)


def test_upstox_v3_daily_validates_time_and_ohlcv(monkeypatch):
    from engines import upstox

    monkeypatch.setenv("QUANTENGINE_UPSTOX_ACCESS_TOKEN", "unit-placeholder")
    day = date.today()
    end = day - timedelta(days=1)
    past = end - timedelta(days=1)
    calls = []

    def candles(path, _token):
        calls.append(path)
        return {
            "candles": [
                [f"{end}T00:00:00+05:30", 102, 106, 101, 104, 10, 0],
                [f"{past}T00:00:00+05:30", 100, 103, 99, 102, 9, 0],
            ]
        }

    monkeypatch.setattr(upstox, "_data", candles)
    rows, source, _ = upstox.history("AXISBANK", instrument_key="NSE_EQ|fixture", refresh=True)
    assert "/NSE_EQ%7Cfixture/days/1/" in calls[0]
    assert rows[0].date < rows[-1].date and rows[-1].close == 104
    assert source == "Upstox NSE daily candles"
    upstox._daily.cache_clear()


def test_forward_outcome_waits_for_maturity_and_detects_revised_anchor():
    from quantengine.forecasts import outcome

    rows = demo_candles("RELIANCE")[:7]
    payload = {
        "as_of": rows[2].date,
        "base_close": rows[2].close,
        "horizon": 3,
        "threshold": 0.01,
        "distribution": {"bearish": 0.2, "sideways": 0.3, "bullish": 0.5},
    }
    assert outcome(rows[:5], payload) is None
    assert outcome(rows, {**payload, "base_close": 1}) is None
    result = outcome(rows, payload)
    assert result["date"] == rows[5].date
    assert 0 <= result["brier"] <= 2 and result["log_loss"] > 0


def test_indicators_match_arithmetic_series_and_wilder_reference():
    from math import sqrt

    rows = tuple(
        Candle((date(2024, 1, 1) + timedelta(days=i)).isoformat(), 80 + i, 81 + i, 79 + i, 80 + i, 100)
        for i in range(42)
    )
    result = technical(rows, extended=True)
    assert result["sma20"] == 111.5
    assert result["ema12"] == pytest.approx(115.5)
    assert result["ema26"] == pytest.approx(108.5)
    assert result["macd_line"] == pytest.approx(7)
    assert result["macd_signal"] == pytest.approx(7)
    assert result["atr14"] == 2
    assert result["bollinger_upper"] == pytest.approx(111.5 + 2 * sqrt(35))
    assert result["bollinger_lower"] == pytest.approx(111.5 - 2 * sqrt(35))
    alternating = [100 + index // 2 + 2 * (index % 2) for index in range(15)]
    assert rsi(alternating) == pytest.approx(100 - 100 / 3)

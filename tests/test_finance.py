from decimal import Decimal as D

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from engines.financial_math import TradePlan, calculate

FIXTURE = {
    "entry": "500",
    "target": "530",
    "stop": "485",
    "capital": "100000",
    "risk_pct": "1",
    "per_share_cost": "2",
    "outcomes": [{"kind": "target", "probability": "0.55"}, {"kind": "stop", "probability": "0.45"}],
}


def plan(**changes):
    return TradePlan.model_validate({**FIXTURE, **changes})


def test_required_expectancy_regression():
    result = calculate(plan())
    for key, value in {
        "gross_reward_per_share": "30",
        "gross_risk_per_share": "15",
        "net_win_per_share": "28",
        "net_loss_per_share": "17",
        "expected_per_share": "7.75",
        "risk_budget": "1000",
        "quantity": "58",
        "gross_purchase": "29000",
        "potential_profit": "1624",
        "planned_loss": "986",
        "expectancy": "449.50",
    }.items():
        assert result[key] == D(value)
    assert float(result["reward_to_risk"]) == pytest.approx(1.6470588)
    assert float(result["break_even_probability"]) == pytest.approx(0.37777778)


@pytest.mark.parametrize(
    "changes",
    [
        {"stop": "-1"},
        {"target": "400"},
        {"entry": "0"},
        {"entry": None},
        {"outcomes": [{"kind": "target", "probability": "1.01"}]},
        {"outcomes": [{"kind": "stop", "probability": "0.8"}]},
        {"outcomes": [{"kind": "expiry", "probability": "1"}]},
        {"outcomes": [{"kind": "stop", "probability": "0.5"}, {"kind": "stop", "probability": "0.5"}]},
    ],
)
def test_invalid_inputs(changes):
    with pytest.raises(ValidationError):
        plan(**changes)


def test_gap_expiry_and_fixed_fee_are_included():
    result = calculate(
        plan(
            adverse_stop_cost="3",
            fixed_cost="5",
            outcomes=[
                {"kind": "target", "probability": "0.5"},
                {"kind": "stop", "probability": "0.3"},
                {"kind": "expiry", "probability": "0.2", "expiry_price": "493"},
            ],
        )
    )
    assert result["quantity"] == 49
    assert result["expected_per_share"] == D("6.2")
    assert result["expectancy"] == D("298.80")
    assert result["planned_loss"] == D(985)


def test_no_capital_or_evidence():
    result = calculate(plan(capital="100", fixed_cost="5", outcomes=[]))
    assert result["quantity"] == result["planned_loss"] == result["costs"] == 0
    assert result["remaining_cash"] == D(100)
    assert result["expectancy"] is None
    assert result["reward_to_risk"] is None


@given(
    investment=st.integers(0, 1_000_000),
    risk=st.integers(1, 100),
    exposure=st.integers(1, 100),
    cost=st.integers(0, 25),
    fixed=st.integers(0, 1000),
)
def test_sizing_honors_cash_loss_and_exposure(investment, risk, exposure, cost, fixed):
    result = calculate(
        plan(capital=investment, risk_pct=risk, exposure_pct=exposure, per_share_cost=cost, fixed_cost=fixed)
    )
    assert result["remaining_cash"] >= 0
    assert result["planned_loss"] <= result["risk_budget"]
    assert result["gross_purchase"] + result["costs"] <= D(investment) * exposure / 100

"""Long-only hypothetical plans with explicit execution assumptions."""

from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

D = Decimal
CENT = D("0.01")
Money = Decimal


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


class Outcome(BaseModel):
    kind: Literal["target", "stop", "expiry"]
    probability: Decimal = Field(ge=0, le=1, max_digits=10, decimal_places=8)
    expiry_price: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)

    @model_validator(mode="after")
    def check_expiry(self):
        if (self.expiry_price is not None) != (self.kind == "expiry"):
            raise ValueError("An expiry outcome requires its conditional exit price")
        return self


class TradePlan(BaseModel):
    entry: Money = Field(gt=0, max_digits=14, decimal_places=2)
    target: Money = Field(gt=0, max_digits=14, decimal_places=2)
    stop: Money = Field(gt=0, max_digits=14, decimal_places=2)
    capital: Money = Field(ge=0, max_digits=14, decimal_places=2)
    risk_pct: Decimal = Field(gt=0, le=100, max_digits=8, decimal_places=5)
    exposure_pct: Decimal = Field(default=D("100"), gt=0, le=100)
    per_share_cost: Money = Field(default=D("0"), ge=0, max_digits=12, decimal_places=2)
    fixed_cost: Money = Field(default=D("0"), ge=0, max_digits=12, decimal_places=2)
    adverse_stop_cost: Money = Field(default=D("0"), ge=0, max_digits=12, decimal_places=2)
    holding_sessions: Literal[1, 5, 20] = 5
    outcomes: list[Outcome] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def validate_plan(self):
        if not self.stop < self.entry < self.target:
            raise ValueError("Enter prices in ascending order: stop, entry, target")
        kinds = {outcome.kind for outcome in self.outcomes}
        total = sum(o.probability for o in self.outcomes)
        if self.outcomes and (len(kinds) != len(self.outcomes) or total != 1):
            raise ValueError("Use unique outcomes with probabilities that sum to one")
        return self


@dataclass(frozen=True)
class Metric:
    formula: str
    result: Decimal | int | None
    inputs: dict


def calculate(plan: TradePlan) -> dict:
    reward = plan.target - plan.entry
    risk = plan.entry - plan.stop
    win = reward - plan.per_share_cost
    loss = risk + plan.per_share_cost + plan.adverse_stop_cost
    budget = money((plan.capital * plan.risk_pct / 100).quantize(CENT, rounding=ROUND_DOWN))
    exposure = (plan.capital * plan.exposure_pct / 100).quantize(CENT, rounding=ROUND_DOWN)

    def capacity(limit: Decimal, per_share: Decimal) -> int:
        return max(0, int((limit - plan.fixed_cost) // per_share))

    affordable = capacity(plan.capital, plan.entry + plan.per_share_cost)
    quantity = min(affordable, capacity(exposure, plan.entry + plan.per_share_cost), capacity(budget, loss))
    fixed = plan.fixed_cost if quantity else D(0)
    gross = money(quantity * plan.entry)
    total_cost = money(quantity * plan.per_share_cost + fixed)
    profit = money(quantity * win - fixed)
    planned_loss = money(quantity * loss + fixed)
    net_ratio = profit / planned_loss if quantity else None
    breakeven = planned_loss / (profit + planned_loss) if profit > 0 else None
    values = {"target": win, "stop": -loss}
    expected = None
    per_share_ev = None
    components = []
    for outcome in plan.outcomes:
        conditional = (
            outcome.expiry_price - plan.entry - plan.per_share_cost
            if outcome.kind == "expiry"
            else values[outcome.kind]
        )
        components.append(
            {
                "outcome": outcome.kind,
                "probability": outcome.probability,
                "net_per_share": conditional,
                "weighted_per_share": outcome.probability * conditional,
            }
        )
    if components:
        per_share_ev = sum(row["weighted_per_share"] for row in components)
        expected = money(quantity * per_share_ev - fixed)
    audit = {
        "quantity": Metric(
            "min(affordable quantity, exposure quantity, risk quantity)",
            quantity,
            {
                "affordable": affordable,
                "exposure": capacity(exposure, plan.entry + plan.per_share_cost),
                "risk": capacity(budget, loss),
                "budget": budget,
                "fixed_cost": plan.fixed_cost,
                "loss_per_share": loss,
            },
        ),
        "costs": Metric(
            "shares × per-share round-trip cost + fixed cost",
            total_cost,
            {
                "quantity": quantity,
                "per_share": plan.per_share_cost,
                "fixed_cost": fixed,
            },
        ),
        "planned_loss": Metric(
            "shares × (entry − stop + adverse execution + per-share costs) + fixed costs",
            planned_loss,
            {"loss_per_share": loss, "quantity": quantity, "fixed_cost": fixed},
        ),
        "potential_profit": Metric(
            "shares × (target − entry − per-share costs) − fixed costs",
            profit,
            {"net_win_per_share": win, "quantity": quantity, "fixed_cost": fixed},
        ),
        "reward_to_risk": Metric(
            "potential net profit ÷ planned net loss",
            net_ratio,
            {
                "profit": profit,
                "loss": planned_loss,
            },
        ),
        "expectancy": Metric(
            "shares × Σ(probability × conditional net outcome per share) − fixed costs",
            expected,
            {"components": components, "quantity": quantity, "fixed_cost": fixed},
        ),
    }
    return {
        "gross_reward_per_share": reward,
        "gross_risk_per_share": risk,
        "net_win_per_share": win,
        "net_loss_per_share": loss,
        "expected_per_share": per_share_ev,
        "expectancy": expected,
        "reward_to_risk": net_ratio,
        "break_even_probability": breakeven,
        "risk_budget": budget,
        "affordable_quantity": affordable,
        "quantity": quantity,
        "gross_purchase": gross,
        "potential_profit": profit,
        "planned_loss": planned_loss,
        "costs": total_cost,
        "remaining_cash": money(plan.capital - gross - total_cost),
        "exposure": gross / plan.capital if plan.capital else None,
        "audit": audit,
        "calculation_version": "long-plan-v1",
        "rounding": "INR paise, half-up; budgets and shares round down",
        "probability_source": "user-supplied hypothetical assumptions" if components else None,
        "assumption": "A stop can fill at a worse price and realized losses can exceed planned losses.",
    }

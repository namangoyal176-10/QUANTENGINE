"""Cost-aware simulation for research-only long, cash-funded actions."""

from dataclasses import dataclass

import numpy as np

CAPITAL = 100_000
ALLOCATION = 0.25


def transaction_charge(notional, buy, intraday):
    """Reference retail cash-equity costs, rounded separately in broker contract notes."""
    brokerage = min(20.0, notional * 0.001) if intraday else 20.0
    stt = (0 if buy else 0.00025) if intraday else 0.001
    stamp = (0.00003 if intraday else 0.00015) if buy else 0
    exchange_and_regulatory = notional * 0.00005
    depository = 0 if buy or intraday else 20.0
    gst = 0.18 * (brokerage + exchange_and_regulatory + depository)
    return notional * (stt + stamp) + brokerage + exchange_and_regulatory + depository + gst


@dataclass
class Position:
    shares: int
    cost: float
    expiry: int
    last_price: float


def sleeve(bars, signals, horizon, slippage):
    cash = float(CAPITAL)
    equity = np.empty(len(bars))
    position = None
    profits = []
    delayed_exit = 0
    for index, row in enumerate(bars.itertuples()):
        if (
            position is None
            and index
            and bars.index[index - 1] in signals
            and index + horizon <= len(bars)
            and np.isfinite(row.open)
            and np.isfinite(bars.iloc[index - 1]["volume"])
        ):
            price = row.open * (1 + slippage)
            budget = cash * ALLOCATION
            shares = min(int(budget // price), int(bars.iloc[index - 1]["volume"] // 100))
            while shares and shares * price + transaction_charge(shares * price, True, horizon == 1) > budget:
                shares -= 1
            if shares:
                basis = shares * price + transaction_charge(shares * price, True, horizon == 1)
                cash -= basis
                position = Position(shares, basis, index + horizon - 1, row.open)
        if position and np.isfinite(row.close):
            position.last_price = row.close
            if index >= position.expiry:
                proceeds = position.shares * row.close * (1 - slippage)
                cash += proceeds - transaction_charge(proceeds, False, horizon == 1)
                profits.append(proceeds - transaction_charge(proceeds, False, horizon == 1) - position.cost)
                delayed_exit += index > position.expiry
                position = None
        equity[index] = cash + (position.shares * position.last_price if position else 0)
    return equity, profits, delayed_exit, bool(position)


def portfolio(stocks, signals, start, end, horizon, slippage=0.001):
    equity = None
    trades = []
    late = open_positions = 0
    for symbol, bars in stocks.items():
        curve, profits, delayed, open_position = sleeve(
            bars.loc[start:end], signals.get(symbol, set()), horizon, slippage
        )
        equity = curve if equity is None else equity + curve
        trades.extend(profits)
        late += delayed
        open_positions += open_position
    starting = len(stocks) * CAPITAL
    trail = np.r_[starting, equity]
    changes = trail[1:] / trail[:-1] - 1
    std = changes.std(ddof=1) if len(changes) > 1 else 0
    wins = sum(value > 0 for value in trades)
    return {
        "trades": len(trades),
        "wins": wins,
        "win_rate": wins / len(trades) if trades else None,
        "net_return": float(trail[-1] / starting - 1),
        "max_drawdown": float(np.max(1 - trail / np.maximum.accumulate(trail))),
        "sharpe": float(changes.mean() / std * np.sqrt(252)) if std else None,
        "late_exits": late,
        "unclosed_positions": open_positions,
    }

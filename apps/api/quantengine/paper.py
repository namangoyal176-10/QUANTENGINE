"""Cash-only paper execution under an account lock."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select

from engines.market_data import INSTRUMENTS, demo_candles
from quantengine.auth import current, rate_limit, timestamp
from quantengine.db import Fill, PaperCursor, PaperIntent, Position, transaction

router = APIRouter(prefix="/paper", tags=["paper trading"])
START, END = 759, 819


def cents(price):
    return int((Decimal(str(price)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def inr(amount):
    return f"{Decimal(amount) / 100:.2f}"


def fee_for(gross):
    return (gross * 10 + 5000) // 10000


def validate_symbol(symbol, *, tradable=False):
    if symbol not in INSTRUMENTS or (tradable and symbol == "NIFTY50"):
        raise HTTPException(422, "Choose a supported cash equity" if tradable else "Choose a supported instrument")


def paper_index(db, account_id):
    cursor = db.get(PaperCursor, account_id)
    return cursor.index if cursor else START


def paper_candle(symbol, index):
    return demo_candles(symbol, count=END + 1)[index]


class Order(BaseModel):
    key: UUID
    symbol: str = Field(max_length=20)
    side: Literal["buy", "sell"]
    shares: int = Field(gt=0, le=10000)
    kind: Literal["market", "limit", "stop", "target", "bracket"] = "market"
    limit: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    stop: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)

    @model_validator(mode="after")
    def valid_terms(self):
        limit_required = self.kind in {"limit", "target", "bracket"}
        stop_required = self.kind in {"stop", "bracket"}
        if (self.limit is not None) != limit_required or (self.stop is not None) != stop_required:
            raise ValueError("Provide a price for each selected order condition")
        if self.side == "buy" and self.kind not in {"market", "limit"}:
            raise ValueError("Protective orders apply only to existing long positions")
        if self.kind == "bracket" and self.limit <= self.stop:
            raise ValueError("Bracket target must be above the stop")
        return self


def pending_orders(db, account_id):
    return db.scalars(
        select(PaperIntent)
        .where(PaperIntent.account_id == account_id, PaperIntent.status == "open")
        .order_by(PaperIntent.created, PaperIntent.key)
    ).all()


def reservation(pending, symbol=None):
    if symbol is None:
        return sum(order.reservation for order in pending if order.order["side"] == "buy")
    return sum(
        order.order["shares"]
        for order in pending
        if order.order["side"] == "sell" and order.order["symbol"] == symbol
    )


def execute(db, account, payload, price, day):
    symbol, shares = payload["symbol"], payload["shares"]
    gross = price * shares
    fee = fee_for(gross)
    position = db.get(Position, (account.id, symbol))
    realized = 0
    if payload["side"] == "buy":
        delta = -(gross + fee)
        if account.cash + delta < 0:
            raise HTTPException(409, "Virtual cash does not cover purchase and fee")
        if position is None:
            db.add(Position(account_id=account.id, symbol=symbol, shares=shares, basis=-delta))
        else:
            position.shares += shares
            position.basis += -delta
    else:
        if position is None or position.shares < shares:
            raise HTTPException(409, "Virtual holdings do not cover the requested exit")
        delta = gross - fee
        released = position.basis * shares // position.shares
        if shares == position.shares:
            db.delete(position)
        else:
            position.shares -= shares
            position.basis -= released
        realized = delta - released
    account.cash += delta
    result = {
        **payload,
        "status": "filled",
        "fee": inr(fee),
        "cash": inr(account.cash),
        "price": inr(price),
        "cash_delta": inr(delta),
        "realized": inr(realized),
        "created": timestamp(),
        "data_as_of": day,
        "price_source": "Synthetic daily price",
    }
    db.add(
        Fill(
            account_id=account.id,
            key=payload["key"],
            created=result["created"],
            order=payload,
            result=result,
            cash_delta=delta,
            realized=realized,
        )
    )
    db.flush()
    return result


def intent_view(intent):
    return {
        **intent.order,
        "status": intent.status,
        "created": intent.created,
        "reserved_cash": inr(intent.reservation) if intent.status == "open" else "0.00",
    }


@router.get("")
def paper(request: Request, offset: int = Query(default=0, ge=0)):
    with transaction(request.app.state.engine) as db:
        # One consistent account snapshot also on the PostgreSQL read-committed default.
        account = current(db, request, write=True)
        index = paper_index(db, account.id)
        pending = pending_orders(db, account.id)
        intents = db.scalars(
            select(PaperIntent)
            .where(PaperIntent.account_id == account.id)
            .order_by(PaperIntent.created.desc(), PaperIntent.key)
            .limit(50)
        ).all()
        fills = db.scalars(
            select(Fill)
            .where(Fill.account_id == account.id)
            .order_by(Fill.created.desc(), Fill.key)
            .offset(offset)
            .limit(50)
        ).all()
        delta, realized = db.execute(
            select(func.coalesce(func.sum(Fill.cash_delta), 0), func.coalesce(func.sum(Fill.realized), 0)).where(
                Fill.account_id == account.id
            )
        ).one()
        holdings = []
        total_holdings = unrealized = 0
        for position in db.scalars(select(Position).where(Position.account_id == account.id)):
            mark = cents(paper_candle(position.symbol, index).close)
            value = mark * position.shares
            gain = value - position.basis
            total_holdings += value
            unrealized += gain
            holdings.append(
                {
                    "symbol": position.symbol,
                    "shares": position.shares,
                    "basis": inr(position.basis),
                    "available_shares": position.shares - reservation(pending, position.symbol),
                    "price": inr(mark),
                    "value": inr(value),
                    "unrealized": inr(gain),
                }
            )
        reserved = reservation(pending)
        return {
            "cash": inr(account.cash),
            "available_cash": inr(account.cash - reserved),
            "reserved_cash": inr(reserved),
            "starting_cash": inr(account.starting_cash),
            "holdings": holdings,
            "equity": inr(account.cash + total_holdings),
            "net_cash_change": inr(delta),
            "realized": inr(realized),
            "unrealized": inr(unrealized),
            "reconciled": account.cash == account.starting_cash + delta,
            "fills": [row.result for row in fills],
            "orders": [intent_view(intent) for intent in intents],
            "price_source": "Synthetic daily close",
            "fee_bps": 10,
            "offset": offset,
            "cursor": index,
            "as_of": paper_candle("NIFTY50", index).date,
            "sessions_remaining": END - index,
        }


@router.post("/orders")
def order(data: Order, request: Request):
    rate_limit(request, "paper", 90, seconds=60)
    validate_symbol(data.symbol, tradable=True)
    key = str(data.key)
    payload = data.model_dump(mode="json", exclude_defaults=True)
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        prior = db.get(Fill, (account.id, key))
        existing = db.get(PaperIntent, (account.id, key))
        if prior or existing:
            if (prior or existing).order != payload:
                raise HTTPException(409, "This operation key was already used with different order terms")
            return prior.result if prior else intent_view(existing)
        if account.demo:
            count = db.scalar(select(func.count()).select_from(Fill).where(Fill.account_id == account.id))
            open_or_cancelled = db.scalar(
                select(func.count())
                .select_from(PaperIntent)
                .where(PaperIntent.account_id == account.id, PaperIntent.status != "filled")
            )
            if count + open_or_cancelled >= 100:
                raise HTTPException(409, "This demo workspace has reached 100 paper orders")
        index = paper_index(db, account.id)
        candle = paper_candle(data.symbol, index)
        pending = pending_orders(db, account.id)
        if data.kind != "market" and (index == END or len(pending) >= 50):
            raise HTTPException(409, "No remaining simulation sessions or open-order capacity")
        price = cents(candle.close if data.kind == "market" else data.limit or data.stop)
        required = 0
        if data.side == "buy":
            gross = price * data.shares
            required = gross + fee_for(gross)
            if required + reservation(pending) > account.cash:
                raise HTTPException(409, "Available virtual cash does not cover purchase and fee")
        else:
            position = db.get(Position, (account.id, data.symbol))
            if not position or data.shares + reservation(pending, data.symbol) > position.shares:
                raise HTTPException(409, "Available virtual holdings do not cover the requested exit")
        if data.kind == "market":
            return execute(db, account, payload, price, candle.date)
        intent = PaperIntent(
            account_id=account.id, key=key, created=timestamp(), status="open", order=payload, reservation=required
        )
        db.add(intent)
        return intent_view(intent)


@router.delete("/orders/{key}")
def cancel(key: UUID, request: Request):
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        intent = db.get(PaperIntent, (account.id, str(key)))
        if intent is None:
            raise HTTPException(404, "Conditional order not found")
        if intent.status == "filled":
            raise HTTPException(409, "The order already filled")
        intent.status = "cancelled"
        return intent_view(intent)


def trigger(payload, candle):
    opened, low, high = (cents(value) for value in (candle.open, candle.low, candle.high))
    limit = cents(payload["limit"]) if "limit" in payload else None
    stop = cents(payload["stop"]) if "stop" in payload else None
    if payload["side"] == "buy":
        return min(limit, opened) if low <= limit else None
    if stop is not None and opened <= stop:
        return opened
    if limit is not None and opened >= limit:
        return opened
    if stop is not None and low <= stop:
        return stop
    if limit is not None and high >= limit:
        return limit
    return None


@router.post("/advance")
def advance(request: Request, expected_cursor: int = Query(ge=START, le=END)):
    rate_limit(request, "paper-clock", 90, seconds=60)
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        current_index = paper_index(db, account.id)
        if current_index != expected_cursor or current_index >= END:
            return {"cursor": current_index, "fills": []}
        index = current_index + 1
        cursor = db.get(PaperCursor, account.id)
        if cursor is None:
            db.add(PaperCursor(account_id=account.id, index=index))
        else:
            cursor.index = index
        fills = []
        for intent in pending_orders(db, account.id):
            candle = paper_candle(intent.order["symbol"], index)
            price = trigger(intent.order, candle)
            if price is not None:
                fills.append(execute(db, account, intent.order, price, candle.date))
                intent.status = "filled"
            elif index == END:
                intent.status = "expired"
        return {"cursor": index, "fills": fills}

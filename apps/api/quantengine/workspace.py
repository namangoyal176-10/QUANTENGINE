"""User-scoped persistence for paper trading, replay and the academy."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from engines import education
from engines.market_data import INSTRUMENTS, chart, demo_candles
from quantengine.auth import current, rate_limit, timestamp
from quantengine.db import Fill, Position, Replay, transaction

router = APIRouter(tags=["workspace"])


def cents(price):
    return int((Decimal(str(price)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def inr(amount):
    return f"{Decimal(amount) / 100:.2f}"


def fee_for(gross):
    return (gross * 10 + 5000) // 10000


def validate_symbol(symbol, *, tradable=False):
    if symbol not in INSTRUMENTS or (tradable and symbol == "NIFTY50"):
        raise HTTPException(422, "Choose a supported cash equity" if tradable else "Choose a supported instrument")


class Order(BaseModel):
    key: UUID
    symbol: str = Field(max_length=20)
    side: Literal["buy", "sell"]
    shares: int = Field(gt=0, le=10000)


@router.get("/paper")
def paper(request: Request, offset: int = Query(default=0, ge=0)):
    with transaction(request.app.state.engine) as db:
        account = current(db, request)
        fills = db.scalars(
            select(Fill)
            .where(Fill.account_id == account.id)
            .order_by(Fill.created.desc(), Fill.key)
            .offset(offset)
            .limit(50)
        ).all()
        positions = db.scalars(select(Position).where(Position.account_id == account.id)).all()
        delta, realized = db.execute(
            select(func.coalesce(func.sum(Fill.cash_delta), 0), func.coalesce(func.sum(Fill.realized), 0)).where(
                Fill.account_id == account.id
            )
        ).one()
        holdings = []
        total_holdings = 0
        unrealized = 0
        for position in positions:
            mark = cents(demo_candles(position.symbol)[-1].close)
            value = mark * position.shares
            total_holdings += value
            unrealized += value - position.basis
            holdings.append(
                {
                    "symbol": position.symbol,
                    "shares": position.shares,
                    "basis": inr(position.basis),
                    "price": inr(mark),
                    "value": inr(value),
                    "unrealized": inr(value - position.basis),
                }
            )
        return {
            "cash": inr(account.cash),
            "starting_cash": inr(account.starting_cash),
            "holdings": holdings,
            "equity": inr(account.cash + total_holdings),
            "net_cash_change": inr(delta),
            "realized": inr(realized),
            "unrealized": inr(unrealized),
            "reconciled": account.cash == account.starting_cash + delta,
            "fills": [row.result for row in fills],
            "price_source": "Synthetic daily close",
            "fee_bps": 10,
            "offset": offset,
        }


@router.post("/paper/orders")
def order(data: Order, request: Request):
    rate_limit(request, "paper", 90, seconds=60)
    validate_symbol(data.symbol, tradable=True)
    key = str(data.key)
    payload = data.model_dump(mode="json")
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        prior = db.get(Fill, (account.id, key))
        if prior is not None:
            if prior.order != payload:
                raise HTTPException(409, "This operation key was already used with different order terms")
            return prior.result
        if (
            account.demo
            and db.scalar(select(func.count()).select_from(Fill).where(Fill.account_id == account.id)) >= 100
        ):
            raise HTTPException(409, "This demo workspace has reached 100 paper fills")
        price = cents(demo_candles(data.symbol)[-1].close)
        gross = price * data.shares
        fee = fee_for(gross)
        position = db.get(Position, (account.id, data.symbol))
        realized = 0
        if data.side == "buy":
            delta = -(gross + fee)
            if account.cash + delta < 0:
                raise HTTPException(409, "Virtual cash does not cover purchase and fee")
            if position is None:
                db.add(Position(account_id=account.id, symbol=data.symbol, shares=data.shares, basis=-delta))
            else:
                position.shares += data.shares
                position.basis += -delta
        else:
            if position is None or position.shares < data.shares:
                raise HTTPException(409, "Virtual holdings do not cover the requested exit")
            delta = gross - fee
            released_basis = position.basis * data.shares // position.shares
            if position.shares == data.shares:
                db.delete(position)
            else:
                position.shares -= data.shares
                position.basis -= released_basis
            realized = delta - released_basis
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
            "data_as_of": demo_candles(data.symbol)[-1].date,
            "price_source": "Synthetic daily close",
        }
        db.add(
            Fill(
                account_id=account.id,
                key=key,
                created=timestamp(),
                order=payload,
                result=result,
                cash_delta=delta,
                realized=realized,
            )
        )
        return result


@router.get("/academy")
def academy(request: Request):
    with transaction(request.app.state.engine) as db:
        account = current(db, request)
        return {"lessons": education.catalog(), "progress": account.progress}


class Quiz(BaseModel):
    answer: int = Field(ge=0, le=2)


@router.post("/academy/{lesson_id}/answers")
def answer(lesson_id: str, data: Quiz, request: Request):
    correct = education.grade(lesson_id, data.answer)
    if correct is None:
        raise HTTPException(404, "Unknown lesson")
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        saved = account.progress.get(lesson_id, {})
        value = {"passed": correct or saved.get("passed", False), "attempts": saved.get("attempts", 0) + 1}
        account.progress = {**account.progress, lesson_id: value}
        return {"correct": correct, **value}


@router.get("/watchlist")
def watchlist(request: Request):
    with transaction(request.app.state.engine) as db:
        return current(db, request).watchlist


class WatchlistUpdate(BaseModel):
    watched: bool


@router.put("/watchlist/{symbol}")
def update_watchlist(symbol: str, data: WatchlistUpdate, request: Request):
    validate_symbol(symbol)
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        remaining = [item for item in account.watchlist if item != symbol]
        account.watchlist = [*remaining, symbol] if data.watched else remaining
        return account.watchlist


class ReplayStart(BaseModel):
    symbol: str
    length: Literal[15, 30, 60] = 30


class ReplayOrder(BaseModel):
    side: Literal["buy", "sell"]
    shares: int = Field(gt=0, le=1000)


def replay_state(game):
    rows = demo_candles(game.symbol, game.seed)
    visible = rows[game.first - 20 : game.cursor + 1]
    return {
        "id": game.id,
        "symbol": game.symbol,
        "cash": inr(game.cash),
        "shares": game.shares,
        "equity": inr(game.cash + game.shares * cents(visible[-1].close)),
        "events": game.events,
        "pending": game.pending,
        "complete": game.cursor >= game.stop,
        "remaining": game.stop - game.cursor,
        "candles": chart(visible),
        "price_source": "Private synthetic replay path",
    }


@router.post("/replays", status_code=201)
def start_replay(data: ReplayStart, request: Request):
    rate_limit(request, "replay", 18, seconds=3600)
    validate_symbol(data.symbol, tradable=True)
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        if db.scalar(select(func.count()).select_from(Replay).where(Replay.account_id == account.id)) >= 30:
            raise HTTPException(409, "Delete an old replay before starting another")
        first = 32
        game = Replay(
            id=uuid4().hex,
            seed=uuid4().hex,
            account_id=account.id,
            symbol=data.symbol,
            cash=10_000_000,
            shares=0,
            pending=None,
            first=first,
            cursor=first,
            stop=first + data.length,
            events=[],
        )
        db.add(game)
        return replay_state(game)


def owned_replay(db, request, replay_id, write=False):
    account = current(db, request, write=write)
    game = db.get(Replay, (account.id, replay_id))
    if game is None:
        raise HTTPException(404, "Replay not found")
    return game


@router.get("/replays/{replay_id}")
def get_replay(replay_id: str, request: Request):
    with transaction(request.app.state.engine) as db:
        return replay_state(owned_replay(db, request, replay_id))


@router.delete("/replays/{replay_id}", status_code=204)
def delete_replay(replay_id: str, request: Request):
    with transaction(request.app.state.engine, write=True) as db:
        db.delete(owned_replay(db, request, replay_id, True))


@router.put("/replays/{replay_id}/order")
def queue_replay(replay_id: str, data: ReplayOrder, request: Request):
    with transaction(request.app.state.engine, write=True) as db:
        game = owned_replay(db, request, replay_id, True)
        if game.cursor >= game.stop:
            raise HTTPException(409, "This replay has ended")
        if game.pending is not None:
            raise HTTPException(409, "Advance one candle to settle the queued order")
        if data.side == "sell" and data.shares > game.shares:
            raise HTTPException(409, "There are too few shares to sell")
        game.pending = data.model_dump()
        return replay_state(game)


@router.post("/replays/{replay_id}/advance")
def advance_replay(replay_id: str, request: Request, expected_remaining: int = Query(ge=0, le=60)):
    with transaction(request.app.state.engine, write=True) as db:
        game = owned_replay(db, request, replay_id, True)
        if game.cursor >= game.stop or game.stop - game.cursor != expected_remaining:
            return replay_state(game)
        game.cursor += 1
        if game.pending:
            candle = demo_candles(game.symbol, game.seed)[game.cursor]
            price = cents(candle.open)
            shares = game.pending["shares"]
            side = game.pending["side"]
            gross = price * shares
            delta = gross - fee_for(gross) if side == "sell" else -(gross + fee_for(gross))
            status = "rejected" if game.cash + delta < 0 else "filled"
            if status == "filled":
                game.cash += delta
                game.shares += shares if side == "buy" else -shares
            game.events = [
                *game.events,
                {**game.pending, "date": candle.date, "price": inr(price), "status": status},
            ]
            game.pending = None
        return replay_state(game)


@router.get("/portfolio/risk")
def portfolio_risk(request: Request):
    from engines.risk import portfolio

    with transaction(request.app.state.engine) as db:
        account = current(db, request)
        positions = db.scalars(select(Position).where(Position.account_id == account.id)).all()
        holdings = {
            position.symbol: cents(demo_candles(position.symbol)[-1].close) * position.shares
            for position in positions
        }
        return portfolio(holdings, account.cash + sum(holdings.values()), account.cash)


class MentorQuestion(BaseModel):
    question: str = Field(min_length=3, max_length=300)


@router.post("/mentor")
def mentor(data: MentorQuestion, request: Request):
    rate_limit(request, "mentor", 30, seconds=60)
    question = data.question.casefold()
    routes = [
        (("expect", "probab", "backtest", "model", "sharpe"), "quant"),
        (("risk", "loss", "sizing", "stop"), "risk"),
        (("indicator", "rsi", "macd", "atr", "vwap"), "indicators"),
        (("volume", "chart", "candle"), "charts"),
        (("cash flow", "valuation", "debt", "earnings"), "fundamentals"),
        (("strategy", "breakout", "momentum", "reversion"), "strategies"),
        (("journal", "trade", "reject"), "practice"),
    ]
    selected = next((lesson for words, lesson in routes if any(word in question for word in words)), "markets")
    lesson = next(item for item in education.catalog() if item["id"] == selected)
    return {
        "answer": lesson["body"],
        "exercise": lesson["exercise"],
        "title": lesson["title"],
        "source": "QuantEngine Academy v1",
        "type": "Curriculum lookup",
    }

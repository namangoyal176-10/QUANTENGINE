"""User-scoped persistence for paper trading, replay and the academy."""

from dataclasses import asdict
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from engines import education
from engines.market_data import INSTRUMENTS, Candle, canonical, chart, demo_candles
from quantengine.auth import current, rate_limit
from quantengine.db import MarketInstrument, Position, Replay, transaction
from quantengine.market_workspace import Feed, Mode, authorized_upstox
from quantengine.paper import cents, fee_for, inr, paper_candle, paper_index, validate_symbol

router = APIRouter(tags=["workspace"])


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
    symbol = canonical(symbol)
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        if data.watched and symbol not in INSTRUMENTS and not db.get(MarketInstrument, symbol):
            raise HTTPException(404, "Instrument is not listed in the catalogue")
        remaining = [item for item in account.watchlist if item != symbol]
        account.watchlist = [*remaining, symbol] if data.watched else remaining
        return account.watchlist


class ReplayStart(BaseModel):
    symbol: str
    mode: Mode = "synthetic"
    length: Literal[15, 30, 60] = 30


class ReplayOrder(BaseModel):
    side: Literal["buy", "sell"]
    shares: int = Field(gt=0, le=1000)


def replay_rows(game):
    if game.authorized_observations:
        return tuple(Candle(**item) for item in game.authorized_observations["rows"])
    return demo_candles(game.symbol, game.seed)


def replay_state(game):
    rows = replay_rows(game)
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
        "price_source": game.authorized_observations["source"]
        if game.authorized_observations
        else "Private synthetic replay path",
    }


@router.post("/replays", status_code=201)
def start_replay(data: ReplayStart, request: Request):
    rate_limit(request, "replay", 18, seconds=3600)
    symbol = canonical(data.symbol)
    observations = None
    if data.mode == "synthetic":
        validate_symbol(symbol, tradable=True)
    else:
        feed = Feed(request, data.mode)
        if feed.metadata(symbol)["kind"] != "equity":
            raise HTTPException(422, "Historical paper replay requires a listed equity")
        rows, info = feed.fetch(symbol)
        window = data.length + 33
        if len(rows) < window:
            raise HTTPException(422, f"Replay needs at least {window} completed daily candles")
        observations = {
            "kind": data.mode,
            "source": info["source"],
            "version": info["dataset_version"],
            "rows": [asdict(row) for row in rows[-window:]],
        }
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        if db.scalar(select(func.count()).select_from(Replay).where(Replay.account_id == account.id)) >= 30:
            raise HTTPException(409, "Delete an old replay before starting another")
        first = 32
        game = Replay(
            id=uuid4().hex,
            seed=uuid4().hex,
            account_id=account.id,
            symbol=symbol,
            authorized_observations=observations,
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


def owned_replay(db, request, replay_id, write=False, *, deleting=False):
    account = current(db, request, write=write)
    game = db.get(Replay, (account.id, replay_id))
    if game is None:
        raise HTTPException(404, "Replay not found")
    if (
        not deleting
        and (game.authorized_observations or {}).get("kind") == "upstox"
        and not authorized_upstox(account)
    ):
        raise HTTPException(403, "This replay requires access to the private Upstox workspace")
    return game


@router.get("/replays/{replay_id}")
def get_replay(replay_id: str, request: Request):
    with transaction(request.app.state.engine) as db:
        return replay_state(owned_replay(db, request, replay_id))


@router.delete("/replays/{replay_id}", status_code=204)
def delete_replay(replay_id: str, request: Request):
    with transaction(request.app.state.engine, write=True) as db:
        db.delete(owned_replay(db, request, replay_id, True, deleting=True))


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
            candle = replay_rows(game)[game.cursor]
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
            position.symbol: cents(paper_candle(position.symbol, paper_index(db, account.id)).close)
            * position.shares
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

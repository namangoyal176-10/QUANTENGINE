"""Private, prospective evaluation. Pending distributions are never rendered as recommendations."""

import hashlib
import math
from datetime import date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from engines import catalogue, market_data, prediction
from quantengine.auth import current, rate_limit, timestamp
from quantengine.db import ShadowForecast, transaction
from quantengine.market_workspace import Feed, account_for

router = APIRouter(prefix="/forward-evaluation", tags=["prediction validation"])


def forecast_deadline(as_of):
    next_day = date.fromisoformat(as_of) + timedelta(days=1)
    while next_day.weekday() >= 5:
        next_day += timedelta(days=1)
    return datetime.combine(next_day, time(9, 0), market_data.EXCHANGE_TIMEZONE)


def outcome(rows, payload):
    original = next((row for row in rows if row.date == payload["as_of"]), None)
    if original is None or not math.isclose(original.close, payload["base_close"], rel_tol=1e-10):
        return None
    future = [row for row in rows if row.date > payload["as_of"]]
    if len(future) < payload["horizon"]:
        return None
    target = future[payload["horizon"] - 1]
    change = target.close / original.close - 1
    threshold = payload["threshold"]
    observed = "bullish" if change > threshold else "bearish" if change < -threshold else "sideways"
    distribution = payload["distribution"]
    return {
        "date": target.date,
        "actual": observed,
        "return": change,
        "correct": max(distribution, key=distribution.get) == observed,
        "brier": sum((probability - (label == observed)) ** 2 for label, probability in distribution.items()),
        "log_loss": -math.log(max(distribution[observed], 1e-15)),
    }


def view(row):
    return {
        "id": row.forecast_id,
        "symbol": row.symbol,
        "source": row.source,
        "recorded": row.created,
        "as_of": row.payload["as_of"],
        "algorithm": row.payload["algorithm"],
        "horizon": row.payload["horizon"],
        "model_version": row.payload["model_version"],
        "outcome": row.outcome,
    }


class Trial(BaseModel):
    symbol: str = Field(min_length=1, max_length=20)
    mode: Literal["historical", "upstox"]
    horizon: Literal[1, 5, 20]
    algorithm: Literal["logistic", "xgboost", "lightgbm"]


@router.post("/record")
def record(data: Trial, request: Request):
    rate_limit(request, "forward-record", 12, seconds=60)
    owner = account_for(request, required=True)
    if owner.demo:
        raise HTTPException(403, "Forward evaluations require a registered private workspace and authorized data")
    feed = Feed(request, data.mode)
    rows, info = feed.fetch(data.symbol)
    cutoff = forecast_deadline(info["as_of"])
    if datetime.now(market_data.EXCHANGE_TIMEZONE) >= cutoff:
        raise HTTPException(409, "The conservative next-session cutoff has passed. Refresh the daily source.")
    if info["quality"]["stale"] or info["quality"]["large_close_moves"]:
        raise HTTPException(
            409, "Dataset failed freshness or discontinuity review. Check the source and corporate actions."
        )

    def reference(symbol):
        if not symbol:
            return ()
        try:
            return feed.fetch(symbol)[0]
        except HTTPException:
            return ()

    benchmark = reference("NIFTY50")
    sector = reference(catalogue.SECTOR_INDEX.get(feed.metadata(data.symbol)["sector"]))
    report = prediction.evaluate(
        rows[-2000:], data.horizon, info["dataset_version"], data.mode, data.algorithm, benchmark, sector
    )
    if not report.get("_shadow_candidate"):
        raise HTTPException(
            409, "Historical holdout or drift screening did not qualify this model for forward recording"
        )
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        return view(store_trial(db, account.id, data, rows, info, report, cutoff))


def store_trial(db, owner, data, rows, info, report, cutoff):
    recorded_at = timestamp()
    if recorded_at >= cutoff.timestamp():
        raise HTTPException(409, "The next-session cutoff passed before the forecast could be recorded")
    symbol = market_data.canonical(data.symbol)
    key = hashlib.sha256(
        f"{symbol}/{data.mode}/{data.horizon}/{data.algorithm}/{rows[-1].date}".encode()
    ).hexdigest()[:24]
    row = db.get(ShadowForecast, (owner, key))
    if row is None:
        row = ShadowForecast(
            account_id=owner,
            forecast_id=key,
            symbol=symbol,
            source=data.mode,
            outcome=None,
            created=recorded_at,
            payload={
                "as_of": rows[-1].date,
                "algorithm": data.algorithm,
                "horizon": data.horizon,
                "distribution": report["_shadow_candidate"],
                "base_close": rows[-1].close,
                "threshold": report["threshold_return"],
                "model_version": report["version"],
                "dataset_version": info["dataset_version"],
                "evaluation_id": report["validation"]["evaluation_id"],
            },
        )
        db.add(row)
    return row


def resolve_trials(db, owner, mode, symbol, rows):
    count = 0
    trials = db.scalars(
        select(ShadowForecast).where(
            ShadowForecast.account_id == owner,
            ShadowForecast.symbol == symbol,
            ShadowForecast.source == mode,
        )
    )
    for trial in trials:
        if trial.outcome is None and (result := outcome(rows, trial.payload)):
            trial.outcome = result
            count += 1
    return count


@router.get("/{symbol}")
def history(symbol: str, request: Request):
    owner = account_for(request, required=True)
    with transaction(request.app.state.engine) as db:
        rows = db.scalars(
            select(ShadowForecast)
            .where(ShadowForecast.account_id == owner.id, ShadowForecast.symbol == market_data.canonical(symbol))
            .order_by(ShadowForecast.created.desc(), ShadowForecast.forecast_id)
            .limit(50)
        ).all()
        return [view(row) for row in rows]


@router.post("/{symbol}/resolve")
def resolve(symbol: str, request: Request, mode: Literal["historical", "upstox"] = "historical"):
    rate_limit(request, "forward-resolve", 20, seconds=60)
    feed = Feed(request, mode)
    rows, _ = feed.fetch(symbol, refresh=mode == "upstox")
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        count = resolve_trials(db, account.id, mode, market_data.canonical(symbol), rows)
    return {"resolved": count}

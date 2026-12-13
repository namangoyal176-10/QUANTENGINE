"""Private, calendar-aware CatBoost shadow scoring and monthly challenger retraining."""

import argparse
import fcntl
import json
import os
import shlex
import sqlite3
import tempfile
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import joblib
import numpy as np

from engines import live_market, upstox
from engines.advanced_features import panel_from_history
from engines.prediction_research import partition
from engines.research_features import feature_columns
from engines.research_trading import transaction_charge
from scripts.advanced_market_archive import collect
from scripts.catboost_replication import CatBoostModel, chronology, load, merge, sha, train
from scripts.research_prediction_data import write_private

TZ = upstox.EXCHANGE_TZ
MIN_SESSIONS = 90
MIN_ACCEPTED = 100
MIN_ACCEPTED_SESSIONS = 20
RISK_BUDGET = 25_000


def official_slots(day, holidays):
    details = live_market.schedule(day, upstox.market_timings(str(day)), holidays)["NSE"]
    slots = details["slots"]
    if not slots:
        return None
    return datetime.fromisoformat(slots[0]["opens"]), datetime.fromisoformat(slots[-1]["closes"])


def dates_for_run(now, holidays):
    today = now.astimezone(TZ).date()
    for offset in range(8):
        day = today - timedelta(days=offset)
        slots = official_slots(day, holidays)
        if slots and now >= slots[1] + timedelta(minutes=15):
            break
    else:
        raise LookupError("No validated completed NSE session")
    for offset in range(1, 9):
        target = day + timedelta(days=offset)
        future = official_slots(target, holidays)
        if future:
            return day, target, future[0] - timedelta(minutes=15)
    raise LookupError("No verified next NSE session")


def connect(path):
    handle = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    os.close(handle)
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS batches(
            target TEXT PRIMARY KEY, source TEXT NOT NULL, issued_at TEXT NOT NULL,
            cutoff TEXT NOT NULL, model TEXT NOT NULL, threshold REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS forecasts(
            target TEXT REFERENCES batches(target), symbol TEXT, previous_close REAL,
            volume INTEGER, predicted INTEGER, confidence REAL, baseline INTEGER,
            accepted INTEGER, paper_buy INTEGER,
            PRIMARY KEY(target,symbol)
        );
        CREATE TABLE IF NOT EXISTS outcomes(
            target TEXT, symbol TEXT, observed INTEGER, net_paper REAL, filled INTEGER, resolved_at TEXT,
            PRIMARY KEY(target,symbol), FOREIGN KEY(target,symbol) REFERENCES forecasts(target,symbol)
        );
        CREATE TABLE IF NOT EXISTS maturities(target TEXT PRIMARY KEY, verified_at TEXT NOT NULL);
    """)
    return db


def issue(db, source, target, issued, cutoff, model, threshold, predictions):
    if issued.tzinfo is None or cutoff.tzinfo is None or issued >= cutoff or source >= target:
        raise ValueError("Forecast issuance must precede the exchange opening cutoff")
    with db:
        cursor = db.execute(
            "INSERT OR IGNORE INTO batches VALUES(?,?,?,?,?,?)",
            (target, source, issued.isoformat(), cutoff.isoformat(), model, threshold),
        )
        if not cursor.rowcount:
            return False
        db.executemany("INSERT INTO forecasts VALUES(?,?,?,?,?,?,?,?,?)", ((target, *row) for row in predictions))
    return True


def calculate_trade(bar, volume):
    if volume < 100:
        return 0.0, False
    entry = bar["open"] * 1.001
    quantity = min(int(RISK_BUDGET // entry), volume // 100)
    while quantity and quantity * entry + transaction_charge(quantity * entry, True, True) > RISK_BUDGET:
        quantity -= 1
    if not quantity:
        return 0.0, False
    stop = entry * 0.97
    exit_price = min(bar["open"], stop) if bar["low"] <= stop else bar["close"]
    bought, sold = quantity * entry, quantity * exit_price * 0.999
    return sold - transaction_charge(sold, False, True) - bought - transaction_charge(bought, True, True), True


def settle(db, archive, completed, now):
    known = {
        (symbol, bar["date"]): bar
        for symbol, group in archive["series"].items()
        for bar in group["rows"]
        if symbol == "NIFTY50" or group["sector"]
    }
    pending = db.execute(
        """
        SELECT f.target,f.symbol,f.previous_close,f.volume,f.paper_buy
        FROM forecasts f LEFT JOIN outcomes o USING(target,symbol)
        WHERE f.target <= ? AND o.target IS NULL
    """,
        (str(completed),),
    ).fetchall()
    with db:
        for target, symbol, previous, volume, paper in pending:
            bar = known.get((symbol, target))
            if not bar:
                continue
            change = bar["close"] / previous - 1
            observed = 2 if change > 0.004 else 0 if change < -0.004 else 1
            pnl, filled = calculate_trade(bar, volume) if paper else (0.0, False)
            db.execute(
                "INSERT INTO outcomes VALUES(?,?,?,?,?,?)",
                (target, symbol, observed, pnl, int(filled), now.isoformat()),
            )
        for bar in archive["series"]["NIFTY50"]["rows"]:
            first = db.execute("SELECT min(target) FROM batches").fetchone()[0]
            if first and first <= bar["date"] <= str(completed):
                db.execute("INSERT OR IGNORE INTO maturities VALUES(?,?)", (bar["date"], now.isoformat()))
    return len(pending)


def monitor(db):
    sessions = db.execute("SELECT count(*) FROM maturities").fetchone()[0]
    scheduled = db.execute("SELECT count(*) FROM batches").fetchone()[0]
    recorded = db.execute("SELECT count(*) FROM maturities JOIN batches USING(target)").fetchone()[0]
    unresolved = db.execute("""
        SELECT count(*) FROM forecasts f JOIN maturities USING(target)
        LEFT JOIN outcomes o USING(target,symbol) WHERE o.target IS NULL
    """).fetchone()[0]
    counts = db.execute("""
        SELECT count(*),sum(f.predicted=o.observed),sum(f.accepted),
               sum(f.accepted AND f.predicted=o.observed),sum(f.accepted AND f.baseline=o.observed),
               count(DISTINCT CASE WHEN f.accepted THEN f.target END),
               sum(o.net_paper),sum(o.filled)
        FROM forecasts f JOIN outcomes o USING(target,symbol)
    """).fetchone()
    total, correct, accepted, correct_accepted, baseline_accepted, acceptance_days, pnl, fills = [
        v or 0 for v in counts
    ]
    return {
        "target_sessions": MIN_SESSIONS,
        "matured_market_sessions": sessions,
        "issued_batches": scheduled,
        "matured_logged_sessions": recorded,
        "unresolved_after_close": unresolved,
        "resolve_count": total,
        "correct": correct,
        "accepted": accepted,
        "accepted_correct": correct_accepted,
        "matched_baseline_correct": baseline_accepted,
        "raw_accuracy": correct / total if total else None,
        "coverage": accepted / total if total else None,
        "selective_accuracy": correct_accepted / accepted if accepted else None,
        "accepted_sessions": acceptance_days,
        "paper_net_inr": pnl,
        "paper_fills": fills,
        "enough_evidence_to_review": recorded >= MIN_SESSIONS
        and accepted >= MIN_ACCEPTED
        and acceptance_days >= MIN_ACCEPTED_SESSIONS,
        "status": "research-only",
    }


def load_market(directory, frozen, completed):
    archive = load(directory / "market-base.json")
    cache = directory / "updates"
    cache.mkdir(exist_ok=True, mode=0o700)
    for path in sorted(cache.glob("*.json")):
        archive = merge(archive, load(path))
    if archive["end"] < str(completed):
        begin = str(date.fromisoformat(archive["end"]) + timedelta(days=1))
        recent = collect(frozen["request"], os.environ["QUANTENGINE_UPSTOX_ACCESS_TOKEN"], begin, str(completed))
        if recent["series"]["NIFTY50"]["rows"][-1]["date"] != str(completed):
            raise LookupError("The latest official close has not appeared in the provider feed")
        write_private(cache / f"{completed}.json", recent)
        archive = merge(archive, recent)
    if archive["end"] != str(completed):
        raise ValueError("The verified session is inconsistent with the private archive")
    return archive


def atomic_status(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as file:
        json.dump(value, file)
        stage = Path(file.name)
    stage.replace(path)


def retrain_monthly(directory, panel, target, completed, setting, market_digest):
    registry = directory / "challengers"
    registry.mkdir(exist_ok=True, mode=0o700)
    period = str(completed)[:7]
    destination = registry / period
    if destination.exists():
        return
    split = partition(panel, 1, "legacy", str(target), str(target))
    fitted = train(split, setting)
    with tempfile.TemporaryDirectory(dir=registry) as staging:
        staged = Path(staging) / period
        staged.mkdir(mode=0o700)
        path = staged / "model.joblib"
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            joblib.dump((fitted.learner, fitted.calibrator), f)
        write_private(
            staged / "metadata.json",
            {
                "status": "research-only",
                "month": period,
                "artifact_sha256": sha(path.read_bytes()),
                "market_digest": market_digest,
                "created": datetime.now(UTC).isoformat(),
                "fit_and_calibration": chronology(split),
            },
        )
        staged.rename(destination)


def run(directory):
    frozen = load(directory / "freeze.json")
    original = load(directory / "original.json")
    # Time windows come from the provider, never from weekdays alone.
    completed, target, cutoff = dates_for_run(datetime.now(UTC), upstox.market_holidays())
    market = load_market(directory, frozen, completed)
    with connect(directory / "journal.sqlite3") as db:
        settle(db, market, completed, datetime.now(UTC))
        already = db.execute("SELECT 1 FROM batches WHERE target=?", (str(target),)).fetchone()
        if already or datetime.now(UTC) >= cutoff:
            return monitor(db)
        prefix = load(directory / "development.json")
        panel, bars, _ = panel_from_history(merge(prefix, market))
        sample = panel.loc[panel["date"].eq(str(completed))].sort_values("symbol")
        matrix = sample[feature_columns(panel)].to_numpy(dtype="float32")
        artifact = directory / "model.joblib"
        digest = sha(artifact.read_bytes())
        if digest != (directory / "model.sha256").read_text().strip():
            raise ValueError("The initial frozen candidate artifact changed")
        learner, calibrator, _ = joblib.load(artifact)
        probabilities = CatBoostModel(learner, calibrator).predict(matrix)
        confidence, guesses = probabilities.max(axis=1), probabilities.argmax(axis=1)
        threshold = frozen["rules"]["selected"]
        approved = sample["quality"].to_numpy() & (confidence >= threshold)
        paper = sorted(np.flatnonzero(approved & (guesses == 2)), key=lambda i: (-confidence[i], i))[:3]
        historical = partition(
            panel.loc[panel["date"] < "2007-01-01"], 1, "legacy", "2007-01-01", "2008-12-31", final=True
        )
        baseline = int(np.bincount(historical.fit.y[historical.fit.known], minlength=3).argmax())
        predictions = []
        for i, symbol in enumerate(sample["symbol"]):
            daily = bars[symbol].loc[str(completed)]
            predictions.append(
                (
                    symbol,
                    float(daily["close"]),
                    int(daily["volume"]),
                    int(guesses[i]),
                    float(confidence[i]),
                    baseline,
                    int(approved[i]),
                    int(i in paper),
                )
            )
        if not predictions:
            raise LookupError("No forecastable authorized equity candles were observed")
        issue(db, str(completed), str(target), datetime.now(UTC), cutoff, digest, threshold, predictions)
        summary = monitor(db)
        summary.update(
            {
                "last_issued_target": str(target),
                "last_batch_forecasts": len(predictions),
                "last_batch_accepted": int(approved.sum()),
                "last_batch_virtual_buys": len(paper),
            }
        )
        atomic_status(directory / "status.json", summary)
        retrain_monthly(
            directory,
            panel,
            target,
            completed,
            original["horizons"]["1"]["candidates"]["catboost"],
            sha(json.dumps(market, sort_keys=True).encode()),
        )
        return summary


def load_token(path):
    for line in path.read_text().splitlines():
        key, separator, value = line.removeprefix("export ").partition("=")
        if separator and key.strip() == "QUANTENGINE_UPSTOX_ACCESS_TOKEN":
            token = " ".join(shlex.split(value, comments=True))
            if token:
                os.environ[key.strip()] = token
                return
    raise LookupError("Missing authorized provider token")


def run_once(directory):
    with os.fdopen(os.open(directory / ".worker.lock", os.O_CREAT | os.O_RDWR, 0o600), "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        result = run(directory)
        previous = directory / "status.json"
        if previous.exists() and "last_issued_target" not in result:
            result = {**load(previous), **result}
        atomic_status(previous, result)
        print(json.dumps(result), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--watch", action="store_true", help="Run as a persistent private worker")
    args = parser.parse_args()
    while True:
        try:
            load_token(args.env_file)
            run_once(args.directory)
        except (LookupError, OSError, ValueError, RuntimeError, sqlite3.Error) as error:
            if not args.watch:
                raise
            print(json.dumps({"status": "retry-on-next-check", "reason": type(error).__name__}), flush=True)
        if not args.watch:
            break
        time.sleep(1800)


if __name__ == "__main__":
    main()

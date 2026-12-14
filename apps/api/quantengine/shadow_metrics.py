"""Aggregate owner-only statistics from the read-only research database."""

import psycopg
from psycopg.rows import dict_row


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def read_shadow_metrics(dsn):
    with psycopg.connect(dsn, connect_timeout=4, row_factory=dict_row) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        db.execute("SET LOCAL statement_timeout = '4s'")
        db.execute("SET LOCAL search_path TO research_shadow, pg_catalog")
        groups = db.execute("""
            SELECT f.target, b.model, f.predicted, f.accepted, f.confidence, o.observed, f.baseline,
                   count(*) AS n, sum(o.net_paper) AS pnl
            FROM outcomes o JOIN forecasts f USING(target,symbol) JOIN batches b USING(target)
            GROUP BY f.target,b.model,f.predicted,f.accepted,f.confidence,o.observed,f.baseline
            ORDER BY f.target
        """).fetchall()
        latest = db.execute("""
            SELECT recorded_at, state FROM runs ORDER BY id DESC LIMIT 1
        """).fetchone()
        mature = db.execute("SELECT count(*) AS n FROM batches JOIN maturities USING(target)").fetchone()["n"]
        pending = db.execute("""
            SELECT count(*) AS n FROM forecasts f LEFT JOIN outcomes o USING(target,symbol)
            WHERE o.target IS NULL
        """).fetchone()["n"]
        challengers = db.execute("""
            SELECT month, metadata->>'artifact_sha256' AS version
            FROM challengers ORDER BY month DESC LIMIT 12
        """).fetchall()
    return {
        **summarize(groups),
        "matured_sessions": mature,
        "pending_forecasts": pending,
        "target_sessions": 90,
        "latest_run": latest,
        "challengers": challengers,
    }


def summarize(rows):
    def subset(predicate):
        selected = [row for row in rows if predicate(row)]
        total = sum(row["n"] for row in selected)
        correct = sum(row["n"] for row in selected if row["predicted"] == row["observed"])
        baseline = sum(row["n"] for row in selected if row["baseline"] == row["observed"])
        return {
            "n": total,
            "correct": correct,
            "incorrect": total - correct,
            "accuracy": ratio(correct, total),
            "baseline": ratio(baseline, total),
        }

    overall = subset(lambda row: True)
    accepted = subset(lambda row: row["accepted"])
    periods = sorted({(row["target"][:7], row["model"]) for row in rows})
    history = [
        {
            "month": month,
            "version": version,
            **subset(
                lambda row, month=month, version=version: (
                    row["target"].startswith(month) and row["model"] == version
                )
            ),
        }
        for month, version in periods
    ]
    curve = []
    for threshold in (0.50, 0.60, 0.70, 0.80, 0.90, 0.95):
        selection = subset(lambda row, threshold=threshold: row["confidence"] >= threshold)
        curve.append({**selection, "threshold": threshold, "coverage": ratio(selection["n"], overall["n"])})
    return {
        "overall": overall,
        "accepted": accepted,
        "actionable": subset(lambda row: row["accepted"] and row["predicted"] != 1),
        "buy": subset(lambda row: row["accepted"] and row["predicted"] == 2),
        "sell": subset(lambda row: row["accepted"] and row["predicted"] == 0),
        "hold": subset(lambda row: row["accepted"] and row["predicted"] == 1),
        "coverage": ratio(accepted["n"], overall["n"]),
        "net_paper_inr": sum(row["pnl"] for row in rows),
        "accepted_sessions": len({row["target"] for row in rows if row["accepted"]}),
        "history": history,
        "curve": curve,
        "signal": "NO TRADE",
        "mode": "research-only",
    }

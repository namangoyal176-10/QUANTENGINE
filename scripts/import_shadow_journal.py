"""Import original pre-open records once using the research schema owner."""

import argparse
import os
import sqlite3
from pathlib import Path

from scripts.cloud_shadow_worker import LOCK, open_database


def import_original(source, destination):
    with destination.transaction():
        destination.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        if destination.execute("SELECT EXISTS(SELECT 1 FROM batches)").fetchone()[0]:
            raise ValueError("Import requires an empty destination journal")
        rows = {}
        for table in ("batches", "forecasts", "outcomes", "maturities"):
            rows[table] = source.execute(f"SELECT * FROM {table}").fetchall()
        with destination.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO batches(target,source,issued_at,cutoff,model,threshold,imported)
                VALUES(%s,%s,%s,%s,%s,%s,true)
            """,
                rows["batches"],
            )
            cursor.executemany("INSERT INTO forecasts VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)", rows["forecasts"])
            cursor.executemany("INSERT INTO outcomes VALUES(%s,%s,%s,%s,%s,%s)", rows["outcomes"])
            cursor.executemany("INSERT INTO maturities VALUES(%s,%s)", rows["maturities"])
    return {table: len(items) for table, items in rows.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local_journal", type=Path)
    args = parser.parse_args()
    with sqlite3.connect(f"{args.local_journal.resolve().as_uri()}?mode=ro", uri=True) as source:
        source.execute("BEGIN")
        with open_database(os.environ["QE_RESEARCH_OWNER_DSN"]) as destination:
            counts = import_original(source, destination)
    print(counts)


if __name__ == "__main__":
    main()

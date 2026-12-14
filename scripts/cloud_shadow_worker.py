"""Run one private research cycle on ephemeral cloud compute."""

import json
import os
import re
import tempfile
from itertools import batched
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from scripts.catboost_replication import sha
from scripts.catboost_shadow_worker import run

LOCK = 714902056
SEEDS = ("development.json", "original.json", "freeze.json", "market-base.json", "model.joblib")


class Journal:
    """Translate the shared journal's positional parameters and transaction scopes."""

    def __init__(self, connection):
        self.connection = connection
        self.contexts = []

    def execute(self, query, params=()):
        return self.connection.execute(query.replace("?", "%s"), params)

    def executemany(self, query, rows):
        header, values = query.rsplit("VALUES", 1)
        template = values.replace("?", "%s").strip()
        for batch in batched(rows, 256):
            self.connection.execute(
                header + "VALUES " + ",".join([template] * len(batch)),
                tuple(item for row in batch for item in row),
                prepare=False,
            )

    def __enter__(self):
        scope = self.connection.transaction()
        scope.__enter__()
        self.contexts.append(scope)
        return self

    def __exit__(self, *error):
        return self.contexts.pop().__exit__(*error)


def open_database(dsn):
    db = psycopg.connect(dsn, connect_timeout=10, autocommit=True, prepare_threshold=None)
    db.execute("SET search_path TO research_shadow, pg_catalog")
    return db


class PrivateArchive:
    def __init__(self, client, bucket, prefix):
        self.client = client
        self.bucket = bucket
        self.prefix = prefix.strip("/") + "/"

    def get(self, key, path):
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            self.client.download_fileobj(self.bucket, self.prefix + key, stream)

    def put_once(self, key, contents):
        self.client.put_object(
            Bucket=self.bucket,
            Key=self.prefix + key,
            Body=contents,
            IfNoneMatch="*",
            ServerSideEncryption="AES256",
        )

    def names(self, prefix):
        for page in self.client.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=self.prefix + prefix
        ):
            for item in page.get("Contents", []):
                yield item["Key"].removeprefix(self.prefix)

    def restore(self, directory, pinned_freeze, pinned_model, pinned_base):
        for name in SEEDS:
            self.get(name, directory / name)
        if sha((directory / "freeze.json").read_bytes()) != pinned_freeze:
            raise ValueError("Private freeze hash mismatch")
        if sha((directory / "market-base.json").read_bytes()) != pinned_base:
            raise ValueError("Private market base hash mismatch")
        freeze = json.loads((directory / "freeze.json").read_text())
        if sha((directory / "development.json").read_bytes()) != freeze["development_sha256"]:
            raise ValueError("Private development archive hash mismatch")
        if sha((directory / "model.joblib").read_bytes()) != pinned_model:
            raise ValueError("Private model hash mismatch")
        (directory / "model.sha256").write_text(pinned_model)
        cache = directory / "updates"
        cache.mkdir()
        for name in sorted(self.names("updates/")):
            if re.fullmatch(r"updates/\d{4}-\d{2}-\d{2}\.json", name):
                self.get(name, directory / name)

    def sync_market(self, cache):
        available = set(self.names("updates/"))
        for path in sorted(cache.glob("*.json")):
            key = f"updates/{path.name}"
            if key not in available:
                self.put_once(key, path.read_bytes())

    def sync_challengers(self, directory, connection):
        for metadata_path in sorted((directory / "challengers").glob("*/metadata.json")):
            metadata = json.loads(metadata_path.read_text())
            period = metadata["month"]
            binary = (metadata_path.parent / "model.joblib").read_bytes()
            digest = metadata["artifact_sha256"]
            if sha(binary) != digest:
                raise ValueError("Challenger artifact hash mismatch")
            key = f"challengers/{period}/{digest}.joblib"
            if key not in set(self.names(f"challengers/{period}/")):
                self.put_once(key, binary)
            connection.execute(
                "INSERT INTO challengers VALUES(%s,%s) ON CONFLICT(month) DO NOTHING",
                (period, Jsonb({**metadata, "object": key})),
            )


def cycle(connection, archive, directory, pinned_freeze, pinned_model, pinned_base):
    if not connection.execute("SELECT pg_try_advisory_lock(%s)", (LOCK,)).fetchone()[0]:
        return {"status": "busy"}
    try:
        archive.restore(directory, pinned_freeze, pinned_model, pinned_base)
        for (period,) in connection.execute("SELECT month FROM challengers"):
            if re.fullmatch(r"\d{4}-\d{2}", period):
                (directory / "challengers" / period).mkdir(parents=True)
        result = run(directory, journal=Journal(connection), save_market=archive.sync_market)
        archive.sync_challengers(directory, connection)
        connection.execute("INSERT INTO runs(state,summary) VALUES('ok',%s)", (Jsonb(result),))
        return result
    except Exception as error:
        connection.execute(
            "INSERT INTO runs(state,summary) VALUES('failed',%s)", (Jsonb({"reason": type(error).__name__}),)
        )
        raise
    finally:
        connection.execute("SELECT pg_advisory_unlock(%s)", (LOCK,))


def main():
    import boto3

    try:
        archive = PrivateArchive(
            boto3.client("s3"), os.environ["QE_RESEARCH_BUCKET"], os.environ["QE_RESEARCH_PREFIX"]
        )
        with (
            tempfile.TemporaryDirectory(prefix="qe-shadow-") as temp,
            open_database(os.environ["QE_RESEARCH_WRITER_DSN"]) as db,
        ):
            print(
                json.dumps(
                    cycle(
                        db,
                        archive,
                        Path(temp),
                        os.environ["QE_RESEARCH_FREEZE_SHA256"],
                        os.environ["QE_RESEARCH_MODEL_SHA256"],
                        os.environ["QE_RESEARCH_BASE_SHA256"],
                    )
                )
            )
    except Exception as error:  # noqa: BLE001 - preserve failure state without logging credentials
        # Provider/database errors can include sensitive endpoint details. Cloud logs use only error types.
        raise SystemExit(f"Research worker failed ({type(error).__name__})") from None


if __name__ == "__main__":
    main()

"""Run at most one research-only retraining per month from a private provider snapshot."""

import argparse
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from scripts.research_prediction_data import write_private

RUNNER = Path(__file__).with_name("run_targeted_research.py")
IST = ZoneInfo("Asia/Kolkata")


def run_month(snapshot, manifest, registry, day):
    supplied = json.loads(snapshot.read_bytes())
    cutoff = min(day, date.fromisoformat(supplied["end"]))
    if cutoff.strftime("%Y-%m") != day.strftime("%Y-%m"):
        return "Current-month history unavailable"
    registry.mkdir(mode=0o700, parents=True, exist_ok=True)
    identity = hashlib.sha256(manifest.read_bytes()).hexdigest()[:16]
    ledger = registry / f"monthly-{cutoff:%Y-%m}-{identity}.json"
    with os.fdopen(os.open(registry / ".scheduler.lock", os.O_RDWR | os.O_CREAT, 0o600), "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if ledger.exists():
            return "Monthly candidate already trained"
        with TemporaryDirectory(prefix=".building-", dir=registry) as temp:
            proc = subprocess.run(
                [
                    sys.executable,
                    str(RUNNER),
                    "retrain",
                    str(snapshot),
                    str(manifest),
                    temp,
                    "--as-of",
                    str(cutoff),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            version = proc.stdout.strip().split()[-1]
            staged = Path(temp) / version
            verification = json.loads((staged / "metadata.json").read_text())
            if verification["version"] != version or verification["state"] != "research-only":
                raise ValueError("The retraining result is not a verified research-only version")
            published = registry / version
            if not published.exists():
                staged.rename(published)
            metadata = json.loads((published / "metadata.json").read_text())
            if (
                metadata["version"] != version
                or metadata["state"] != "research-only"
                or not all(
                    hashlib.sha256((published / artifact["file"]).read_bytes()).hexdigest() == artifact["sha256"]
                    for artifact in metadata["models"].values()
                )
            ):
                raise ValueError("Published research model artifacts failed verification")
        write_private(ledger, {"month": f"{cutoff:%Y-%m}", "model_version": version, "state": "research-only"})
        return f"Registered research-only version {version}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Private input updated atomically by the operator")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("registry", type=Path, help="Private research-only artifact directory")
    parser.add_argument("--watch", action="store_true", help="Recheck for usable monthly data each hour")
    parser.add_argument(
        "--as-of", type=date.fromisoformat, help="Use a fixed cutoff for a historical once-only run"
    )
    args = parser.parse_args()
    if args.watch and args.as_of:
        parser.error("Use --as-of only for a one-time historical run")
    while True:
        try:
            print(
                run_month(args.snapshot, args.manifest, args.registry, args.as_of or datetime.now(IST).date()),
                flush=True,
            )
        except (FileNotFoundError, subprocess.CalledProcessError) as error:
            if not args.watch:
                if isinstance(error, subprocess.CalledProcessError):
                    print(error.stderr, file=sys.stderr)
                raise
            print(f"Candidate retraining will retry on the next check ({type(error).__name__})", flush=True)
        if not args.watch:
            break
        time.sleep(3600)


if __name__ == "__main__":
    main()

"""Private, atomic champion/challenger metadata. It does not load or deploy models."""

import fcntl
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

RELEASE_GATES = (
    "credible_accuracy_gain",
    "proper_scores",
    "coverage",
    "net_and_stress_positive",
    "verified_historical_universe_and_adjustments",
    "prospective_validation",
    "test_suite",
    "owner_approval",
)


def record_challenger(registry: Path, evidence: dict):
    identity = hashlib.sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()
    return _change(
        registry,
        lambda state: state["challengers"].setdefault(
            identity,
            {"gates": evidence["gates"], "evidence": identity, "status": "research-only"},
        ),
    ), identity


def promote(registry: Path, version: str):
    def change(state):
        challenger = state["challengers"][version]
        if challenger["status"] == "quarantined" or not all(
            challenger["gates"].get(key) is True for key in RELEASE_GATES
        ):
            raise ValueError("The challenger lacks complete prospective or release evidence")
        if state["champion"] != version:
            state["history"].append(state["champion"])
            state["champion"] = version
        return state["champion"]

    return _change(registry, change)


def rollback(registry: Path):
    def change(state):
        if not state["history"]:
            raise ValueError("No previous champion is recorded")
        state["champion"] = state["history"].pop()
        return state["champion"]

    return _change(registry, change)


def observe_drift(registry: Path, version: str, period: str, observations: int, drift_flagged: bool):
    """Roll back private champion metadata after two consecutive qualified alerts."""

    def change(state):
        if state["champion"] != version or observations < 100:
            return state["champion"]
        streak = state.setdefault("monitor", {}).get(version, {"period": "", "alerts": 0})
        if period <= streak["period"]:
            return state["champion"]
        alerts = streak["alerts"] + 1 if drift_flagged else 0
        state["monitor"][version] = {"period": period, "alerts": alerts}
        if alerts >= 2:
            state["challengers"][version]["status"] = "quarantined"
            state["champion"] = state["history"].pop() if state["history"] else None
        return state["champion"]

    return _change(registry, change)


def _change(registry, update):
    registry.mkdir(parents=True, exist_ok=True, mode=0o700)
    index = registry / "registry.json"
    with os.fdopen(os.open(registry / ".lock", os.O_RDWR | os.O_CREAT, 0o600), "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = (
            json.loads(index.read_text())
            if index.exists()
            else {"champion": None, "history": [], "challengers": {}}
        )
        output = update(state)
        stage = None
        try:
            with NamedTemporaryFile(dir=registry, mode="w", encoding="utf-8", delete=False) as handle:
                stage = Path(handle.name)
                json.dump(state, handle, sort_keys=True)
                handle.flush()
                os.fsync(handle.fileno())
            stage.replace(index)
        finally:
            if stage:
                stage.unlink(missing_ok=True)
    return output

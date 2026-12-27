"""Exercise a single synthetic order in a temporary SQLite database."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
from threading import Barrier, BrokenBarrierError

from engine import evaluate, valid_name

TRANSITIONS = {"created": ["paid"], "paid": ["shipped"], "shipped": []}
WORKERS = 4


def initialize(db):
    # This sample has one order and each business step can occur only once.
    db.executescript("""
        CREATE TABLE effects (
            sequence INTEGER PRIMARY KEY,
            event_id TEXT NOT NULL UNIQUE,
            target TEXT NOT NULL UNIQUE CHECK (target IN ('paid', 'shipped'))
        );
        CREATE TABLE attempts (
            sequence INTEGER PRIMARY KEY,
            event_id TEXT NOT NULL,
            target TEXT NOT NULL,
            outcome TEXT NOT NULL,
            state TEXT NOT NULL
        );
    """)


def current_state(db):
    row = db.execute("SELECT target FROM effects ORDER BY sequence DESC LIMIT 1").fetchone()
    return row[0] if row else "created"


def receive(db, event_id, target):
    """Record a delivery and any business effect in the same writer transaction."""
    if not valid_name(event_id) or target not in ("paid", "shipped"):
        raise ValueError("expected an event ID and a payment or shipment target")
    with db:
        # Serialize before reading state, including across independent connections.
        db.execute("BEGIN IMMEDIATE")
        state = current_state(db)
        previous = db.execute("SELECT target FROM effects WHERE event_id = ?", (event_id,)).fetchone()
        if previous:
            outcome = "duplicate" if previous[0] == target else "id_conflict"
        elif target not in TRANSITIONS[state]:
            outcome = "invalid_transition"
        else:
            db.execute("INSERT INTO effects(event_id, target) VALUES (?, ?)", (event_id, target))
            state = target
            outcome = "applied"
        db.execute("INSERT INTO attempts(event_id, target, outcome, state) VALUES (?, ?, ?, ?)",
                   (event_id, target, outcome, state))
    return outcome


def read_evidence(db):
    """Read actual transaction order independently of thread completion order."""
    with db:
        db.execute("BEGIN")
        deliveries = [
            {"event_id": event, "target": target, "outcome": outcome,
             "accepted": outcome == "applied", "state": state}
            for event, target, outcome, state in db.execute(
                "SELECT event_id, target, outcome, state FROM attempts ORDER BY sequence")
        ]
        effects = [{"event_id": event, "state": state} for event, state in db.execute(
            "SELECT event_id, target FROM effects ORDER BY sequence")]
        return {"schema_version": 1, "initial": "created", "transitions": TRANSITIONS,
                "deliveries": deliveries, "effects": effects, "final_state": current_state(db)}


def check_demo(evidence):
    """Also catch a receiver that returned safe rejections but missed required work."""
    findings = evaluate(evidence, None)
    expected = [{"event_id": "pay", "state": "paid"}, {"event_id": "ship", "state": "shipped"}]
    if evidence["effects"] != expected or evidence["final_state"] != "shipped":
        findings.append({"code": "unexpected_business_outcome"})
    attempts = [(row["event_id"], row["target"], row["outcome"]) for row in evidence["deliveries"]]
    if attempts != [
        ("ship", "shipped", "invalid_transition"),
        ("pay", "paid", "applied"),
        ("pay", "paid", "duplicate"),
        ("pay", "shipped", "id_conflict"),
        ("ship", "shipped", "applied"),
        *[("ship", "shipped", "duplicate")] * (WORKERS - 1),
        ("late", "paid", "invalid_transition"),
    ]:
        findings.append({"code": "unexpected_delivery_outcome"})
    return findings


def run_demo():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "order.sqlite"
        with closing(sqlite3.connect(path)) as db:
            initialize(db)
            receive(db, "ship", "shipped")  # Too early. The ID remains eligible for retry.
            receive(db, "pay", "paid")      # Discard the acknowledgement after commit.
        with closing(sqlite3.connect(path)) as db:
            receive(db, "pay", "paid")
            receive(db, "pay", "shipped")

        ready = Barrier(WORKERS, timeout=5)

        def retry_shipment():
            with closing(sqlite3.connect(path, timeout=5)) as worker:
                ready.wait()
                return receive(worker, "ship", "shipped")

        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futures = [pool.submit(retry_shipment) for _ in range(WORKERS)]
            for future in futures:
                future.result()

        with closing(sqlite3.connect(path)) as db:
            receive(db, "late", "paid")
            evidence = read_evidence(db)
    findings = check_demo(evidence)
    return {**evidence, "status": "findings" if findings else "ok", "findings": findings}


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        report = run_demo()
    except (OSError, sqlite3.Error, BrokenBarrierError):
        print(json.dumps({"status": "receiver_error", "findings": []}))
        return 2
    print(json.dumps(report, sort_keys=True))
    return int(bool(report["findings"]))


if __name__ == "__main__":
    raise SystemExit(main())

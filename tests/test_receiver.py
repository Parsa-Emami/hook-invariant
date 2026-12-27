import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from receiver import check_demo, initialize, read_evidence, receive, run_demo

ROOT = Path(__file__).resolve().parents[1]


class ReceiverTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        initialize(self.db)

    def test_reordered_event_can_be_retried_after_its_prerequisite(self):
        self.assertEqual(receive(self.db, "ship", "shipped"), "invalid_transition")
        before = read_evidence(self.db)
        self.assertEqual(before["effects"], [])
        self.assertEqual(before["final_state"], "created")
        self.assertEqual(receive(self.db, "pay", "paid"), "applied")
        self.assertEqual(receive(self.db, "ship", "shipped"), "applied")
        self.assertEqual(receive(self.db, "late", "paid"), "invalid_transition")
        self.assertEqual(receive(self.db, "pay", "paid"), "duplicate")
        after = read_evidence(self.db)
        self.assertEqual([row["state"] for row in after["deliveries"]],
                         ["created", "paid", "shipped", "shipped", "shipped"])
        self.assertEqual(len(after["effects"]), 2)

    def test_reused_id_cannot_authorize_an_otherwise_valid_transition(self):
        receive(self.db, "pay", "paid")
        self.assertEqual(receive(self.db, "pay", "shipped"), "id_conflict")
        self.assertEqual(read_evidence(self.db)["final_state"], "paid")
        self.assertEqual(receive(self.db, "ship", "shipped"), "applied")

    def test_database_enforces_event_and_business_uniqueness_separately(self):
        receive(self.db, "pay", "paid")
        for event, target in [("pay", "shipped"), ("another", "paid")]:
            with self.subTest(event=event), self.assertRaises(sqlite3.IntegrityError), self.db:
                self.db.execute("INSERT INTO effects(event_id, target) VALUES (?, ?)", (event, target))
        self.assertEqual(read_evidence(self.db)["effects"], [{"event_id": "pay", "state": "paid"}])

    def test_journal_failure_rolls_back_the_business_effect(self):
        self.db.execute("""CREATE TEMP TRIGGER fail_attempt BEFORE INSERT ON attempts
                           BEGIN SELECT RAISE(ABORT, 'journal failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            receive(self.db, "pay", "paid")
        self.assertEqual(read_evidence(self.db)["effects"], [])
        self.assertEqual(read_evidence(self.db)["deliveries"], [])

    def test_invalid_event_never_touches_the_journal(self):
        for event, target in [(" ", "paid"), (True, "paid"), ("pay", "aid"), ("pay", None)]:
            with self.subTest(event=event, target=target), self.assertRaises(ValueError):
                receive(self.db, event, target)
        self.assertEqual(read_evidence(self.db)["deliveries"], [])

    def test_process_restart_after_commit_but_before_ack(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "order.sqlite"
            for code in [
                "initialize(db); receive(db, 'pay', 'paid'); os._exit(0)",
                "print(receive(db, 'pay', 'paid')); db.close()",
            ]:
                result = subprocess.run([
                    sys.executable, "-c",
                    "import os, sqlite3, sys; from receiver import initialize, receive; "
                    "db = sqlite3.connect(sys.argv[1]); " + code,
                    str(path),
                ], cwd=ROOT, capture_output=True, text=True, timeout=10, check=True)
            self.assertEqual(result.stdout.strip(), "duplicate")
            db = sqlite3.connect(path)
            try:
                evidence = read_evidence(db)
            finally:
                db.close()
        self.assertEqual(evidence["effects"], [{"event_id": "pay", "state": "paid"}])
        self.assertEqual([row["accepted"] for row in evidence["deliveries"]], [True, False])


class DemoTests(unittest.TestCase):
    def test_concurrent_deliveries_apply_once_and_keep_real_order(self):
        report = run_demo()
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["final_state"], "shipped")
        self.assertEqual(report["effects"], [{"event_id": "pay", "state": "paid"},
                                             {"event_id": "ship", "state": "shipped"}])
        self.assertEqual(len(report["deliveries"]), 9)
        retries = report["deliveries"][4:8]
        self.assertEqual([row["outcome"] for row in retries],
                         ["applied", "duplicate", "duplicate", "duplicate"])
        self.assertTrue(all(row["state"] == "shipped" for row in retries))

    def test_missing_effect_and_incomplete_attempt_history_are_findings(self):
        report = run_demo()
        report["effects"].pop()
        report["deliveries"].pop()
        self.assertEqual(check_demo(report), [{"code": "unexpected_business_outcome"},
                                              {"code": "unexpected_delivery_outcome"}])

    def test_cli_is_repeatable_and_its_report_is_valid_checker_input(self):
        with tempfile.TemporaryDirectory() as directory:
            def demo():
                result = subprocess.run([sys.executable, str(ROOT / "receiver.py")], cwd=directory,
                                        capture_output=True, text=True, timeout=15, check=True)
                self.assertEqual(result.stderr, "")
                return result.stdout

            first = demo()
            self.assertEqual(first, demo())
            self.assertEqual(list(Path(directory).iterdir()), [])
            report = json.loads(first)
            self.assertEqual(report["schema_version"], 1)
            self.assertEqual(report["findings"], [])
            path = Path(directory) / "report.json"
            path.write_text(first, encoding="utf-8")
            checked = subprocess.run([sys.executable, str(ROOT / "check.py"), str(path)], cwd=directory,
                                     capture_output=True, text=True, timeout=10, check=True)
        self.assertEqual(json.loads(checked.stdout), {"status": "ok", "findings": []})

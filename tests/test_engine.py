import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from engine import evaluate

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "examples"


def cli(fixture):
    return subprocess.run([sys.executable, str(ROOT / "check.py"), str(fixture)],
                          capture_output=True, text=True, timeout=10, check=False)


class EngineTests(unittest.TestCase):
    def test_pass_fixture(self):
        fixture = FIXTURES / "pass.json"
        self.assertEqual(evaluate(json.loads(fixture.read_text()), fixture), [])

    def test_finding_fixture(self):
        fixture = FIXTURES / "finding.json"
        codes = {item["code"] for item in evaluate(json.loads(fixture.read_text()), fixture)}
        self.assertIn("duplicate_applied", codes)

    def test_malformed_transitions_and_empty_delivery_objects_are_invalid(self):
        data = {"initial": "new", "transitions": {"new": ["paid"]}, "deliveries": []}
        for change in ({"transitions": {"new": "unpaid"}}, {"deliveries": {}},
                       {"transitions": {"unused": [False]}}, {"initial": None}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                evaluate({**data, **change}, None)

    def test_allowed_state_must_match_the_complete_name(self):
        data = {"initial": "new", "transitions": {"new": ["unpaid"]},
                "deliveries": [{"event_id": "e1", "accepted": True, "state": "paid"}]}
        self.assertEqual(evaluate(data, None), [{"code": "invalid_transition", "delivery": 0}])


class CliTests(unittest.TestCase):
    def test_reports_pass(self):
        result = cli(FIXTURES / "pass.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"status": "ok", "findings": []})

    def test_reports_findings(self):
        result = cli(FIXTURES / "finding.json")
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "findings")
        self.assertIn("duplicate_applied", {item["code"] for item in report["findings"]})

    def test_rejects_invalid_json(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / "invalid.json"
            fixture.write_text('{"duplicate": 1, "duplicate": 2}')
            result = cli(fixture)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"status": "invalid_input", "findings": []})

    def test_string_transition_is_invalid_instead_of_approving_a_substring(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "transition.json"
            path.write_text(json.dumps({"initial": "new", "transitions": {"new": "unpaid"},
                                        "deliveries": [{"event_id": "e1", "accepted": True,
                                                        "state": "paid"}]}))
            result = cli(path)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout), {"status": "invalid_input", "findings": []})

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_integrity import check  # noqa: E402
from competition_clock import classify, parse_time, status  # noqa: E402
from final_gate import check_project  # noqa: E402
from project_lib import write_json_atomic  # noqa: E402
from review_report import render  # noqa: E402
from test_infrastructure import make_gate_project  # noqa: E402
from update_state import apply_transition  # noqa: E402


class Round2Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="cumcm-r2-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_final_blocked_with_open_p0(self) -> None:
        make_gate_project(self.tmp)
        (self.tmp / "audit" / "issues.json").write_text(
            json.dumps([{"issue_id": "A-P0", "severity": "P0", "status": "open"}]),
            encoding="utf-8",
        )
        failed = {item["check_id"] for item in check_project(self.tmp) if item["status"] == "FAIL"}
        self.assertIn("audit.p0", failed)
        (self.tmp / "workflow" / "state.json").write_text(
            json.dumps({"state": "FINAL", "invalidated_artifacts": [], "subproblems": {"Q1": {"status": "answered"}}}),
            encoding="utf-8",
        )
        errors = check(self.tmp)
        self.assertTrue(any("unresolved P0" in item for item in errors))

    def test_final_blocked_without_compliance_snapshot(self) -> None:
        make_gate_project(self.tmp)
        (self.tmp / "compliance" / "rules" / "current.json").unlink()
        failed = {item["check_id"] for item in check_project(self.tmp) if item["status"] == "FAIL"}
        self.assertIn("compliance.snapshot", failed)
        (self.tmp / "workflow" / "state.json").write_text(
            json.dumps({"state": "FINAL", "invalidated_artifacts": [], "subproblems": {"Q1": {"status": "answered"}}}),
            encoding="utf-8",
        )
        errors = check(self.tmp)
        self.assertTrue(any("blocked compliance" in item for item in errors))

    def test_experiment_missing_output_is_unavailable(self) -> None:
        data = self.tmp / "data.csv"
        data.write_text("x\n1\n", encoding="utf-8")
        (self.tmp / "requirements.txt").write_text("jsonschema>=4.0\n", encoding="utf-8")
        write_json_atomic(self.tmp / "experiments" / "registry.json", [])
        result = subprocess.run(
            [
                sys.executable, str(REPO / "scripts" / "run_experiment.py"),
                "--root", str(self.tmp), "--question-id", "Q1", "--model", "baseline",
                "--dataset", "data.csv", "--output", "results/missing.csv", "--",
                sys.executable, "-c", "print('ran')",
            ],
            check=False, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        payload = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(payload["status"], "unavailable")
        registry = json.loads((self.tmp / "experiments" / "registry.json").read_text(encoding="utf-8"))
        self.assertEqual(registry[0]["status"], "unavailable")
        self.assertEqual(registry[0]["metrics"], {})

    def test_clock_and_task_classes(self) -> None:
        start = datetime(2026, 9, 6, 8, 0, tzinfo=timezone(timedelta(hours=8)))
        write_json_atomic(self.tmp / "logs" / "competition_clock.json", {
            "competition_start": start.isoformat(),
            "competition_deadline": (start + timedelta(hours=72)).isoformat(),
            "timezone": "+08:00",
            "configured": True,
        })
        clock = status(self.tmp, now=start + timedelta(hours=70))
        self.assertEqual(clock["mode"], "FINAL_LOCKDOWN")
        self.assertEqual(classify(1, 1, True, 1.0), "ABANDON")
        self.assertEqual(classify(4, 1, False, 40.0), "HIGH_VALUE")
        parse_time(start.isoformat())

    def test_review_report_rejects_invented_official_score(self) -> None:
        scorecard = {
            "status": "draft",
            "dimensions": {name: "UNKNOWN" for name in (
                "problem_understanding", "assumptions", "model_appropriateness", "mathematical_rigor",
                "model_originality", "implementation_credibility", "baseline_quality", "validation_quality",
                "sensitivity_robustness", "result_usefulness", "visualization_quality", "paper_structure",
                "clarity", "evidence_traceability", "reproducibility", "references", "compliance",
            )},
            "findings": [{
                "finding_id": "F1", "dimension": "validation_quality", "strength": "baseline exists",
                "weakness": "no robustness", "expected_award_impact": "UNKNOWN",
                "recommended_remediation": "run robustness", "destination_skill": "cumcm-data-experiment",
                "verification_method": "re-run", "evidence": ["experiments/registry.json"],
                "severity": "P1", "criterion_class": "INTERNAL_HEURISTIC", "source_ids": [],
                "status": "open",
            }],
            "top_three": ["F1"],
            "official_score": 95,
        }
        shutil.copytree(REPO / "schemas", self.tmp / "schemas")
        with self.assertRaises(ValueError):
            render(self.tmp, scorecard)
        scorecard["official_score"] = None
        render(self.tmp, scorecard)
        self.assertTrue((self.tmp / "review" / "reviewer_report.md").is_file())

    def test_gate_blocks_missing_framing_artifacts(self) -> None:
        write_json_atomic(self.tmp / "workflow" / "state.json", {"state": "PROBLEM_RECEIVED", "history": []})
        shutil.copyfile(REPO / "workflow" / "stage_gates.json", self.tmp / "workflow" / "stage_gates.json")
        write_json_atomic(self.tmp / "workflow" / "human_reviews.json", [])
        with self.assertRaises(ValueError):
            apply_transition(self.tmp, "PROBLEM_FRAMED", "test", "tester", [], [])


if __name__ == "__main__":
    unittest.main()

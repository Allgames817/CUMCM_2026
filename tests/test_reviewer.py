from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from reviewer import load_rubric, review_project  # noqa: E402


class ReviewerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        rubric_target = self.root / "knowledge/rubric/reviewer_rubric.yaml"
        rubric_target.parent.mkdir(parents=True)
        shutil.copyfile(
            REPO / "knowledge/rubric/reviewer_rubric.yaml", rubric_target
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_rubric_is_internal_nonofficial_and_totals_100(self) -> None:
        rubric = load_rubric(
            self.root / "knowledge/rubric/reviewer_rubric.yaml"
        )
        self.assertEqual(rubric["status"], "INTERNAL")
        self.assertFalse(rubric["official"])
        self.assertEqual(set(rubric["categories"]), set("ABCDEFGHIJ"))
        self.assertEqual(
            sum(item["points"] for item in rubric["categories"].values()), 100
        )
        self.assertEqual(
            set(rubric["modes"]),
            {"FAST_SCREEN", "DEEP_REVIEW", "RED_TEAM"},
        )

    def test_explicit_text_and_json_math_errors_trigger_p0_veto(self) -> None:
        text = self.root / "models/model.md"
        text.parent.mkdir(parents=True)
        text.write_text("推导中明确写出 2 + 2 = 5。\n", encoding="utf-8")
        registry = self.root / "paper/model_registry.json"
        registry.parent.mkdir(parents=True)
        registry.write_text(
            json.dumps(
                {
                    "model_id": "M1",
                    "explicit_math_error": True,
                    "note": "synthetic test fixture",
                }
            ),
            encoding="utf-8",
        )

        result = review_project(self.root, mode="DEEP_REVIEW")

        self.assertTrue(result["hard_veto"])
        self.assertGreaterEqual(len(result["findings"]), 2)
        self.assertEqual(len(result["reports"]), 4)
        for report in result["reports"]:
            self.assertTrue(Path(report).is_file())
        consensus = (self.root / "audit/reviewer_consensus.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("HARD_VETO", consensus)
        self.assertIn("不代表三个 AI 人格", consensus)

    def test_score_spread_over_12_reports_disagreement(self) -> None:
        issues = [
            {
                "issue_id": "P-A",
                "severity": "P1",
                "category": "A",
                "title": "问题覆盖缺口",
                "status": "open",
            },
            {
                "issue_id": "P-G",
                "severity": "P1",
                "category": "G",
                "title": "证据缺口",
                "status": "open",
            },
            {
                "issue_id": "P-J",
                "severity": "P1",
                "category": "J",
                "title": "溯源缺口",
                "status": "open",
            },
        ]
        path = self.root / "audit/issues.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(issues), encoding="utf-8")

        result = review_project(self.root, mode="RED_TEAM")

        self.assertGreater(result["spread"], 12)
        self.assertEqual(result["status"], "REVIEW_DISAGREEMENT")
        self.assertFalse(result["hard_veto"])


if __name__ == "__main__":
    unittest.main()

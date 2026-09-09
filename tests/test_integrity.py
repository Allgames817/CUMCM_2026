from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from check_integrity import SKILLS, check  # noqa: E402
from generate_ai_disclosure import main as disclosure_main  # noqa: E402
from update_state import canonicalize  # noqa: E402


class IntegrityTests(unittest.TestCase):
    def test_repository_integrity_passes_at_init(self) -> None:
        errors = check(REPO)
        self.assertEqual(errors, [])

    def test_eleven_skills_exist(self) -> None:
        self.assertEqual(len(SKILLS), 11)
        for name in SKILLS:
            self.assertTrue((REPO / ".agents" / "skills" / name / "SKILL.md").is_file())
        for original in (
            "cumcm-problem-framing", "cumcm-model-design", "cumcm-paper-architect",
            "cumcm-audit-debug", "cumcm-retrospective",
        ):
            self.assertIn(original, SKILLS)

    def test_old_state_aliases_resolve(self) -> None:
        self.assertEqual(canonicalize("AUDITING"), "AUDITED")
        self.assertEqual(canonicalize("MODEL_DESIGNED"), "MODEL_CANDIDATES_READY")

    def test_empty_logs_cannot_generate_disclosure(self) -> None:
        argv = sys.argv
        sys.argv = ["generate_ai_disclosure.py", "--root", str(REPO)]
        try:
            self.assertEqual(disclosure_main(), 2)
        finally:
            sys.argv = argv

    def test_no_fake_official_snapshot_in_repo(self) -> None:
        current = REPO / "compliance" / "rules" / "current.json"
        if current.exists():
            snapshot = json.loads(current.read_text(encoding="utf-8"))
            self.assertNotEqual(snapshot.get("human_review_status"), "verified")
            self.assertNotEqual(snapshot.get("verified_by"), "AI")
        from knowledge import retrieve_candidates
        production = retrieve_candidates(REPO, {
            "mechanism": "any",
            "structure": "any",
        })
        self.assertEqual(production, [])


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from knowledge import (  # noqa: E402
    check_card,
    ingest_card,
    ingest_source,
    knowledge_errors,
    retrieve_candidates,
)
from project_lib import write_json_atomic  # noqa: E402


def dump(path: Path, data: dict) -> Path:
    write_json_atomic(path, data)
    return path


def textbook_source(source_id: str = "SRC-BOOK-1", status: str = "verified") -> dict:
    return {
        "source_id": source_id,
        "title": "Fixture textbook",
        "year": "UNKNOWN",
        "publisher": "UNKNOWN",
        "url_or_path": "https://example.invalid/textbook",
        "authority_level": "textbook",
        "competition": "NOT_APPLICABLE",
        "problem": "NOT_APPLICABLE",
        "award_level": "NOT_APPLICABLE",
        "license_or_usage_note": "TEST-ONLY fixture. NOT_FOR_COMPETITION_USE.",
        "content_hash": "UNKNOWN",
        "ingested_at": "UNKNOWN",
        "verified_at": "UNKNOWN",
        "authors": "UNKNOWN",
        "human_review_status": status,
        "source_type": "textbook",
        "schema_version": "2.5",
    }


def official_source(source_id: str = "SRC-OFF-1") -> dict:
    source = textbook_source(source_id, "verified")
    source.update({
        "title": "Fixture official rubric",
        "url_or_path": "https://example.invalid/rubric",
        "authority_level": "official",
        "source_type": "official_rubric",
        "competition": "UNKNOWN",
        "problem": "NOT_APPLICABLE",
        "award_level": "NOT_APPLICABLE",
    })
    return source


def internal_source(source_id: str = "SRC-INT-1") -> dict:
    source = textbook_source(source_id, "verified")
    source.update({
        "title": "Internal retrospective",
        "url_or_path": "https://example.invalid/retro",
        "authority_level": "internal",
        "source_type": "retrospective_internal",
    })
    return source


def theory_card(**overrides) -> dict:
    card = {
        "card_id": "TC-REGRESSION",
        "title": "Regression as a response mapping",
        "model_family": "regression",
        "problem_type": "prediction",
        "problem_types": ["prediction"],
        "mechanism": "An observed response varies with covariates through an estimable mapping.",
        "decision_question": "Is the target a response-to-covariate mapping with checkable residuals?",
        "when_to_use": "When the mechanism is a conditional expectation or similar mapping.",
        "when_not_to_use": "When the mechanism is a constrained allocation or a network flow.",
        "derivation_summary": "Specify the mapping, error assumptions, and estimable parameters.",
        "parameter_estimation": "Least squares or likelihood, as justified by the error model.",
        "computational_complexity": "Ordinary least squares is closed form for a linear mapping.",
        "boundary_conditions": "Requires enough independent observations relative to parameters.",
        "common_misuse": "Choosing regression because the problem statement contains the word predict.",
        "assumptions": ["errors have a stated structure", "covariates are observed"],
        "variables": ["response y", "covariates x"],
        "core_equations": ["y = f(x; theta) + e"],
        "solver_options": ["least_squares"],
        "diagnostics": ["residual plots"],
        "validation_methods": ["hold-out error"],
        "sensitivity_methods": ["coefficient perturbation"],
        "robustness_methods": ["leave-one-out"],
        "failure_modes": ["extrapolation outside the observed support"],
        "related_models": ["time_series_model"],
        "required_data": ["paired observations of y and x"],
        "baseline_options": ["mean predictor"],
        "selection_signals": ["conditional mapping", "observed covariates"],
        "rejection_signals": ["no covariates", "pure allocation mechanism"],
        "source_ids": ["SRC-BOOK-1"],
        "source_anchors": [{
            "source_id": "SRC-BOOK-1",
            "locator_type": "chapter",
            "locator": "3",
        }],
        "supporting_sources": [],
        "confidence": "medium",
        "human_review_status": "pending",
        "schema_version": "2.5",
    }
    card.update(overrides)
    return card


def paper_pattern(**overrides) -> dict:
    card = {
        "card_id": "PP-VALIDATION",
        "source_paper": "UNKNOWN",
        "competition": "NOT_APPLICABLE",
        "year": "UNKNOWN",
        "problem": "NOT_APPLICABLE",
        "award_level": "NOT_APPLICABLE",
        "pattern_type": "validation",
        "pattern": "State the falsifying test before showing the number.",
        "pattern_summary": "Lead with the test that could have rejected the model.",
        "evidence_location": "UNKNOWN",
        "why_effective": "The reader can see what result would have counted as failure.",
        "where_applies": "After a model is estimated and before claims of superiority.",
        "where_not_to_copy": "Do not copy historical metrics or distinctive sentences.",
        "abstraction_level": "structure",
        "problem_types": ["prediction"],
        "figure_roles": ["validation"],
        "source_ids": ["SRC-BOOK-1"],
        "source_anchors": ["chapter 12 validation outline"],
        "confidence": "low",
        "human_review_status": "pending",
        "schema_version": "2.5",
    }
    card.update(overrides)
    return card


def reviewer_case(**overrides) -> dict:
    card = {
        "card_id": "RC-BASELINE",
        "criterion": "A mechanism-preserving baseline is present.",
        "criterion_class": "DERIVED_REVIEW_HEURISTIC",
        "expected_evidence": "A simpler model on the same task with the same metric.",
        "excellent_signal": "Baseline is justified from the mechanism and reported with uncertainty.",
        "acceptable_signal": "A simple comparable baseline exists.",
        "weak_signal": "Only the proposed model is reported.",
        "likely_penalty": "UNKNOWN",
        "likely_quality_impact": "Weakens the claim that the main model was necessary.",
        "remediation": "Add a baseline and compare on the registered metric.",
        "red_flags": ["keyword-only model choice"],
        "severity": "P1",
        "source_ids": ["SRC-BOOK-1"],
        "source_anchors": [{
            "source_id": "SRC-BOOK-1",
            "locator_type": "section",
            "locator": "model comparison",
        }],
        "confidence": "medium",
        "human_review_status": "pending",
        "schema_version": "2.5",
    }
    card.update(overrides)
    return card


class Round25Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="cumcm-r25-"))
        shutil.copytree(REPO / "schemas", self.tmp / "schemas")
        shutil.copytree(REPO / "knowledge" / "taxonomy", self.tmp / "knowledge" / "taxonomy")
        for folder in ("sources", "models", "paper_patterns", "reviewer_cases", "mistakes", "corpus"):
            (self.tmp / "knowledge" / folder).mkdir(parents=True, exist_ok=True)
        write_json_atomic(self.tmp / "knowledge/sources/source_registry.json", [])
        for name in ("textbook_candidates.yaml", "paper_candidates.yaml", "reviewer_source_candidates.yaml"):
            (self.tmp / "knowledge/corpus" / name).write_text(
                "schema_version: \"2.5\"\ncandidates: []\ndemo_candidates: []\n",
                encoding="utf-8",
            )

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def add_source(self, source: dict) -> None:
        dump(self.tmp / "tmp_source.json", source)
        ingest_source(self.tmp, self.tmp / "tmp_source.json")

    def add_card(self, kind: str, card: dict) -> None:
        dump(self.tmp / "tmp_card.json", card)
        ingest_card(self.tmp, kind, self.tmp / "tmp_card.json")

    def test_empty_production_corpus_is_valid(self) -> None:
        self.assertEqual(knowledge_errors(REPO), [])
        self.assertEqual(knowledge_errors(self.tmp), [])

    def test_valid_source_and_draft_theory_card(self) -> None:
        self.add_source(textbook_source())
        self.add_card("theory_card", theory_card())
        self.assertEqual(knowledge_errors(self.tmp), [])
        self.assertTrue((self.tmp / "knowledge/models/TC-REGRESSION.json").is_file())

    def test_canonical_card_may_cite_supporting_sources(self) -> None:
        self.add_source(textbook_source("SRC-BOOK-1"))
        self.add_source(textbook_source("SRC-BOOK-2"))
        self.add_card("theory_card", theory_card(
            supporting_sources=["SRC-BOOK-2"],
            variant_notes="Second source uses a different noise model; same mechanism.",
        ))
        self.assertEqual(knowledge_errors(self.tmp), [])

    def test_derived_heuristic_without_official_source(self) -> None:
        self.add_source(textbook_source())
        self.add_card("reviewer_case", reviewer_case())
        self.assertEqual(knowledge_errors(self.tmp), [])

    def test_theory_card_rejects_nonexistent_source(self) -> None:
        self.add_source(textbook_source())
        with self.assertRaises(ValueError) as ctx:
            check_card(self.tmp, "theory_card", theory_card(source_ids=["SRC-MISSING"]))
        self.assertIn("Unresolved source", str(ctx.exception))

    def test_paper_pattern_rejects_invalid_taxonomy(self) -> None:
        self.add_source(textbook_source())
        with self.assertRaises(ValueError) as ctx:
            check_card(self.tmp, "paper_pattern", paper_pattern(figure_roles=["decorative_hero_image"]))
        self.assertIn("invalid taxonomy", str(ctx.exception))

    def test_official_criterion_requires_verified_official_source(self) -> None:
        self.add_source(textbook_source())
        with self.assertRaises(ValueError) as ctx:
            check_card(self.tmp, "reviewer_case", reviewer_case(
                criterion_class="OFFICIAL_CRITERION",
                human_review_status="verified",
            ))
        self.assertIn("Official criterion", str(ctx.exception))

    def test_high_confidence_central_card_requires_human_review(self) -> None:
        self.add_source(textbook_source())
        with self.assertRaises(ValueError) as ctx:
            check_card(self.tmp, "theory_card", theory_card(
                confidence="high",
                human_review_status="pending",
                central=True,
            ))
        self.assertIn("HIGH-confidence", str(ctx.exception))

    def test_duplicate_knowledge_id(self) -> None:
        self.add_source(textbook_source())
        self.add_card("theory_card", theory_card())
        with self.assertRaises(ValueError) as ctx:
            self.add_card("paper_pattern", paper_pattern(card_id="TC-REGRESSION"))
        self.assertIn("Duplicate card ID", str(ctx.exception))

    def test_canonical_self_reference_and_invalid_reference(self) -> None:
        self.add_source(textbook_source())
        with self.assertRaises(ValueError) as ctx:
            check_card(self.tmp, "theory_card", theory_card(canonical_card_id="TC-REGRESSION"))
        self.assertIn("self-reference", str(ctx.exception))
        with self.assertRaises(ValueError) as ctx:
            check_card(self.tmp, "theory_card", theory_card(canonical_card_id="TC-NO-SUCH"), catalog={})
        self.assertIn("invalid canonical-card reference", str(ctx.exception))

    def test_demo_item_excluded_from_production_index(self) -> None:
        self.add_source(textbook_source())
        self.add_card("theory_card", theory_card(
            card_id="TC-PROD",
            confidence="high",
            human_review_status="verified",
            usage="PRODUCTION",
        ))
        self.add_card("theory_card", theory_card(
            card_id="TC-DEMO",
            usage="DEMO",
            human_review_status="pending",
            confidence="low",
        ))
        matches = retrieve_candidates(self.tmp, {
            "mechanism": "response varies with covariates",
            "structure": "prediction regression mapping",
            "constraints": "",
            "data": "paired observations",
            "kind": "theory_card",
            "problem_types": ["prediction"],
        })
        ids = {item["card_id"] for item in matches}
        self.assertIn("TC-PROD", ids)
        self.assertNotIn("TC-DEMO", ids)
        self.assertTrue(all(item["signals"]["keyword_overlap"] == 0 or item["score"] > item["signals"]["keyword_overlap"] * 0.02 for item in matches))

    def test_missing_source_anchor_rejected(self) -> None:
        self.add_source(textbook_source())
        with self.assertRaises(ValueError):
            check_card(self.tmp, "theory_card", theory_card(source_anchors=[]))

    def test_cli_validate_and_retrieve(self) -> None:
        result = subprocess.run(
            [sys.executable, str(REPO / "scripts/knowledge.py"), "--root", str(self.tmp), "validate"],
            check=False, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("KNOWLEDGE = PASS", result.stdout)
        retrieve = subprocess.run(
            [
                sys.executable, str(REPO / "scripts/knowledge.py"), "--root", str(self.tmp),
                "retrieve", "--mechanism", "allocation under capacity", "--structure", "network_flow",
            ],
            check=False, capture_output=True, text=True,
        )
        self.assertEqual(retrieve.returncode, 0, retrieve.stdout + retrieve.stderr)
        payload = json.loads(retrieve.stdout)
        self.assertEqual(payload["candidates"], [])
        self.assertEqual(payload["mode"], "RETRIEVAL_MODE")


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import csv
import json
import shutil
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
TEMP_ROOT = REPO / "tests" / ".work"
sys.path.insert(0, str(REPO / "scripts"))

from check_ai_review import find_pending  # noqa: E402
from final_gate import REQUIRED_ATTESTATIONS, check_project  # noqa: E402
from project_lib import sha256_file  # noqa: E402
from start_competition import start  # noqa: E402


EXPERIMENT_FIELDS = [
    "experiment_id", "timestamp", "problem_id", "model", "dataset", "dataset_hash",
    "git_commit", "random_seed", "parameters", "command", "environment", "metrics",
    "output_files", "notes", "status", "return_code",
]


def write(path: Path, content: str = "ok\n", binary: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if binary:
        path.write_bytes(content.encode("utf-8"))
    else:
        path.write_text(content, encoding="utf-8")


def make_gate_project(root: Path) -> None:
    now = datetime.now(timezone.utc).isoformat()
    write(root / "data/raw/input.csv", "x,y\n1,2\n")
    write(root / "results/q1.csv", "metric,value\nrmse,0.1\n")
    write(root / "src/q1.py", "print('reproducible')\n")
    write(root / "audit/audit_report.md")
    write(root / "audit/reproducibility_report.md")
    write(root / "audit/compliance_report.md")
    write(root / "audit/issues.json", "[]\n")
    write(root / "logs/ai_usage.jsonl", json.dumps({
        "timestamp": now, "tool": "test", "model": "fixture", "skill": "cumcm-audit-debug",
        "purpose": "fixture", "stage": "AUDITED", "prompt_summary": "fixture",
        "output_summary": "fixture", "human_review_status": "verified", "core_work": False,
        "verification_method": "unit-test fixture",
    }) + "\n")
    snapshot_path = root / "compliance/source_snapshot/test_rules.txt"
    write(snapshot_path, "TEST-ONLY official-host snapshot. NOT_FOR_COMPETITION_USE.\n")
    write(root / "compliance/rules/current.json", json.dumps({
        "snapshot_id": "TEST-SNAP",
        "competition": "CUMCM",
        "official_url": "https://www.mcm.edu.cn/rules",
        "snapshot_path": "compliance/source_snapshot/test_rules.txt",
        "content_hash": sha256_file(snapshot_path),
        "retrieved_at": now,
        "verified_at": now,
        "verified_by": "test-human",
        "source_ids": ["SRC-TEST"],
        "human_review_status": "verified",
        "phase": "pre_contest",
        "requirements": [{"requirement_id": "R1", "anchor": "test", "interpretation": "test fixture only", "artifact_paths": ["paper/ai_usage_statement.md"]}],
    }))
    write(root / "support_materials/AI工具使用详情.md")
    write(root / "support_materials/AI工具使用详情.pdf", "%PDF-1.4\n%%EOF\n", binary=True)
    write(root / "support_materials/manifest.md")
    write(root / "paper/ai_usage_statement.md")
    write(root / "paper/final.pdf", "%PDF-1.4\n%%EOF\n", binary=True)
    write(root / "paper/claim_registry.csv", "claim_id,subproblem,claim_text,claim_type,importance,evidence_files,figure_ids,table_ids,model_ids,equation_ids,assumption_ids,decision_ids,source_code,status,human_review_status\nC1,Q1,Model improves the baseline,result,core,results/q1.csv,,,,,,D-001,src/q1.py,supported,verified\n")
    write(root / "paper/figure_registry.csv", "figure_id,subproblem,claim,source_script,source_data,caption,status\n")
    write(root / "paper/reference_registry.csv", "reference_id,citation_key,title,doi_or_url,verified,verification_source,cited_in\nR1,real2024,Verified source,https://doi.org/10.0000/example,yes,Crossref,Section 2\n")
    state = {"state": "AUDITING", "subproblems": {"Q1": {"status": "answered"}}, "history": []}
    write(root / "workflow/state.json", json.dumps(state))
    config = {
        "require_registered_subproblems": True,
        "allowed_subproblem_status": "answered",
        "require_core_claims": True,
        "official_review_max_age_days": 7,
        "required_support_files": ["support_materials/AI工具使用详情.md", "support_materials/AI工具使用详情.pdf", "support_materials/manifest.md", "paper/ai_usage_statement.md"],
        "final_documents": ["paper/final.pdf"],
        "max_final_document_bytes": 20971520,
    }
    write(root / "workflow/final_gate_config.json", json.dumps(config))
    review = {"official_rules_reviewed": True, "reviewed_at": now, "sources": ["https://www.mcm.edu.cn/rules"]}
    write(root / "workflow/compliance_review.json", json.dumps(review))
    attestations = {key: True for key in REQUIRED_ATTESTATIONS}
    attestations.update({"attested_by": "test-human", "attested_at": now, "evidence": {key: "audit/audit_report.md" for key in REQUIRED_ATTESTATIONS}})
    write(root / "workflow/final_attestations.json", json.dumps(attestations))

    row = {
        "experiment_id": "exp_test", "timestamp": now, "problem_id": "Q1", "model": "baseline",
        "dataset": json.dumps(["data/raw/input.csv"]),
        "dataset_hash": json.dumps({"data/raw/input.csv": sha256_file(root / "data/raw/input.csv")}),
        "git_commit": "TEST", "random_seed": "2026", "parameters": "{}",
        "command": json.dumps(["python", "src/q1.py"]), "environment": "{}", "metrics": "{}",
        "output_files": json.dumps([{"path": "results/q1.csv", "exists": True}]),
        "notes": "", "status": "succeeded", "return_code": "0",
    }
    (root / "logs").mkdir(parents=True, exist_ok=True)
    with (root / "logs/experiment_log.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=EXPERIMENT_FIELDS)
        writer.writeheader()
        writer.writerow(row)


class InfrastructureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = TEMP_ROOT
        make_gate_project(self.root)

    def tearDown(self) -> None:
        pass

    def failures(self) -> set[str]:
        return {item["check_id"] for item in check_project(self.root) if item["status"] == "FAIL"}

    def test_valid_minimal_project_passes(self) -> None:
        self.assertEqual(self.failures(), set())

    def test_simple_prediction_skill_contract(self) -> None:
        skill = (REPO / ".agents/skills/cumcm-problem-framing/SKILL.md").read_text(encoding="utf-8")
        model = (REPO / ".agents/skills/cumcm-model-design/references/model_catalog/regression.md").read_text(encoding="utf-8")
        self.assertIn("Do not select", skill)
        self.assertIn("problem/problem_spec.md", skill)
        self.assertIn("out-of-sample", model)

    def test_multiobjective_card_requires_pareto_validation(self) -> None:
        card = (REPO / ".agents/skills/cumcm-model-design/references/model_catalog/multiobjective.md").read_text(encoding="utf-8")
        self.assertIn("Pareto", card)
        self.assertIn("Dominance checks", card)

    def test_missing_data_hash_change_is_blocked(self) -> None:
        write(self.root / "data/raw/input.csv", "x,y\n1,999\n")
        self.assertIn("reproducibility", self.failures())

    def test_unit_error_p0_is_blocked_and_routed(self) -> None:
        issue = [{"issue_id": "A-UNIT", "severity": "P0", "category": "mathematics", "source_stage": "MODEL_DESIGNED", "route_to": "cumcm-model-design", "status": "open"}]
        write(self.root / "audit/issues.json", json.dumps(issue))
        self.assertIn("audit.p0", self.failures())

    def test_paper_result_mismatch_attestation_blocks(self) -> None:
        path = self.root / "workflow/final_attestations.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["abstract_numbers_match_body"] = False
        write(path, json.dumps(data))
        self.assertIn("attestation.abstract_numbers_match_body", self.failures())

    def test_pending_ai_core_work_is_blocked(self) -> None:
        shutil.copyfile(REPO / "tests/fixtures/pending_ai/ai_usage.jsonl", self.root / "logs/ai_usage.jsonl")
        pending, errors = find_pending(self.root / "logs/ai_usage.jsonl")
        self.assertTrue(pending)
        self.assertFalse(errors)
        self.assertIn("ai.pending", self.failures())

    def test_missing_reference_is_blocked(self) -> None:
        shutil.copyfile(REPO / "tests/fixtures/missing_reference/reference_registry.csv", self.root / "paper/reference_registry.csv")
        self.assertIn("references.verified", self.failures())

    def test_final_gate_blocks_open_key_p1(self) -> None:
        issue = [{"issue_id": "A-P1", "severity": "P1", "key_p1": True, "status": "in_progress"}]
        write(self.root / "audit/issues.json", json.dumps(issue))
        self.assertIn("audit.key_p1", self.failures())

    def test_competition_start_hashes_sources_without_advancing(self) -> None:
        state_path = self.root / "workflow/state.json"
        write(state_path, json.dumps({"state": "INIT", "problem_id": None, "history": []}))
        write(self.root / "data/raw/problem.txt", "official problem text\n")
        manifest = start(self.root, "TEST-A", [Path("data/raw/problem.txt")], "test-human")
        new_state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(new_state["state"], "INIT")
        self.assertEqual(new_state["problem_id"], "TEST-A")
        self.assertEqual(manifest["files"][0]["sha256"], sha256_file(self.root / "data/raw/problem.txt"))


if __name__ == "__main__":
    unittest.main()

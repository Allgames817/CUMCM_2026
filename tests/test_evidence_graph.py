from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from evidence_check import check_evidence_graph  # noqa: E402


class EvidenceGraphTests(unittest.TestCase):
    def make_root(self, root: Path, complete: bool) -> None:
        (root / "paper").mkdir()
        (root / "data" / "raw").mkdir(parents=True)
        (root / "src").mkdir()
        (root / "results").mkdir()
        input_path = root / "data" / "raw" / "input.csv"
        input_path.write_text("x\n1\n", encoding="utf-8")
        (root / "src" / "model.py").write_text("print(1)\n", encoding="utf-8")
        (root / "results" / "q1.csv").write_text("metric,value\nrmse,0.1\n", encoding="utf-8")
        (root / "paper" / "claim_registry.csv").write_text(
            "claim_id,importance\nC1,core\n", encoding="utf-8"
        )
        nodes = [
            {"id": "I1", "type": "input", "path": "data/raw/input.csv"},
            {"id": "E1", "type": "experiment"},
            {"id": "R1", "type": "result", "path": "results/q1.csv"},
            {"id": "C1", "type": "claim", "importance": "core"},
        ]
        edges = [
            {"from": "I1", "to": "E1"},
            {"from": "E1", "to": "R1"},
            {"from": "R1", "to": "C1"},
        ]
        if complete:
            nodes[0]["sha256"] = hashlib.sha256(input_path.read_bytes()).hexdigest()
            nodes.append({"id": "S1", "type": "script", "path": "src/model.py"})
            edges.append({"from": "S1", "to": "E1"})
        (root / "paper" / "evidence_graph.json").write_text(
            json.dumps({"schema_version": 1, "nodes": nodes, "edges": edges}),
            encoding="utf-8",
        )

    def test_complete_critical_claim_chain_passes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_root(root, complete=True)
            self.assertEqual(check_evidence_graph(root), [])

    def test_missing_script_and_input_hash_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_root(root, complete=False)
            codes = {item["code"] for item in check_evidence_graph(root)}
            self.assertIn("CRITICAL_CLAIM_PROVENANCE_INCOMPLETE", codes)
            self.assertIn("CRITICAL_CLAIM_INPUT_HASH_MISSING", codes)


if __name__ == "__main__":
    unittest.main()

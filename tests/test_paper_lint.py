from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from paper_lint import lint_paper  # noqa: E402


class PaperLintTests(unittest.TestCase):
    def test_semantics_numbers_citations_and_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "paper").mkdir()
            (root / "results").mkdir()
            paper = root / "paper" / "manuscript.md"
            paper.write_text(
                "# 摘要\n模型的 RMSE 为 0.82，另有摘要独有结果 9.9。\n"
                "# 模型建立\nTODO：显然该模型保证全局最优。见 Figure 2 和 Table 3。"
                "采用文献 \\cite{missing_key}。\n"
                "# 结果\nRMSE 为 0.82。\n",
                encoding="utf-8",
            )
            result = root / "results" / "metrics.csv"
            result.write_text("metric,value\nRMSE,1.25\n", encoding="utf-8")
            (root / "paper" / "reference_registry.csv").write_text(
                "reference_id,citation_key,title,doi_or_url,verified,verification_source,cited_in\n"
                "R1,known,Real title,https://doi.org/10.1/example,no,,Section 1\n",
                encoding="utf-8",
            )
            (root / "paper" / "figure_registry.csv").write_text(
                "figure_id,caption,source_script,source_data\nF1,Example,s.py,d.csv\n",
                encoding="utf-8",
            )
            issues = lint_paper(root, paper, [result])
            codes = {item["code"] for item in issues}
            self.assertTrue({
                "PAPER_SECTION_MISSING", "ABSTRACT_NUMBER_UNSUPPORTED", "PAPER_RESULT_MISMATCH",
                "CITATION_UNREGISTERED", "CITATION_NEEDS_MANUAL_VERIFICATION",
                "FIGURE_REFERENCE_UNREGISTERED", "TABLE_REFERENCE_UNREGISTERED",
                "PLACEHOLDER_TEXT", "UNSUPPORTED_LANGUAGE",
            }.issubset(codes))
            citation = next(item for item in issues if item["code"] == "CITATION_NEEDS_MANUAL_VERIFICATION")
            self.assertEqual(citation["status"], "NEEDS_MANUAL_VERIFICATION")


if __name__ == "__main__":
    unittest.main()

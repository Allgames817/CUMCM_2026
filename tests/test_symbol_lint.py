from __future__ import annotations

import sys
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from paper_lint import lint_symbols  # noqa: E402


class SymbolLintTests(unittest.TestCase):
    def test_detects_symbol_with_two_meanings(self) -> None:
        issues = lint_symbols("x 表示时间。x 表示距离。y denotes demand; y denotes demand.")
        self.assertIn("SYMBOL_AMBIGUOUS", {item["code"] for item in issues})
        self.assertTrue(any(item["message"].startswith("x ") for item in issues))

    def test_allows_repeated_consistent_definition(self) -> None:
        issues = lint_symbols("x 表示时间。x 表示时间。")
        self.assertFalse(any(item["code"] == "SYMBOL_AMBIGUOUS" for item in issues))


if __name__ == "__main__":
    unittest.main()

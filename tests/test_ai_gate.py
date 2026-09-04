from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


REPO = Path(__file__).resolve().parents[1]
WORK = REPO / "tests" / ".work_ai_gate"
sys.path.insert(0, str(REPO / "scripts"))

from check_ai_review import find_pending  # noqa: E402
from generate_ai_disclosure import generate  # noqa: E402


class AIUsageGateTests(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)
        (WORK / "logs").mkdir(parents=True)

    def tearDown(self) -> None:
        shutil.rmtree(WORK, ignore_errors=True)

    def write_records(self, *records: dict) -> Path:
        path = WORK / "logs" / "ai_usage.jsonl"
        path.write_text(
            "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
            encoding="utf-8",
        )
        return path

    def test_logger_writes_complete_core_record_and_prompt_hash(self) -> None:
        prompt_text = "比较两个模型并给出验证方案"
        command = [
            sys.executable,
            str(REPO / "scripts" / "log_ai_usage.py"),
            "--root", str(WORK),
            "--tool", "Cursor",
            "--provider", "Anysphere",
            "--model", "UNKNOWN",
            "--model-version", "UNKNOWN",
            "--skill", "cumcm-model-design",
            "--purpose", "模型比较",
            "--stage", "MODEL_DESIGNED",
            "--category", "CORE_ANALYSIS",
            "--prompt", prompt_text,
            "--prompt-summary", "比较模型",
            "--output-summary", "建议使用基线与主模型",
            "--files-read", "problem/problem_spec.md",
            "--files-modified", "src/model.py",
            "--ai-suggestion", "使用交叉验证",
            "--adopted", "partial",
            "--unadopted-suggestions", "未采用复杂堆叠",
            "--human-modification", "重写约束",
            "--verification-method", "独立复算",
            "--verification-evidence", "results/check.csv",
        ]
        completed = subprocess.run(command, check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        record = json.loads((WORK / "logs" / "ai_usage.jsonl").read_text(encoding="utf-8"))

        required = {
            "schema_version", "timestamp", "tool", "provider", "model", "model_version",
            "model_confirmation_status", "skill", "purpose", "stage", "category",
            "prompt_summary", "prompt_sha256", "prompt_hash_source", "output_summary",
            "files_read", "files_modified", "ai_suggestion", "adopted",
            "unadopted_suggestions", "human_modification", "verification_method",
            "verification_evidence", "human_review_status", "core_work",
        }
        self.assertTrue(required.issubset(record))
        self.assertEqual(record["prompt_sha256"], hashlib.sha256(prompt_text.encode("utf-8")).hexdigest())
        self.assertEqual(record["category"], "CORE_ANALYSIS")
        self.assertTrue(record["core_work"])
        self.assertEqual(record["model_confirmation_status"], "NEEDS_MANUAL_CONFIRMATION")

    def test_core_analysis_pending_blocks_checker_and_final_gate_hook(self) -> None:
        path = self.write_records({
            "category": "CORE_ANALYSIS",
            "core_work": False,
            "human_review_status": "pending",
            "stage": "MODELING",
            "purpose": "参数估计",
        })
        pending, errors = find_pending(path)
        self.assertFalse(errors)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["category"], "CORE_ANALYSIS")

        final_gate_source = (REPO / "scripts" / "final_gate.py").read_text(encoding="utf-8")
        self.assertIn("pending, ai_errors = find_pending", final_gate_source)
        self.assertIn('"ai.pending"', final_gate_source)

    def test_unknown_non_core_model_requires_confirmation_but_does_not_directly_fail(self) -> None:
        path = self.write_records({
            "category": "LANGUAGE_EDITING",
            "model": "UNKNOWN",
            "model_confirmation_status": "NEEDS_MANUAL_CONFIRMATION",
            "human_review_status": "pending",
            "purpose": "语言润色",
        })
        pending, errors = find_pending(path)
        self.assertEqual((pending, errors), ([], []))
        all_pending, errors = find_pending(path, include_all=True)
        self.assertEqual(len(all_pending), 1)
        self.assertFalse(errors)

    def test_legacy_records_remain_compatible(self) -> None:
        path = self.write_records(
            {"core_work": True, "human_review_status": "pending", "purpose": "legacy core"},
            {"core_work": "false", "human_review_status": "pending", "purpose": "legacy non-core"},
            {"core_work": True, "human_review_status": "verified", "purpose": "reviewed"},
        )
        pending, errors = find_pending(path)
        self.assertFalse(errors)
        self.assertEqual([item["purpose"] for item in pending], ["legacy core"])

    def test_generator_has_ten_items_unadopted_summary_and_no_fake_pdf(self) -> None:
        self.write_records({
            "timestamp": "2026-09-04T12:00:00+08:00",
            "tool": "Cursor",
            "provider": "Anysphere",
            "model": "test-model",
            "model_version": "v1",
            "model_confirmation_status": "CONFIRMED",
            "category": "CODE_ASSISTANCE",
            "purpose": "代码调试",
            "stage": "IMPLEMENTATION",
            "prompt_summary": "定位错误",
            "prompt_sha256": "a" * 64,
            "output_summary": "提出修复",
            "ai_suggestion": "替换循环",
            "adopted": "partial",
            "unadopted_suggestions": ["重写整个模块"],
            "human_modification": "仅修改边界检查",
            "verification_method": "单元测试",
            "verification_evidence": ["results/test.txt"],
            "human_review_status": "verified",
        })
        output = Path("support_materials/AI工具使用详情.md")
        with patch("generate_ai_disclosure.shutil.which", return_value=None):
            markdown, pdf_created, message = generate(WORK, output)

        text = markdown.read_text(encoding="utf-8")
        self.assertTrue(all(f"{number}." in text for number in range(1, 11)))
        self.assertIn("未采纳建议汇总", text)
        self.assertIn("重写整个模块", text)
        self.assertFalse(pdf_created)
        self.assertIn("未生成 PDF", message)
        self.assertFalse(markdown.with_suffix(".pdf").exists())

        declaration = (WORK / "paper" / "ai_usage_declaration.md").read_text(encoding="utf-8")
        compatibility = (WORK / "paper" / "ai_usage_statement.md").read_text(encoding="utf-8")
        self.assertIn("本参赛队在竞赛过程中使用了AI工具，主要用于【代码调试】，详细使用情况见支撑材料。", declaration)
        self.assertIn("论文参考文献之前", declaration)
        self.assertIn("人工确认状态：**待确认**", declaration)
        self.assertEqual(declaration, compatibility)


if __name__ == "__main__":
    unittest.main()

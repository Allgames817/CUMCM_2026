from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from project_lib import ROOT, load_json, now_iso, read_jsonl, sha256_file, write_json_atomic


def safe(value: object) -> str:
    return str(value if value not in (None, "") else "未记录").replace("|", "\\|").replace("\n", " ")


def field(record: dict, new: str, old: str | None = None) -> object:
    if record.get(new) not in (None, ""):
        return record[new]
    if old and record.get(old) not in (None, ""):
        return record[old]
    return "UNKNOWN"


def snapshot_ok(root: Path) -> tuple[bool, str, dict | None]:
    snapshot = load_json(root / "compliance" / "rules" / "current.json")
    if not isinstance(snapshot, dict):
        return False, "BLOCKED_PENDING_RULE_VERIFICATION", None
    if snapshot.get("human_review_status") != "verified":
        return False, "BLOCKED_PENDING_RULE_VERIFICATION", snapshot
    if snapshot.get("official_url") and "mcm.edu.cn" not in str(snapshot.get("official_url")):
        return False, "official snapshot host is not mcm.edu.cn", snapshot
    path = snapshot.get("snapshot_path")
    if path:
        local = root / path
        if not local.is_file():
            return False, "rule snapshot file missing", snapshot
        if snapshot.get("content_hash") not in {None, "UNKNOWN", sha256_file(local)}:
            return False, "rule snapshot hash mismatch", snapshot
    return True, "verified", snapshot


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate the human-reviewable AI usage details Markdown.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=Path("support_materials/AI工具使用详情.md"))
    args = parser.parse_args()
    root = args.root.resolve()
    ok, message, snapshot = snapshot_ok(root)
    if not ok:
        print(f"AI_DISCLOSURE = FAIL: {message}")
        write_json_atomic(root / "compliance" / "ai_usage" / "status.json", {
            "status": message, "generated_at": now_iso(),
        })
        return 2

    log_path = root / "logs" / "ai_usage.jsonl"
    if not log_path.is_file():
        print("AI_DISCLOSURE = FAIL: logs/ai_usage.jsonl does not exist")
        return 2
    try:
        records = [record for _, record in read_jsonl(log_path)]
    except json.JSONDecodeError as exc:
        print(f"AI_DISCLOSURE = FAIL: invalid AI log: {exc}")
        return 2
    if not records:
        print("AI_DISCLOSURE = FAIL: empty logs cannot generate a disclosure or a no-AI declaration")
        return 2

    counts = Counter(record.get("human_review_status", "invalid") for record in records)
    lines = [
        "# AI 工具使用详情", "",
        f"> 生成时间：{now_iso()}。来源：`logs/ai_usage.jsonl`（sha256 `{sha256_file(log_path)}`）。规则快照：`{snapshot.get('snapshot_id')}`。本文件必须由参赛队人工核对，并按当届已核验规则导出。", "",
        "## 汇总", "",
        f"- 记录数：{len(records)}", f"- 已核验：{counts['verified']}", f"- 待核验：{counts['pending']}", f"- 已拒绝：{counts['rejected']}", "",
        "本仓库有 AI 辅助记录，不得从空日志推断“未使用 AI”。", "",
    ]
    for index, record in enumerate(records, 1):
        lines.extend([
            f"## 记录 {index}", "",
            f"- 交互 ID：{safe(field(record, 'interaction_id'))}",
            f"- 时间：{safe(record.get('timestamp'))}",
            f"- 工具/模型：{safe(field(record, 'model_or_tool', 'model'))} / {safe(record.get('tool', 'UNKNOWN'))}",
            f"- Skill/阶段：{safe(record.get('skill'))} / {safe(record.get('stage'))}",
            f"- 任务：{safe(field(record, 'task', 'purpose'))}",
            f"- 输入摘要：{safe(field(record, 'input_summary', 'prompt_summary'))}",
            f"- 回复摘要：{safe(record.get('output_summary'))}",
            f"- AI 建议：{safe(record.get('ai_suggestion', 'UNKNOWN'))}",
            f"- 采纳情况：{safe(field(record, 'accepted_rejected_modified', 'adopted'))}",
            f"- 人工修改：{safe(field(record, 'human_correction', 'human_modification'))}",
            f"- 核验方法：{safe(record.get('verification_method'))}",
            f"- 人工审查状态：{safe(record.get('human_review_status'))}",
            f"- 受影响文件：{safe(', '.join(record.get('files_affected') or record.get('files_modified', [])))}", "",
        ])
    lines.extend(["## 人工签核", "", "- [ ] 日志完整，无隐藏的核心 AI 使用", "- [ ] 所有核心记录均为 `verified` 或 `rejected`", "- [ ] 正文对应位置已按当届已核验规则标注", "- [ ] 输出格式以已核验规则为准，不以本仓库历史默认值为准", ""])
    output = args.output if args.output.is_absolute() else root / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8")
    copy = root / "compliance" / "ai_usage" / "disclosure.md"
    copy.parent.mkdir(parents=True, exist_ok=True)
    copy.write_text("\n".join(lines), encoding="utf-8")
    write_json_atomic(root / "compliance" / "ai_usage" / "status.json", {
        "status": "DRAFT_PENDING_HUMAN_REVIEW",
        "generated_at": now_iso(),
        "log_hash": sha256_file(log_path),
        "snapshot_id": snapshot.get("snapshot_id"),
        "interaction_ids": [field(record, "interaction_id") for record in records],
    })
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

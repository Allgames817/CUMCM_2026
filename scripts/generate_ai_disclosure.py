from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from project_lib import ROOT, now_iso, read_jsonl


def safe(value: object) -> str:
    return str(value if value not in (None, "") else "未记录").replace("|", "\\|").replace("\n", " ")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate the human-reviewable AI usage details Markdown.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=Path("support_materials/AI工具使用详情.md"))
    args = parser.parse_args()
    root = args.root.resolve()
    records = []
    try:
        records = [record for _, record in read_jsonl(root / "logs" / "ai_usage.jsonl")]
    except json.JSONDecodeError as exc:
        print(f"Invalid AI log: {exc}")
        return 2

    counts = Counter(record.get("human_review_status", "invalid") for record in records)
    lines = [
        "# AI 工具使用详情", "",
        f"> 生成时间：{now_iso()}。来源：`logs/ai_usage.jsonl`。本文件必须由参赛队人工核对，并按当届官方要求转换为同名 PDF。", "",
        "## 汇总", "",
        f"- 记录数：{len(records)}", f"- 已核验：{counts['verified']}", f"- 待核验：{counts['pending']}", f"- 已拒绝：{counts['rejected']}", "",
    ]
    if not records:
        lines.extend(["当前日志中没有竞赛解题阶段的 AI 使用记录。若正式比赛中使用 AI，必须先记录再生成本文件；若完全未使用，按官网规定在论文中作未使用声明。", ""])
    else:
        for index, record in enumerate(records, 1):
            lines.extend([
                f"## 记录 {index}", "",
                f"- 时间：{safe(record.get('timestamp'))}",
                f"- 工具/模型：{safe(record.get('tool'))} / {safe(record.get('model'))}",
                f"- Skill/阶段：{safe(record.get('skill'))} / {safe(record.get('stage'))}",
                f"- 用途：{safe(record.get('purpose'))}",
                f"- 重要提示方式摘要：{safe(record.get('prompt_summary'))}",
                f"- 回复摘要：{safe(record.get('output_summary'))}",
                f"- AI 建议：{safe(record.get('ai_suggestion'))}",
                f"- 采纳情况：{safe(record.get('adopted'))}",
                f"- 人工修改：{safe(record.get('human_modification'))}",
                f"- 核验方法：{safe(record.get('verification_method'))}",
                f"- 人工审查状态：{safe(record.get('human_review_status'))}",
                f"- 读取文件：{safe(', '.join(record.get('files_read', [])))}",
                f"- 修改文件：{safe(', '.join(record.get('files_modified', [])))}", "",
            ])
    lines.extend(["## 人工签核", "", "- [ ] 日志完整，无隐藏的核心 AI 使用", "- [ ] 所有核心记录均为 `verified` 或 `rejected`", "- [ ] 正文对应位置已按当届规则标注", "- [ ] 参考文献中的 AI 工具条目完整", "- [ ] 已转换并检查 `AI工具使用详情.pdf`", ""])
    output = args.output if args.output.is_absolute() else root / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

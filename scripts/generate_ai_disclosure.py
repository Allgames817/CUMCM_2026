from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path

from project_lib import ROOT, now_iso, read_jsonl


OFFICIAL_SOURCE = "https://www.mcm.edu.cn/html_cn/node/fef94648f2836ab6cc81586f4c38512b.html"
NO_AI_STATEMENT = "本参赛队在竞赛过程中未使用任何AI工具。"
USED_AI_TEMPLATE = "本参赛队在竞赛过程中使用了AI工具，主要用于【{purposes}】，详细使用情况见支撑材料。"


def safe(value: object) -> str:
    return str(value if value not in (None, "") else "未记录").replace("|", "\\|").replace("\n", " ")


def values(record: dict, *keys: str, default: object = None) -> object:
    for key in keys:
        if record.get(key) not in (None, "", []):
            return record[key]
    return default


def as_list(value: object) -> list[str]:
    if value in (None, ""):
        return []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    return [item.strip() for item in str(value).split(",") if item.strip()]


def adoption_text(value: object) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    normalized = str(value if value is not None else "未记录").strip().lower()
    return {"true": "yes", "false": "no"}.get(normalized, normalized)


def record_category(record: dict) -> str:
    if record.get("category"):
        return str(record["category"])
    return "CORE_ANALYSIS" if record.get("core_work", True) else "OTHER"


def load_records(path: Path) -> list[dict]:
    try:
        return [record for _, record in read_jsonl(path)]
    except (json.JSONDecodeError, OSError):
        raise


def detail_markdown(records: list[dict]) -> str:
    counts = Counter(str(record.get("human_review_status", "invalid")).lower() for record in records)
    lines = [
        "# AI 工具使用详情", "",
        f"> 生成时间：{now_iso()}。唯一数据来源：`logs/ai_usage.jsonl`。本文件是待人工复核的支撑材料；不得据此推断日志未记录的交互。", "",
        "## 汇总", "",
        f"- 记录数：{len(records)}",
        f"- 已核验：{counts['verified']}",
        f"- 待核验：{counts['pending']}",
        f"- 已拒绝：{counts['rejected']}",
        "",
    ]
    if not records:
        lines.extend([
            "当前日志中没有 AI 使用记录。正式提交前须由参赛队确认这确实表示竞赛过程中未使用任何 AI 工具。",
            "",
        ])
    else:
        for index, record in enumerate(records, 1):
            files_read = ", ".join(as_list(values(record, "files_read", default=[])))
            files_modified = ", ".join(as_list(values(record, "files_modified", default=[])))
            evidence = ", ".join(as_list(values(record, "verification_evidence", "evidence", default=[])))
            unadopted = ", ".join(as_list(values(record, "unadopted_suggestions", "rejected_suggestions", default=[])))
            lines.extend([
                f"## 记录 {index}", "",
                f"1. **工具名称**：{safe(values(record, 'tool', 'tool_name'))}",
                f"2. **提供方**：{safe(values(record, 'provider', 'developer'))}",
                f"3. **版本或型号**：{safe(values(record, 'model_version', 'version', 'model'))}（模型：{safe(record.get('model'))}；确认状态：{safe(record.get('model_confirmation_status'))}）",
                f"4. **使用时间**：{safe(record.get('timestamp'))}",
                f"5. **类别、目的与环节**：{safe(record_category(record))}；{safe(record.get('purpose'))}；{safe(record.get('stage'))}",
                f"6. **主要提示方式与过程**：{safe(record.get('prompt_summary'))}（SHA256：{safe(record.get('prompt_sha256'))}）",
                f"7. **AI 输出与建议摘要**：{safe(values(record, 'output_summary', 'response_summary'))}；{safe(record.get('ai_suggestion'))}",
                f"8. **采纳与未采纳情况**：{safe(adoption_text(record.get('adopted')))}；未采纳建议：{safe(unadopted)}",
                f"9. **人工修改情况**：{safe(record.get('human_modification'))}",
                f"10. **人工核验情况**：方法={safe(record.get('verification_method'))}；证据={safe(evidence)}；审查状态={safe(record.get('human_review_status'))}",
                f"- 读取文件：{safe(files_read)}",
                f"- 修改文件：{safe(files_modified)}",
                "",
            ])
    unadopted_items: list[str] = []
    for index, record in enumerate(records, 1):
        items = as_list(values(record, "unadopted_suggestions", "rejected_suggestions", default=[]))
        if adoption_text(record.get("adopted")) == "no" and not items and record.get("ai_suggestion"):
            items = [str(record["ai_suggestion"])]
        unadopted_items.extend(f"- 记录 {index}：{safe(item)}" for item in items)
    lines.extend(["## 未采纳建议汇总", ""])
    lines.extend(unadopted_items or ["- 无已记录的未采纳建议。"])
    lines.extend([
        "",
        "## 人工签核", "",
        "- [ ] 日志完整，无隐藏的 AI 使用",
        "- [ ] 所有 `CORE_ANALYSIS` 记录均为 `verified` 或 `rejected`",
        "- [ ] 所有 `NEEDS_MANUAL_CONFIRMATION` 模型名称、提供方及版本均已人工确认",
        "- [ ] 上述 10 项内容及未采纳建议均与真实交互一致",
        "- [ ] `AI工具使用详情.pdf` 由真实转换工具成功生成并完成视觉检查",
        "",
    ])
    return "\n".join(lines)


def declaration_markdown(records: list[dict]) -> str:
    if records:
        purposes = "、".join(dict.fromkeys(
            str(record.get("purpose", "")).strip() for record in records if str(record.get("purpose", "")).strip()
        )) or "待人工补充实际用途"
        statement = USED_AI_TEMPLATE.format(purposes=purposes)
    else:
        statement = NO_AI_STATEMENT
    return "\n".join([
        "# AI工具使用声明",
        "",
        statement,
        "",
        "> 目标位置：论文参考文献之前。",
        f"> 依据：全国大学生数学建模竞赛《人工智能工具使用规定（2026年试行）》：{OFFICIAL_SOURCE}",
        "> 人工确认状态：**待确认**。参赛队须核对日志完整性、实际用途及最终排版位置后勾选。",
        "",
        "- [ ] 已由参赛队人工确认上述声明与实际情况完全一致",
        "",
    ])


def try_pdf(markdown_path: Path, pdf_path: Path) -> tuple[bool, str]:
    converter = shutil.which("pandoc")
    if not converter:
        return False, "未找到 pandoc；未生成 PDF"
    try:
        result = subprocess.run(
            [converter, str(markdown_path), "-o", str(pdf_path)],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        return False, f"pandoc 无法执行；未生成 PDF：{exc}"
    valid = result.returncode == 0 and pdf_path.is_file() and pdf_path.read_bytes()[:5] == b"%PDF-"
    if valid:
        return True, f"已使用 {converter} 生成 PDF"
    if pdf_path.exists():
        pdf_path.unlink()
    detail = (result.stderr or result.stdout or f"exit={result.returncode}").strip()
    return False, f"pandoc 转换失败；未保留 PDF：{detail}"


def generate(root: Path, output: Path, pdf_output: Path | None = None) -> tuple[Path, bool, str]:
    root = root.resolve()
    records = load_records(root / "logs" / "ai_usage.jsonl")
    output = output if output.is_absolute() else root / output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(detail_markdown(records), encoding="utf-8")

    declaration = root / "paper" / "ai_usage_declaration.md"
    compatibility = root / "paper" / "ai_usage_statement.md"
    declaration.parent.mkdir(parents=True, exist_ok=True)
    content = declaration_markdown(records)
    declaration.write_text(content, encoding="utf-8")
    compatibility.write_text(content, encoding="utf-8")

    pdf_output = pdf_output or output.with_suffix(".pdf")
    pdf_output = pdf_output if pdf_output.is_absolute() else root / pdf_output
    pdf_output.parent.mkdir(parents=True, exist_ok=True)
    pdf_created, message = try_pdf(output, pdf_output)
    return output, pdf_created, message


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate human-reviewable AI disclosure artifacts.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=Path("support_materials/AI工具使用详情.md"))
    parser.add_argument("--pdf-output", type=Path)
    args = parser.parse_args()

    try:
        output, pdf_created, message = generate(args.root, args.output, args.pdf_output)
    except (json.JSONDecodeError, OSError) as exc:
        print(f"Invalid AI log or output path: {exc}")
        return 2
    print(json.dumps({
        "markdown": str(output),
        "declaration": str(args.root.resolve() / "paper" / "ai_usage_declaration.md"),
        "compatibility_statement": str(args.root.resolve() / "paper" / "ai_usage_statement.md"),
        "pdf_created": pdf_created,
        "pdf_message": message,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

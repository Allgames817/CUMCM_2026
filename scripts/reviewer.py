from __future__ import annotations

import argparse
import json
import operator
import re
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from project_lib import ROOT


READABLE_SUFFIXES = {".md", ".txt", ".csv", ".json", ".yaml", ".yml"}
SKIP_PARTS = {".git", ".idea", "__pycache__", ".pytest_cache"}
GENERATED_REPORTS = {
    "reviewer_A.md",
    "reviewer_B.md",
    "reviewer_C.md",
    "reviewer_consensus.md",
}
EXPLICIT_MARKERS = re.compile(
    r"EXPLICIT[_ -]?MATH(?:EMATICAL)?[_ -]?ERROR|"
    r"MATH(?:EMATICAL)?[_ -]?ERROR\s*[:=]\s*(?:TRUE|YES|P0)|"
    r"显式数学错误|明确数学错误|\[P0\]\s*\[(?:MATH|数学)\]",
    re.IGNORECASE,
)
EQUATION = re.compile(
    r"(?<![\w.])(-?\d+(?:\.\d+)?)\s*([+\-*/^])\s*"
    r"(-?\d+(?:\.\d+)?)\s*=\s*(-?\d+(?:\.\d+)?)(?![\w.])"
)
STRUCTURED_ERROR_KEYS = {
    "explicit_math_error",
    "explicit_mathematical_error",
    "math_error",
    "mathematical_error",
}
CATEGORY_ALIASES = {
    "problem": "A",
    "framing": "A",
    "mathematics": "C",
    "math": "C",
    "data": "D",
    "algorithm": "D",
    "implementation": "D",
    "results": "F",
    "validation": "E",
    "paper": "H",
    "evidence": "F",
    "reproducibility": "I",
    "compliance": "J",
    "provenance": "I",
    "traceability": "I",
}
OPS = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
    "^": operator.pow,
}


@dataclass(frozen=True)
class Finding:
    finding_id: str
    severity: str
    category: str
    title: str
    evidence: str
    route_to: str = "cumcm-model-design"
    verification: str = "修正后重新推导，并以可执行测试或独立计算核验。"


def load_rubric(path: Path) -> dict[str, Any]:
    """Load the JSON-compatible YAML rubric using only the standard library."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("status") != "INTERNAL" or data.get("official") is not False:
        raise ValueError("reviewer rubric must be explicitly INTERNAL and non-official")
    categories = data.get("categories", {})
    if set(categories) != set("ABCDEFGHIJ"):
        raise ValueError("reviewer rubric must define categories A-J")
    if sum(int(item["points"]) for item in categories.values()) != 100:
        raise ValueError("reviewer rubric must total 100 points")
    return data


def _iter_readable_files(root: Path, byte_limit: int) -> Iterable[Path]:
    used = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in READABLE_SUFFIXES:
            continue
        if any(part in SKIP_PARTS for part in path.parts) or path.name in GENERATED_REPORTS:
            continue
        size = path.stat().st_size
        if used + size > byte_limit:
            continue
        used += size
        yield path


def _truthy_error(value: Any) -> bool:
    if value is True:
        return True
    if isinstance(value, str):
        return value.strip().lower() in {"true", "yes", "p0", "open", "error", "invalid"}
    if isinstance(value, dict):
        return _truthy_error(value.get("present")) or _truthy_error(value.get("status"))
    return False


def _walk_json(value: Any, pointer: str = "$") -> Iterable[tuple[str, Any]]:
    if isinstance(value, dict):
        for key, child in value.items():
            child_pointer = f"{pointer}.{key}"
            yield child_pointer, (key, child)
            yield from _walk_json(child, child_pointer)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _walk_json(child, f"{pointer}[{index}]")


def _structured_math_errors(data: Any) -> list[str]:
    hits: list[str] = []
    for pointer, pair in _walk_json(data):
        key, value = pair
        normalized = str(key).strip().lower()
        if normalized in STRUCTURED_ERROR_KEYS and _truthy_error(value):
            hits.append(pointer)
        if normalized == "severity" and str(value).upper() == "P0":
            parent_pointer = pointer.rsplit(".", 1)[0]
            parent = _json_pointer_lookup(data, parent_pointer)
            if isinstance(parent, dict):
                category = str(parent.get("category", "")).lower()
                title = str(parent.get("title", ""))
                if category in {"math", "mathematics", "数学"} or re.search(
                    r"math|equation|unit|dimension|数学|公式|单位|量纲", title, re.I
                ):
                    hits.append(parent_pointer)
    return sorted(set(hits))


def _structured_issues(data: Any, source: str) -> list[Finding]:
    records = data if isinstance(data, list) else [data]
    findings: list[Finding] = []
    for index, item in enumerate(records):
        if not isinstance(item, dict):
            continue
        severity = str(item.get("severity", "")).upper()
        status = str(item.get("status", "open")).lower()
        if severity not in {"P0", "P1", "P2"} or status in {"resolved", "closed"}:
            continue
        raw_category = str(item.get("category", "")).strip()
        category = (
            raw_category
            if raw_category in set("ABCDEFGHIJ")
            else CATEGORY_ALIASES.get(raw_category.lower(), "J")
        )
        findings.append(
            Finding(
                finding_id=str(item.get("issue_id") or f"REV-JSON-{index + 1:03d}"),
                severity=severity,
                category=category,
                title=str(item.get("title") or "结构化登记表中的未解决问题"),
                evidence=f"{source}:$[{index}]",
                route_to=str(item.get("route_to") or "cumcm-audit-debug"),
                verification=str(
                    item.get("verification")
                    or "按登记表修复后，将状态更新为 resolved 并保留核验证据。"
                ),
            )
        )
    return findings


def _json_pointer_lookup(data: Any, pointer: str) -> Any:
    # Pointers are generated internally and keys in registries are expected to be simple.
    current = data
    for token in re.findall(r"\.([^.[]+)|\[(\d+)\]", pointer[1:]):
        key, index = token
        current = current[int(index)] if index else current.get(key)
    return current


def _false_equations(text: str) -> list[str]:
    hits: list[str] = []
    for match in EQUATION.finditer(text):
        left, symbol, right, claimed = match.groups()
        try:
            expected = OPS[symbol](float(left), float(right))
        except (ArithmeticError, OverflowError, ValueError):
            continue
        tolerance = 1e-9 * max(1.0, abs(expected), abs(float(claimed)))
        if abs(expected - float(claimed)) > tolerance:
            hits.append(match.group(0))
    return sorted(set(hits))


def discover_findings(root: Path, mode: str, rubric: dict[str, Any]) -> list[Finding]:
    if mode not in rubric["modes"]:
        raise ValueError(f"unknown review mode: {mode}")
    byte_limit = int(rubric["modes"][mode]["scan_limit_bytes"])
    findings: list[Finding] = []
    seen: set[tuple[str, str]] = set()

    def add(
        title: str,
        evidence: str,
        severity: str = "P0",
        category: str = "B",
        route_to: str = "cumcm-model-design",
        verification: str = "修正后重新推导，并以可执行测试或独立计算核验。",
        finding_id: str | None = None,
    ) -> None:
        key = (title, evidence)
        if key in seen:
            return
        seen.add(key)
        findings.append(
            Finding(
                finding_id=finding_id or f"REV-MATH-{len(findings) + 1:03d}",
                severity=severity,
                category=category,
                title=title,
                evidence=evidence,
                route_to=route_to,
                verification=verification,
            )
        )

    for path in _iter_readable_files(root, byte_limit):
        relative = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        if path.suffix.lower() == ".json":
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                data = None
            if data is not None:
                for item in _structured_issues(data, relative):
                    add(
                        item.title,
                        item.evidence,
                        item.severity,
                        item.category,
                        item.route_to,
                        item.verification,
                        item.finding_id,
                    )
                for pointer in _structured_math_errors(data):
                    add("JSON 登记表声明存在显式数学错误", f"{relative}:{pointer}")
        if EXPLICIT_MARKERS.search(text):
            add("可读文本声明存在显式数学错误", relative)
        for equation in _false_equations(text):
            add(f"显式算术等式不成立：{equation}", relative)
    return findings


def _score_reviewer(
    reviewer_id: str, findings: list[Finding], rubric: dict[str, Any]
) -> tuple[int, dict[str, int]]:
    profile = rubric["reviewers"][reviewer_id]
    focus = set(profile["focus"])
    deductions = rubric["severity_deductions"]
    category_scores = {
        key: int(value["points"]) for key, value in rubric["categories"].items()
    }
    for finding in findings:
        base = int(deductions[finding.severity])
        # Distinct deterministic lenses: focused categories are deliberately
        # stress-tested while non-focus categories still receive a deduction.
        multiplier = 1.75 if finding.category in focus else 0.50
        deduction = max(1, round(base * multiplier))
        category_scores[finding.category] = max(
            0, category_scores[finding.category] - deduction
        )
    return sum(category_scores.values()), category_scores


def _render_reviewer(
    reviewer_id: str,
    mode: str,
    score: int,
    category_scores: dict[str, int],
    findings: list[Finding],
    rubric: dict[str, Any],
) -> str:
    veto = any(item.severity == "P0" for item in findings)
    lines = [
        f"# Reviewer {reviewer_id} — {mode}",
        "",
        f"> {rubric['disclaimer']}",
        f"> {rubric['independence_note']}",
        "",
        f"- 评分通道：{rubric['reviewers'][reviewer_id]['label']}",
        f"- 总分：**{score}/100**",
        f"- 结论：**{'HARD_VETO (P0)' if veto else 'PASS_WITH_REVIEW'}**",
        "",
        "## A–J 评分",
        "",
    ]
    for key, item in rubric["categories"].items():
        lines.append(
            f"- {key}. {item['name']}：{category_scores[key]}/{item['points']}"
        )
    lines.extend(["", "## 发现", ""])
    if not findings:
        lines.append("- 本次自动检查未发现显式问题；这不等于模型已通过人工验证。")
    for item in findings:
        lines.extend(
            [
                f"### {item.finding_id} [{item.severity}] {item.title}",
                f"- 类别：{item.category}",
                f"- 证据：`{item.evidence}`",
                f"- 路由：`{item.route_to}`",
                f"- 核验：{item.verification}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def review_project(
    root: Path,
    mode: str = "DEEP_REVIEW",
    rubric_path: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    rubric_path = rubric_path or root / "knowledge" / "rubric" / "reviewer_rubric.yaml"
    rubric = load_rubric(rubric_path)
    mode = mode.upper()
    findings = discover_findings(root, mode, rubric)
    output_dir = output_dir or root / "audit"
    output_dir.mkdir(parents=True, exist_ok=True)

    scores: dict[str, int] = {}
    for reviewer_id in ("A", "B", "C"):
        score, category_scores = _score_reviewer(reviewer_id, findings, rubric)
        scores[reviewer_id] = score
        report = _render_reviewer(
            reviewer_id, mode, score, category_scores, findings, rubric
        )
        (output_dir / f"reviewer_{reviewer_id}.md").write_text(
            report, encoding="utf-8", newline="\n"
        )

    spread = max(scores.values()) - min(scores.values())
    disagreement = spread > int(rubric["disagreement_threshold"])
    veto = any(item.severity == rubric["hard_veto"]["severity"] for item in findings)
    consensus_lines = [
        "# Reviewer Consensus",
        "",
        f"> {rubric['disclaimer']}",
        f"> {rubric['independence_note']}",
        "",
        f"- 模式：**{mode}**",
        f"- A/B/C 分数：A={scores['A']}，B={scores['B']}，C={scores['C']}",
        f"- score_A：{scores['A']}",
        f"- score_B：{scores['B']}",
        f"- score_C：{scores['C']}",
        f"- median_score：{statistics.median(scores.values()):.2f}",
        f"- score_variance：{statistics.pvariance(scores.values()):.2f}",
        f"- 分差：{spread}",
        f"- 分歧状态：**{'REVIEW_DISAGREEMENT' if disagreement else 'CONSISTENT'}**",
        f"- P0 硬否决：**{'YES' if veto else 'NO'}**",
        f"- 最终结论：**{'HARD_VETO' if veto else ('REVIEW_DISAGREEMENT' if disagreement else 'PASS_WITH_HUMAN_REVIEW')}**",
        "",
        "## disagreements",
        f"- {'评分通道关注点导致分差超过阈值，需人工讨论。' if disagreement else '未触发超过 12 分的分歧。'}",
        "",
        "## critical_issues",
        *([f"- [{item.severity}] {item.title}（{item.evidence}）" for item in findings if item.severity in {'P0', 'P1'}] or ["- 未自动识别；仍需人工审阅。"]),
        "",
        "## innovation_candidates",
        "- 自动检查不能把复杂算法等同于创新；请人工从问题抽象、模型结构、验证方式和应用洞见中确认。",
        "",
        "## likely_reviewer_questions",
        "- 核心假设为何成立？baseline 是否公平？敏感性和边界测试能否支持结论？",
        "",
        "自动报告只提供确定性检查通道，必须由人类复核，不构成官方评分或 AI 人格独立评审。",
    ]
    consensus_path = output_dir / "reviewer_consensus.md"
    consensus_path.write_text(
        "\n".join(consensus_lines) + "\n", encoding="utf-8", newline="\n"
    )
    return {
        "mode": mode,
        "scores": scores,
        "score_A": scores["A"],
        "score_B": scores["B"],
        "score_C": scores["C"],
        "median_score": statistics.median(scores.values()),
        "score_variance": statistics.pvariance(scores.values()),
        "spread": spread,
        "status": "REVIEW_DISAGREEMENT" if disagreement else "CONSISTENT",
        "hard_veto": veto,
        "findings": [item.__dict__ for item in findings],
        "reports": [
            str(output_dir / f"reviewer_{reviewer_id}.md")
            for reviewer_id in ("A", "B", "C")
        ]
        + [str(consensus_path)],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the INTERNAL/non-official deterministic A/B/C reviewer."
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--mode",
        choices=("FAST_SCREEN", "DEEP_REVIEW", "RED_TEAM"),
        default="DEEP_REVIEW",
    )
    parser.add_argument("--rubric", type=Path)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    result = review_project(args.root, args.mode, args.rubric, args.output_dir)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if result["hard_veto"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

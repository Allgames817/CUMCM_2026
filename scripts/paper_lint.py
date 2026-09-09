from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Iterable

from project_lib import ROOT
from result_consistency import check_consistency, discover_results


NUMBER_RE = re.compile(r"(?<![\w.])[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?%?")
REQUIRED_SECTIONS = {
    "abstract": ("abstract", "摘要"),
    "keywords": ("keyword", "关键词"),
    "problem": ("problem statement", "problem analysis", "问题重述", "问题分析"),
    "assumptions": ("assumption", "假设"),
    "notation": ("notation", "symbol", "符号说明"),
    "model": ("model", "模型"),
    "results": ("result", "solution", "求解", "结果"),
    "validation": ("validation", "sensitivity", "robustness", "检验", "敏感性", "稳健性"),
    "model_evaluation": ("model evaluation", "strengths and weaknesses", "模型评价", "优缺点"),
    "conclusion": ("conclusion", "summary", "结论", "总结"),
    "ai_declaration": ("ai tool usage declaration", "ai usage declaration", "ai工具使用声明", "人工智能工具使用声明"),
    "references": ("references", "参考文献"),
    "appendix": ("appendix", "附录"),
}


def issue(code: str, message: str, path: str = "", severity: str = "ERROR",
          status: str = "FAIL") -> dict[str, str]:
    return {"code": code, "severity": severity, "status": status, "message": message, "path": path}


def _headings(text: str) -> list[str]:
    markdown = re.findall(r"(?m)^\s{0,3}#{1,6}\s+(.+?)\s*$", text)
    latex = re.findall(r"\\(?:section|subsection|chapter)\*?\{([^}]+)\}", text)
    plain = re.findall(r"(?m)^\s*(?:\d+(?:\.\d+)*[.)、]?\s*)?([A-Za-z][A-Za-z ]{2,40}|[\u4e00-\u9fff]{2,12})\s*$", text)
    return [heading.strip().casefold() for heading in markdown + latex + plain]


def _section_present(headings: list[str], aliases: tuple[str, ...]) -> bool:
    return any(any(alias.casefold() in heading for alias in aliases) for heading in headings)


def lint_structure(text: str, path: str = "") -> list[dict[str, str]]:
    headings = _headings(text)
    return [
        issue("PAPER_SECTION_MISSING", f"Required semantic section is missing: {name}.", path)
        for name, aliases in REQUIRED_SECTIONS.items()
        if not _section_present(headings, aliases)
    ]


def lint_symbols(text: str, path: str = "") -> list[dict[str, str]]:
    """Flag symbols assigned multiple distinct prose definitions."""
    definitions: dict[str, set[str]] = {}
    patterns = (
        re.compile(r"(?im)(?:^|[;；。]\s*)(\$?[A-Za-z](?:_[A-Za-z0-9{}]+)?\$?)\s*(?:denotes|means|is defined as)\s+([^.;；。\n]{2,80})"),
        re.compile(r"(?m)(?:^|[;；。]\s*)(\$?[A-Za-z](?:_[A-Za-z0-9{}]+)?\$?)\s*(?:表示|代表|定义为)\s*([^.;；。\n]{1,40})"),
    )
    for pattern in patterns:
        for symbol, meaning in pattern.findall(text):
            normalized_symbol = symbol.strip("$")
            normalized_meaning = re.sub(r"\s+", " ", meaning.strip().casefold())
            definitions.setdefault(normalized_symbol, set()).add(normalized_meaning)
    issues: list[dict[str, str]] = []
    for symbol, meanings in definitions.items():
        if len(meanings) > 1:
            issues.append(issue("SYMBOL_AMBIGUOUS", f"{symbol} has multiple definitions: {sorted(meanings)}.", path))
    return issues


def _extract_abstract(text: str) -> tuple[str, str]:
    patterns = (
        re.compile(r"(?ims)^\s*#{1,6}\s*(?:abstract|摘要)\s*$\s*(.*?)(?=^\s*#{1,6}\s+|\Z)"),
        re.compile(r"(?is)\\begin\{abstract\}(.*?)\\end\{abstract\}"),
    )
    for pattern in patterns:
        match = pattern.search(text)
        if match:
            return match.group(1).strip(), text[:match.start()] + text[match.end():]
    return "", text


def lint_abstract(text: str, path: str = "") -> list[dict[str, str]]:
    abstract, body = _extract_abstract(text)
    if not abstract:
        return [issue("ABSTRACT_MISSING", "No Markdown/LaTeX abstract section was found.", path)]
    issues: list[dict[str, str]] = []
    count = len(re.findall(r"\b\w+\b|[\u4e00-\u9fff]", abstract))
    if count < 80:
        issues.append(issue("ABSTRACT_TOO_SHORT", f"Abstract has only {count} word/character tokens.", path, "WARNING"))
    abstract_requirements = {
        "method": ("采用", "建立", "方法", "model", "method"),
        "numeric_result": tuple(),
        "performance": ("误差", "准确", "rmse", "mae", "性能", "robust", "稳健"),
        "innovation": ("创新", "改进", "novel", "innovation"),
    }
    for label, aliases in abstract_requirements.items():
        present = bool(NUMBER_RE.search(abstract)) if label == "numeric_result" else any(alias.casefold() in abstract.casefold() for alias in aliases)
        if not present:
            issues.append(issue("ABSTRACT_CONTENT_MISSING", f"Abstract does not clearly state {label}.", path, "WARNING"))
    body_numbers = {match.group(0).rstrip("%") for match in NUMBER_RE.finditer(body)}
    for match in NUMBER_RE.finditer(abstract):
        value = match.group(0).rstrip("%")
        try:
            if 1900 <= float(value) <= 2100:
                continue
        except ValueError:
            pass
        if value not in body_numbers:
            issues.append(issue("ABSTRACT_NUMBER_UNSUPPORTED", f"Abstract number {match.group(0)} does not recur in the body.", path))
    return issues


def _read_registry(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def lint_citations(text: str, root: Path, path: str = "") -> list[dict[str, str]]:
    rows = _read_registry(root / "paper" / "reference_registry.csv")
    keys = {row.get("citation_key", "").strip() for row in rows}
    cited_keys = set()
    for content in re.findall(r"\\cite\w*\{([^}]+)\}", text):
        cited_keys.update(key.strip() for key in content.split(",") if key.strip())
    issues = [
        issue("CITATION_UNREGISTERED", f"Citation key {key!r} is absent from reference_registry.csv.", path)
        for key in sorted(cited_keys - keys)
    ]
    numeric_citations = re.findall(r"(?<!\w)\[(\d+(?:\s*[-,]\s*\d+)*)\]", text)
    if numeric_citations and not rows:
        issues.append(issue("CITATION_REGISTRY_EMPTY", "Numeric citations exist but the reference registry is empty.", path))
    for row in rows:
        if row.get("verified", "").strip().lower() != "yes":
            ref = row.get("reference_id") or row.get("citation_key") or "UNKNOWN"
            issues.append(issue(
                "CITATION_NEEDS_MANUAL_VERIFICATION",
                f"{ref} cannot be validated offline; verify title, authors, year and DOI/URL manually.",
                "paper/reference_registry.csv", "WARNING", "NEEDS_MANUAL_VERIFICATION",
            ))
    return issues


def lint_figure_table_references(text: str, root: Path, path: str = "") -> list[dict[str, str]]:
    figure_ids = {row.get("figure_id", "").strip() for row in _read_registry(root / "paper" / "figure_registry.csv")}
    table_registry = root / "paper" / "table_registry.csv"
    table_ids = {row.get("table_id", "").strip() for row in _read_registry(table_registry)}
    referenced_figures = set(re.findall(r"(?i)(?:figure|fig\.?|图)\s*([A-Za-z]?\d+(?:[-.]\d+)?)", text))
    referenced_tables = set(re.findall(r"(?i)(?:table|表)\s*([A-Za-z]?\d+(?:[-.]\d+)?)", text))
    issues: list[dict[str, str]] = []
    for ref in sorted(referenced_figures):
        candidates = {ref, f"F{ref}", f"Fig{ref}", f"Figure{ref}"}
        if not candidates & figure_ids:
            issues.append(issue("FIGURE_REFERENCE_UNREGISTERED", f"Figure reference {ref!r} is not registered.", path))
    for ref in sorted(referenced_tables):
        candidates = {ref, f"T{ref}", f"Table{ref}"}
        if not candidates & table_ids:
            issues.append(issue("TABLE_REFERENCE_UNREGISTERED", f"Table reference {ref!r} is not registered.", path))
    return issues


def lint_unsupported_language(text: str, path: str = "") -> list[dict[str, str]]:
    patterns = {
        "PLACEHOLDER_TEXT": r"\b(?:TODO|TBD|FIXME|lorem ipsum)\b|待补充|此处插入",
        "UNSUPPORTED_LANGUAGE": r"\b(?:obviously|undoubtedly|proves? causality|guarantees? optimality)\b|显然|毋庸置疑|完全证明|保证全局最优",
    }
    issues: list[dict[str, str]] = []
    for code, pattern in patterns.items():
        matches = sorted(set(re.findall(pattern, text, re.IGNORECASE)))
        if matches:
            issues.append(issue(code, f"Potentially unsupported wording found: {matches[:5]}.", path, "WARNING"))
    for match in re.finditer(r"效果非常优秀|结果十分理想|该模型具有较强优越性|显著提升", text):
        context = text[max(0, match.start() - 120):match.end() + 120]
        supported = bool(NUMBER_RE.search(context)) and bool(re.search(
            r"baseline|基线|置信|confidence|实验|experiment|rmse|mae|准确率|误差",
            context,
            re.IGNORECASE,
        ))
        if not supported:
            issues.append(issue(
                "UNSUPPORTED_CLAIM",
                f"Unsupported qualitative claim lacks nearby metric/baseline/confidence/experiment: {match.group(0)}.",
                path,
                "WARNING",
            ))
    return issues


def lint_paper(root: Path = ROOT, paper_path: Path | None = None,
               result_paths: Iterable[Path] | None = None) -> list[dict[str, str]]:
    root = root.resolve()
    if paper_path is None:
        candidates = [root / "paper" / name for name in ("manuscript.md", "main.tex", "paper.md", "paper.txt")]
        paper_path = next((path for path in candidates if path.is_file()), None)
    if paper_path is None or not paper_path.is_file():
        return [issue("PAPER_SOURCE_MISSING", "No paper source was supplied or discovered.", "paper/")]
    text = paper_path.read_text(encoding="utf-8", errors="replace")
    rel = paper_path.relative_to(root).as_posix() if paper_path.is_relative_to(root) else str(paper_path)
    issues = (
        lint_structure(text, rel)
        + lint_abstract(text, rel)
        + lint_symbols(text, rel)
        + lint_citations(text, root, rel)
        + lint_figure_table_references(text, root, rel)
        + lint_unsupported_language(text, rel)
    )
    issues.extend(check_consistency(paper_path, result_paths if result_paths is not None else discover_results(root)))
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Lint CUMCM paper semantics, numbers, symbols and evidence references.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--paper", type=Path)
    parser.add_argument("--result", type=Path, action="append")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    paper = args.paper if args.paper is None or args.paper.is_absolute() else root / args.paper
    results = None if args.result is None else [(path if path.is_absolute() else root / path) for path in args.result]
    issues = lint_paper(root, paper, results)
    if args.json:
        print(json.dumps(issues, ensure_ascii=False, indent=2))
    else:
        for item in issues:
            print(f"{item['severity']} {item['code']} [{item['status']}]: {item['message']}")
        failed = any(item["severity"] == "ERROR" for item in issues)
        print(f"PAPER_LINT = {'FAIL' if failed else 'PASS'}")
    return 1 if any(item["severity"] == "ERROR" for item in issues) else 0


if __name__ == "__main__":
    raise SystemExit(main())

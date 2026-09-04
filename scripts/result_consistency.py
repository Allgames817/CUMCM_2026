from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path
from typing import Any, Iterable

from project_lib import ROOT


NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"


def _issue(code: str, message: str, path: str, severity: str = "ERROR") -> dict[str, str]:
    return {"code": code, "severity": severity, "status": "FAIL", "message": message, "path": path}


def read_metrics(path: Path) -> list[tuple[str, float]]:
    metrics: list[tuple[str, float]] = []
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            for key, value in data.items():
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    metrics.append((str(key), float(value)))
        return metrics
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        metric = row.get("metric") or row.get("name") or row.get("指标")
        value = row.get("value") or row.get("值")
        if metric and value:
            try:
                metrics.append((metric.strip(), float(value)))
            except ValueError:
                continue
        elif len(rows) == 1:
            for key, raw in row.items():
                try:
                    if raw not in (None, ""):
                        metrics.append((key, float(raw)))
                except ValueError:
                    continue
    return metrics


def check_consistency(paper_path: Path, result_paths: Iterable[Path],
                      relative_tolerance: float = 1e-6,
                      absolute_tolerance: float = 1e-9) -> list[dict[str, str]]:
    text = paper_path.read_text(encoding="utf-8", errors="replace")
    issues: list[dict[str, str]] = []
    seen: dict[str, tuple[float, Path]] = {}
    for result_path in result_paths:
        if not result_path.is_file() or result_path.suffix.lower() not in {".csv", ".json"}:
            continue
        for metric, expected in read_metrics(result_path):
            key = metric.casefold()
            if key in seen and not math.isclose(expected, seen[key][0], rel_tol=relative_tolerance,
                                                abs_tol=absolute_tolerance):
                issues.append(_issue(
                    "RESULT_DUPLICATE_CONFLICT",
                    f"{metric} differs across result files: {seen[key][0]:g} versus {expected:g}.",
                    str(result_path),
                ))
            else:
                seen[key] = (expected, result_path)
            pattern = re.compile(
                rf"(?i)(?<![\w]){re.escape(metric)}(?![\w]).{{0,80}}?({NUMBER})",
                re.DOTALL,
            )
            matches = pattern.findall(text)
            for raw in matches:
                reported = float(raw)
                if not math.isclose(reported, expected, rel_tol=relative_tolerance,
                                    abs_tol=absolute_tolerance):
                    issues.append(_issue(
                        "PAPER_RESULT_MISMATCH",
                        f"{metric} is {reported:g} in paper but {expected:g} in {result_path.name}.",
                        str(paper_path),
                    ))
    return issues


def discover_results(root: Path) -> list[Path]:
    directory = root / "results"
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.rglob("*") if path.suffix.lower() in {".csv", ".json"})


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare labeled paper numbers with CSV/JSON results.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--paper", type=Path, required=True)
    parser.add_argument("--result", type=Path, action="append")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    paper = args.paper if args.paper.is_absolute() else root / args.paper
    results = [(path if path.is_absolute() else root / path) for path in args.result] if args.result else discover_results(root)
    issues = check_consistency(paper, results)
    if args.json:
        print(json.dumps(issues, ensure_ascii=False, indent=2))
    else:
        for item in issues:
            print(f"{item['severity']} {item['code']}: {item['message']}")
        print(f"RESULT_CONSISTENCY = {'PASS' if not issues else 'FAIL'}")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())

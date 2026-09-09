from __future__ import annotations

import argparse
import csv
import json
import re
import struct
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

from project_lib import ROOT


def issue(code: str, message: str, path: str = "", severity: str = "ERROR",
          status: str = "FAIL") -> dict[str, str]:
    return {"code": code, "severity": severity, "status": status, "message": message, "path": path}


def _paths(value: str) -> list[str]:
    return [part.strip() for part in re.split(r"[;,]", value or "") if part.strip()]


def _first(row: dict[str, str], *names: str) -> str:
    return next((row.get(name, "").strip() for name in names if row.get(name, "").strip()), "")


def _png_info(path: Path) -> tuple[int, int, float | None]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 24:
        raise ValueError("invalid PNG signature")
    width, height = struct.unpack(">II", data[16:24])
    dpi: float | None = None
    position = 8
    while position + 12 <= len(data):
        length = struct.unpack(">I", data[position:position + 4])[0]
        chunk_type = data[position + 4:position + 8]
        chunk = data[position + 8:position + 8 + length]
        if chunk_type == b"pHYs" and len(chunk) == 9 and chunk[8] == 1:
            pixels_per_metre = struct.unpack(">I", chunk[:4])[0]
            dpi = pixels_per_metre * 0.0254
            break
        position += length + 12
    return width, height, dpi


def _paper_text(root: Path, paper_paths: Iterable[Path] | None) -> str:
    paths = list(paper_paths or [])
    if not paths:
        paths = [
            path for pattern in ("*.md", "*.tex", "*.txt")
            for path in (root / "paper").glob(pattern)
            if path.name not in {"ai_usage_statement.md", "ai_usage_declaration.md"}
        ]
    return "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in paths if path.is_file())


def lint_figures(root: Path = ROOT, paper_paths: Iterable[Path] | None = None,
                 minimum_dpi: int = 300, minimum_width: int = 1200,
                 minimum_height: int = 800) -> list[dict[str, str]]:
    root = root.resolve()
    registry = root / "paper" / "figure_registry.csv"
    if not registry.is_file():
        return [issue("FIGURE_REGISTRY_MISSING", "paper/figure_registry.csv does not exist.",
                      "paper/figure_registry.csv")]
    with registry.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    issues: list[dict[str, str]] = []
    ids = [_first(row, "figure_id", "id") for row in rows]
    for figure_id, count in Counter(ids).items():
        if not figure_id:
            issues.append(issue("FIGURE_ID_MISSING", "A registry row has no figure_id.",
                                "paper/figure_registry.csv"))
        elif count > 1:
            issues.append(issue("FIGURE_DUPLICATE", f"{figure_id} occurs {count} times.",
                                "paper/figure_registry.csv"))

    paper_text = _paper_text(root, paper_paths)
    registered_outputs: set[Path] = set()
    for row in rows:
        figure_id = _first(row, "figure_id", "id") or "UNKNOWN"
        caption = _first(row, "caption")
        if not caption:
            issues.append(issue("FIGURE_CAPTION_MISSING", f"{figure_id} has no caption.",
                                "paper/figure_registry.csv"))
        unit = _first(row, "unit", "units", "x_unit", "y_unit")
        if not unit and not re.search(r"(单位|unit|\[[^\]]+\]|\([^)]*(?:%|°|kg|m|s|元|人)[^)]*\))",
                                      caption, re.IGNORECASE):
            issues.append(issue("FIGURE_UNIT_MISSING", f"{figure_id} has no declared unit (use N/A if dimensionless).",
                                "paper/figure_registry.csv"))

        script = _first(row, "source_script", "script")
        source = _first(row, "source_data", "input_data")
        if not script or not (root / script).is_file():
            issues.append(issue("FIGURE_SOURCE_SCRIPT_MISSING", f"{figure_id} source script is missing: {script!r}.",
                                script or "paper/figure_registry.csv"))
        if not source or not (root / source).is_file():
            issues.append(issue("FIGURE_SOURCE_DATA_MISSING", f"{figure_id} source data is missing: {source!r}.",
                                source or "paper/figure_registry.csv"))

        outputs = _paths(_first(row, "output_file", "output_files"))
        if not outputs:
            outputs = [
                f"figures/{figure_id}{suffix}"
                for suffix in (".png", ".pdf", ".svg")
                if (root / "figures" / f"{figure_id}{suffix}").exists()
            ]
        for output in outputs:
            path = (root / output).resolve()
            registered_outputs.add(path)
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", path.name):
                issues.append(issue("FIGURE_FILENAME_INVALID", f"Unsafe or non-portable filename: {path.name!r}.", output))
            if not path.is_file():
                issues.append(issue("FIGURE_OUTPUT_MISSING", f"{figure_id} output is missing: {output}.", output))
            elif path.suffix.lower() == ".png":
                try:
                    width, height, dpi = _png_info(path)
                    if width < minimum_width or height < minimum_height or dpi is None or dpi + 1 < minimum_dpi:
                        issues.append(issue(
                            "FIGURE_LOW_RESOLUTION",
                            f"{figure_id} PNG is {width}x{height}, dpi={dpi}; require at least "
                            f"{minimum_width}x{minimum_height} and {minimum_dpi} dpi.",
                            output,
                        ))
                except (OSError, ValueError, struct.error) as exc:
                    issues.append(issue("FIGURE_IMAGE_INVALID", f"{figure_id}: {exc}.", output))
        if paper_text and not re.search(rf"(?<![A-Za-z0-9_-]){re.escape(figure_id)}(?![A-Za-z0-9_-])", paper_text):
            issues.append(issue("FIGURE_UNREFERENCED", f"{figure_id} is not referenced by paper text.",
                                "paper/figure_registry.csv", "WARNING"))

    figures_dir = root / "figures"
    if figures_dir.is_dir():
        for path in figures_dir.rglob("*"):
            if path.is_file() and "source_data" not in path.parts and path.suffix.lower() in {".png", ".pdf", ".svg"}:
                if path.resolve() not in registered_outputs:
                    issues.append(issue("FIGURE_ORPHAN", f"Figure file is not registered: {path.relative_to(root).as_posix()}.",
                                        path.relative_to(root).as_posix(), "WARNING"))
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Lint figure registry, provenance, references, names and resolution.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--paper", type=Path, action="append")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    paths = [(path if path.is_absolute() else args.root / path) for path in (args.paper or [])]
    issues = lint_figures(args.root, paths or None)
    if args.json:
        print(json.dumps(issues, ensure_ascii=False, indent=2))
    else:
        for item in issues:
            print(f"{item['severity']} {item['code']}: {item['message']}")
        print(f"PLOT_LINT = {'PASS' if not any(item['severity'] == 'ERROR' for item in issues) else 'FAIL'}")
    return 1 if any(item["severity"] == "ERROR" for item in issues) else 0


if __name__ == "__main__":
    raise SystemExit(main())

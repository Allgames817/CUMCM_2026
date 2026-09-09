"""Inspect tabular data without inventing values or causal claims."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from project_lib import ROOT, load_json, sha256_file, write_json_atomic
from registry_lib import local, validate


def inspect_csv(path: Path, contract: dict | None = None) -> dict:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
        fieldnames = handle.fieldnames or (rows[0].keys() if rows else [])
    missing = {name: 0 for name in fieldnames}
    sentinels = {"", "NA", "N/A", "null", "NULL", "None", ".", "-"}
    for row in rows:
        for name in fieldnames:
            if (row.get(name) or "").strip() in sentinels:
                missing[name] += 1
    keys = (contract or {}).get("unique_key") or list(fieldnames)
    seen: list[tuple] = []
    duplicates = 0
    for row in rows:
        key = tuple((row.get(name) or "").strip() for name in keys)
        if key in seen:
            duplicates += 1
        else:
            seen.append(key)
    report = {
        "dataset": str(path).replace("\\", "/"),
        "rows": len(rows),
        "columns": list(fieldnames),
        "missing_counts": missing,
        "duplicate_key_rows": duplicates,
        "sha256": sha256_file(path) if path.is_file() else None,
        "warnings": [],
    }
    if contract:
        expected = contract.get("expected_rows")
        if expected is not None and expected != len(rows):
            report["warnings"].append(f"sample count {len(rows)} != declared {expected}")
        declared = set((contract.get("columns") or {}).keys())
        if declared and declared != set(fieldnames):
            report["warnings"].append(f"column mismatch: extra={sorted(set(fieldnames)-declared)} missing={sorted(declared-set(fieldnames))}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--contract", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    path = local(root, args.dataset) if not Path(args.dataset).is_absolute() else Path(args.dataset)
    if not path.is_file():
        print(f"FAIL: dataset missing: {path}")
        return 2
    contract = load_json(args.contract if args.contract and args.contract.is_absolute() else root / args.contract, {}) if args.contract else None
    if contract:
        try:
            validate("data_contract", contract, root)
        except ValueError as exc:
            print(f"FAIL: {exc}")
            return 2
    report = inspect_csv(path, contract)
    output = args.output or root / "results" / "data_inspection.json"
    if not output.is_absolute():
        output = root / output
    write_json_atomic(output, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

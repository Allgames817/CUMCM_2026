from __future__ import annotations

import argparse
import json
from pathlib import Path

from project_lib import ROOT, relative, sha256_file


def main() -> int:
    parser = argparse.ArgumentParser(description="Compute SHA-256 hashes for immutable experiment inputs.")
    parser.add_argument("files", nargs="+", help="Input files to hash")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, help="Optional JSON manifest path")
    args = parser.parse_args()

    root = args.root.resolve()
    manifest: dict[str, str] = {}
    missing: list[str] = []
    for value in args.files:
        path = Path(value)
        if not path.is_absolute():
            path = root / path
        if not path.is_file():
            missing.append(str(path))
            continue
        manifest[relative(path, root)] = sha256_file(path)

    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    if args.output:
        output = args.output if args.output.is_absolute() else root / args.output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if missing:
        for path in missing:
            print(f"MISSING: {path}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

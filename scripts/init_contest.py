from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from contest_status import load_schedule, parse_time, write_status
from project_lib import ROOT, write_json_atomic


def init_contest(
    root: Path,
    now: str | datetime | None = None,
    config_path: Path | None = None,
    force: bool = False,
) -> dict:
    """Initialize only the clock/dashboard; source hashing stays in start_competition.py."""
    root = root.resolve()
    config_path = config_path or root / "configs" / "contest_schedule.yaml"
    schedule = load_schedule(config_path)
    clock_path = root / schedule["dashboard"]["clock_path"]
    if clock_path.exists() and not force:
        raise FileExistsError(
            f"{clock_path} already exists; use --force to regenerate from the fixed schedule"
        )
    clock, _ = write_status(root, now, config_path)
    clock["initialized_at"] = parse_time(now).isoformat(timespec="seconds")
    clock["source_registration"] = {
        "handled_by": "scripts/start_competition.py",
        "status": "NOT_MODIFIED_BY_INIT_CONTEST",
    }
    write_json_atomic(clock_path, clock)
    return clock


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Initialize the fixed 2026 CUMCM clock and dashboard without replacing "
            "start_competition.py source hashing."
        )
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--now",
        help="Simulation time in ISO-8601; naive values mean Asia/Shanghai.",
    )
    parser.add_argument("--config", type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        clock = init_contest(args.root, args.now, args.config, args.force)
    except (ValueError, FileExistsError, FileNotFoundError) as exc:
        print(f"INIT_CONTEST = FAIL: {exc}")
        return 2
    print("INIT_CONTEST = PASS")
    print(
        json.dumps(
            {
                "contest_start": clock["contest_start"],
                "contest_end": clock["contest_end"],
                "stage": clock["stage"],
                "elapsed_hours": clock["elapsed_hours"],
            },
            ensure_ascii=False,
        )
    )
    print("- source files remain the responsibility of scripts/start_competition.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Relative competition clock. No official timestamps are assumed."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from project_lib import ROOT, load_json, now_iso, write_json_atomic

DEFAULT_WINDOWS = (
    (0.000, 0.056, "0-4h of a 72h contest: read, choose, frame, validate attachments"),
    (0.056, 0.167, "4-12h: EDA, baseline, candidate comparison"),
    (0.167, 0.417, "12-30h: main model and core experiments"),
    (0.417, 0.583, "30-42h: validation, robustness, sensitivity, repair"),
    (0.583, 0.778, "42-56h: evidence graph, figures, tables, main writing"),
    (0.778, 0.889, "56-64h: reviewer cycle and missing experiments"),
    (0.889, 0.958, "64-69h: audit, reproducibility, citation/result reconciliation"),
    (0.958, 0.986, "69-71h: compliance, AI disclosure, final PDF checks"),
    (0.986, 1.001, "71-72h: freeze and emergency buffer"),
)


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("competition times must include a timezone offset")
    return parsed


def status(root: Path, now: datetime | None = None) -> dict:
    clock = load_json(root / "logs" / "competition_clock.json", {}) or {}
    now = now or datetime.now(timezone.utc).astimezone()
    start_raw, end_raw = clock.get("competition_start"), clock.get("competition_deadline")
    payload = {
        "configured": bool(start_raw and end_raw),
        "competition_start": start_raw,
        "competition_deadline": end_raw,
        "timezone": clock.get("timezone", "UNKNOWN"),
        "now": now.isoformat(timespec="seconds"),
        "elapsed_hours": None,
        "remaining_hours": None,
        "progress": None,
        "mode": clock.get("mode", "NORMAL"),
        "window": "unconfigured",
        "note": "Relative clock only; not an official timetable.",
    }
    if not payload["configured"]:
        return payload
    start, deadline = parse_time(start_raw), parse_time(end_raw)
    duration = (deadline - start).total_seconds()
    if duration <= 0:
        raise ValueError("deadline must be after start")
    elapsed = (now - start).total_seconds()
    remaining = (deadline - now).total_seconds()
    progress = max(0.0, min(1.0, elapsed / duration))
    payload.update({
        "elapsed_hours": round(elapsed / 3600, 3),
        "remaining_hours": round(remaining / 3600, 3),
        "progress": round(progress, 4),
    })
    for low, high, label in DEFAULT_WINDOWS:
        if low <= progress < high:
            payload["window"] = label
            break
    if remaining <= duration * 0.083:
        payload["mode"] = "FINAL_LOCKDOWN"
    elif remaining <= duration * 0.25:
        payload["mode"] = "TIME_PRESSURE"
    else:
        payload["mode"] = "NORMAL"
    return payload


def classify(benefit: float, risk: float, speculative: bool, remaining_hours: float | None) -> str:
    if remaining_hours is not None and remaining_hours <= 2 and speculative:
        return "ABANDON"
    if risk >= 4 and (remaining_hours is not None and remaining_hours <= 8):
        return "ABANDON"
    if risk >= 3:
        return "BLOCKING"
    if benefit >= 3:
        return "HIGH_VALUE"
    if speculative or benefit < 1:
        return "OPTIONAL"
    return "HIGH_VALUE"


def write_boards(root: Path, clock: dict) -> None:
    board = root / "logs" / "task_board.md"
    if not board.exists():
        board.write_text("# Task board\n\n| ID | Task | Owner | Class | Status |\n|---|---|---|---|---|\n", encoding="utf-8")
    blockers = root / "logs" / "blockers.md"
    if not blockers.exists():
        blockers.write_text("# Blockers\n\nNo blockers recorded.\n", encoding="utf-8")
    write_json_atomic(root / "logs" / "competition_clock.json", {
        "competition_start": clock.get("competition_start"),
        "competition_deadline": clock.get("competition_deadline"),
        "timezone": clock.get("timezone", "UNKNOWN"),
        "configured": clock.get("configured", False),
        "mode": clock.get("mode", "NORMAL"),
        "updated_at": now_iso(),
        "elapsed_hours": clock.get("elapsed_hours"),
        "remaining_hours": clock.get("remaining_hours"),
        "progress": clock.get("progress"),
        "window": clock.get("window"),
        "note": clock.get("note"),
    })
    state = load_json(root / "workflow" / "state.json", {}) or {}
    state["mode"] = clock.get("mode", "NORMAL")
    write_json_atomic(root / "workflow" / "state.json", state)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    sub = parser.add_subparsers(dest="action", required=True)
    cfg = sub.add_parser("configure")
    cfg.add_argument("--start", required=True)
    cfg.add_argument("--deadline", required=True)
    cfg.add_argument("--timezone", default="UNKNOWN")
    sub.add_parser("status")
    cls = sub.add_parser("classify")
    cls.add_argument("--benefit", type=float, required=True)
    cls.add_argument("--risk", type=float, required=True)
    cls.add_argument("--speculative", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        if args.action == "configure":
            start, deadline = parse_time(args.start), parse_time(args.deadline)
            if deadline <= start:
                raise ValueError("deadline must be after start")
            if deadline - start > timedelta(days=14):
                print("WARNING: configured duration is much longer than a typical CUMCM window; treat the 72h bands as scaled fractions only.")
            write_json_atomic(root / "logs" / "competition_clock.json", {
                "competition_start": start.isoformat(timespec="seconds"),
                "competition_deadline": deadline.isoformat(timespec="seconds"),
                "timezone": args.timezone,
                "configured": True,
                "mode": "NORMAL",
                "updated_at": now_iso(),
                "note": "Relative clock only; not an official timetable.",
            })
        clock = status(root)
        if args.action == "configure":
            write_boards(root, clock)
        if args.action == "classify":
            print(classify(args.benefit, args.risk, args.speculative, clock.get("remaining_hours")))
        else:
            print(json.dumps(clock, ensure_ascii=False, indent=2))
        return 0
    except ValueError as exc:
        print(f"FAIL: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

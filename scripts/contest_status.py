from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from project_lib import ROOT, load_json, write_json_atomic


def shanghai_timezone() -> tzinfo:
    try:
        return ZoneInfo("Asia/Shanghai")
    except ZoneInfoNotFoundError:
        # Mainland China has no DST in the contest window; keep stdlib-only installs usable.
        return timezone(timedelta(hours=8), name="Asia/Shanghai")


def parse_time(value: str | datetime | None, zone: tzinfo | None = None) -> datetime:
    zone = zone or shanghai_timezone()
    if value is None:
        return datetime.now(timezone.utc).astimezone(zone)
    if isinstance(value, datetime):
        parsed = value
    else:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=zone)
    return parsed.astimezone(zone)


def load_schedule(path: Path) -> dict[str, Any]:
    """The .yaml file is intentionally JSON-compatible for stdlib-only parsing."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("timezone") != "Asia/Shanghai":
        raise ValueError("contest schedule timezone must be Asia/Shanghai")
    start = parse_time(data["contest_start"])
    core_end = parse_time(data["core_end"])
    end = parse_time(data["contest_end"])
    if core_end - start != timedelta(hours=72):
        raise ValueError("contest core must be exactly 72 hours")
    if end - core_end != timedelta(hours=2):
        raise ValueError("submission freeze must be exactly 2 hours")
    if end - start != timedelta(hours=74):
        raise ValueError("contest duration must be exactly 74 hours")
    return data


def _stage_at(elapsed_hours: float, schedule: dict[str, Any]) -> tuple[str, str]:
    if elapsed_hours < 0:
        return "PRE_CONTEST", "等待赛题发布；赛前只核对环境、规则与分工。"
    if elapsed_hours >= float(schedule["total_hours"]):
        return "CONTEST_CLOSED", "停止修改并保留提交与回读证据。"
    for item in schedule["stages"]:
        if float(item["start_hour"]) <= elapsed_hours < float(item["end_hour"]):
            return str(item["stage"]), str(item["goal"])
    raise ValueError(f"schedule has no stage for T+{elapsed_hours:.3f}")


def calculate_clock(
    schedule: dict[str, Any], now: str | datetime | None = None
) -> dict[str, Any]:
    zone = shanghai_timezone()
    current = parse_time(now, zone)
    start = parse_time(schedule["contest_start"], zone)
    core_end = parse_time(schedule["core_end"], zone)
    end = parse_time(schedule["contest_end"], zone)
    elapsed = (current - start).total_seconds() / 3600
    remaining = (end - current).total_seconds() / 3600
    stage, goal = _stage_at(elapsed, schedule)
    completed = [
        item["name"]
        for item in schedule["checkpoints"]
        if elapsed >= float(item["hour"])
    ]
    upcoming = next(
        (
            item
            for item in schedule["checkpoints"]
            if elapsed < float(item["hour"])
        ),
        None,
    )
    return {
        "schema_version": 1,
        "timezone": "Asia/Shanghai",
        "generated_at": current.isoformat(timespec="seconds"),
        "contest_start": start.isoformat(timespec="seconds"),
        "core_end": core_end.isoformat(timespec="seconds"),
        "contest_end": end.isoformat(timespec="seconds"),
        "elapsed_hours": round(elapsed, 6),
        "remaining_hours": round(remaining, 6),
        "core_remaining_hours": round((core_end - current).total_seconds() / 3600, 6),
        "stage": stage,
        "stage_goal": goal,
        "submission_freeze": stage == "SUBMISSION_FREEZE",
        "completed_checkpoints": completed,
        "next_checkpoint": upcoming,
    }


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    except (OSError, csv.Error, UnicodeError):
        return []


def _active_issues(root: Path) -> tuple[int, int]:
    data = load_json(root / "audit" / "issues.json", [])
    if not isinstance(data, list):
        return 0, 0
    active = [
        item
        for item in data
        if isinstance(item, dict)
        and str(item.get("status", "open")).lower() not in {"resolved", "closed"}
    ]
    return (
        sum(str(item.get("severity", "")).upper() == "P0" for item in active),
        sum(str(item.get("severity", "")).upper() == "P1" for item in active),
    )


def _ai_pending(root: Path) -> int:
    path = root / "logs" / "ai_usage.jsonl"
    if not path.is_file():
        return 0
    count = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            count += 1
            continue
        if item.get("core_work") and str(
            item.get("human_review_status", "pending")
        ).lower() != "verified":
            count += 1
    return count


def aggregate_dashboard(root: Path, clock: dict[str, Any]) -> dict[str, Any]:
    state = load_json(root / "workflow" / "state.json", {})
    claims = _read_csv_rows(root / "paper" / "claim_registry.csv")
    figures = _read_csv_rows(root / "paper" / "figure_registry.csv")
    p0, p1 = _active_issues(root)
    pending_ai = _ai_pending(root)
    supported_claims = sum(
        str(row.get("status", "")).lower() in {"supported", "verified", "complete"}
        for row in claims
    )
    ready_figures = sum(
        str(row.get("status", "")).lower() in {"ready", "verified", "complete", "final"}
        for row in figures
    )
    candidate_submission = any(
        (root / path).is_file()
        for path in ("paper/final.pdf", "paper/paper.pdf", "submission/final.pdf")
    )
    red_reasons: list[str] = []
    if p0:
        red_reasons.append(f"存在 {p0} 个未解决 P0")
    if clock["elapsed_hours"] >= 71 and not candidate_submission:
        red_reasons.append("T+71 后仍无候选提交 PDF")
    if clock["submission_freeze"] and (pending_ai or p1):
        red_reasons.append("冻结期仍有 P1 或 AI 核心复核待办")
    risk = "RED" if red_reasons else ("YELLOW" if p1 or pending_ai else "GREEN")
    return {
        "workflow_state": state.get("state", "UNKNOWN")
        if isinstance(state, dict)
        else "UNKNOWN",
        "p0": p0,
        "p1": p1,
        "claim_total": len(claims),
        "claim_supported": supported_claims,
        "figure_total": len(figures),
        "figure_ready": ready_figures,
        "ai_core_review_pending": pending_ai,
        "candidate_submission": candidate_submission,
        "risk": risk,
        "red_reasons": red_reasons,
    }


def render_dashboard(
    clock: dict[str, Any], metrics: dict[str, Any], schedule: dict[str, Any]
) -> str:
    next_checkpoint = clock.get("next_checkpoint")
    if next_checkpoint:
        checkpoint_text = (
            f"{next_checkpoint['name']}（T+{next_checkpoint['hour']}h）："
            + "；".join(next_checkpoint["required"])
        )
    else:
        checkpoint_text = "无；所有计划检查点已到达。"
    reasons = "；".join(metrics["red_reasons"]) or "无自动识别的 RED 条件。"
    actions = [
        "STOP DOING：停止探索低价值模型、无阈值微调和非关键美化。",
        "KEEP DOING：保留 Baseline + Main Model，继续验证、证据同步和论文完整化。",
        "MUST FINISH NEXT：先清零 P0、补齐每问答案和可运行代码，再生成候选提交包。",
    ]
    return "\n".join(
        [
            "# 74-hour Contest Dashboard",
            "",
            "> 时区：Asia/Shanghai。此面板不推进 workflow/state.json。",
            "",
            "## 时钟",
            f"- 当前模拟/实际时间：{clock['generated_at']}",
            f"- 已用：T+{clock['elapsed_hours']:.2f}h",
            f"- 剩余：{clock['remaining_hours']:.2f}h",
            f"- 核心建模截止：{clock['core_end']}",
            f"- 最终截止：{clock['contest_end']}",
            "",
            "## 当前阶段",
            f"- stage：**{clock['stage']}**",
            f"- 目标：{clock['stage_goal']}",
            f"- 最后两小时冻结：**{'YES' if clock['submission_freeze'] else 'NO'}**",
            "",
            "## 检查点",
            f"- 已完成时点：{', '.join(clock['completed_checkpoints']) or '无'}",
            f"- 下一检查点：{checkpoint_text}",
            "",
            "## 风险聚合",
            f"- 风险灯：**{metrics['risk']}**",
            f"- workflow state：{metrics['workflow_state']}",
            f"- 未解决 P0/P1：{metrics['p0']}/{metrics['p1']}",
            f"- claims supported/total：{metrics['claim_supported']}/{metrics['claim_total']}",
            f"- figures ready/total：{metrics['figure_ready']}/{metrics['figure_total']}",
            f"- AI 核心工作待人工复核：{metrics['ai_core_review_pending']}",
            f"- 候选提交 PDF：{'YES' if metrics['candidate_submission'] else 'NO'}",
            f"- RED 原因：{reasons}",
            "",
            "## RED 三项行动",
            *actions,
            "",
            "## 人工确认",
            "- 当前官网规则、本校/赛区要求及提交系统状态必须由团队人工复核。",
            f"- 救援细则：`{schedule['rescue']['plan']}`",
            "",
        ]
    )


def write_status(
    root: Path,
    now: str | datetime | None = None,
    config_path: Path | None = None,
) -> tuple[dict[str, Any], str]:
    root = root.resolve()
    config_path = config_path or root / "configs" / "contest_schedule.yaml"
    schedule = load_schedule(config_path)
    clock = calculate_clock(schedule, now)
    metrics = aggregate_dashboard(root, clock)
    clock["dashboard_metrics"] = metrics
    clock["current_stage"] = clock["stage"]
    clock["current_checkpoint"] = (
        clock["next_checkpoint"]["name"] if clock.get("next_checkpoint") else "COMPLETE"
    )
    clock["schedule_health"] = metrics["risk"]
    clock["critical_tasks"] = [
        reason for reason in metrics["red_reasons"]
    ]
    clock["blocked_tasks"] = (
        ["model redesign", "new model exploration", "nonessential tuning"]
        if clock["submission_freeze"] else []
    )
    clock_path = root / schedule["dashboard"]["clock_path"]
    dashboard_path = root / schedule["dashboard"]["path"]
    write_json_atomic(clock_path, clock)
    dashboard_path.parent.mkdir(parents=True, exist_ok=True)
    dashboard = render_dashboard(clock, metrics, schedule)
    dashboard_path.write_text(dashboard, encoding="utf-8", newline="\n")
    return clock, dashboard


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Update the Asia/Shanghai 74-hour contest clock and dashboard."
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--now",
        help="Simulation time in ISO-8601; naive values are interpreted as Asia/Shanghai.",
    )
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    clock, _ = write_status(args.root, args.now, args.config)
    print(
        json.dumps(
            {
                "stage": clock["stage"],
                "elapsed_hours": clock["elapsed_hours"],
                "remaining_hours": clock["remaining_hours"],
                "risk": clock["dashboard_metrics"]["risk"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

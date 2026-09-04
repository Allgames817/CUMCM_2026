from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from contest_status import calculate_clock, load_schedule, parse_time, write_status  # noqa: E402
from init_contest import init_contest  # noqa: E402


class ScheduleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        config = self.root / "configs/contest_schedule.yaml"
        config.parent.mkdir(parents=True)
        shutil.copyfile(REPO / "configs/contest_schedule.yaml", config)
        state = self.root / "workflow/state.json"
        state.parent.mkdir(parents=True)
        state.write_text(json.dumps({"state": "INIT"}), encoding="utf-8")
        self.schedule = load_schedule(config)
        self.start = parse_time(self.schedule["contest_start"])

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def at_hour(self, hour: int):
        return calculate_clock(self.schedule, self.start + timedelta(hours=hour))

    def test_required_checkpoint_stages_and_two_hour_freeze(self) -> None:
        expected = {
            8: "MODEL_DESIGN",
            24: "EXPERIMENTATION",
            50: "PAPER_AND_AUDIT",
            71: "FINAL_INTEGRATION",
            73: "SUBMISSION_FREEZE",
        }
        for hour, stage in expected.items():
            with self.subTest(hour=hour):
                clock = self.at_hour(hour)
                self.assertEqual(clock["stage"], stage)
                self.assertEqual(clock["timezone"], "Asia/Shanghai")
                self.assertEqual(clock["elapsed_hours"], float(hour))
        self.assertFalse(self.at_hour(71)["submission_freeze"])
        self.assertTrue(self.at_hour(72)["submission_freeze"])
        self.assertTrue(self.at_hour(73)["submission_freeze"])

    def test_init_generates_clock_and_required_dashboard(self) -> None:
        clock = init_contest(
            self.root,
            now=self.start + timedelta(hours=73),
        )
        self.assertEqual(clock["stage"], "SUBMISSION_FREEZE")
        clock_path = self.root / "workflow/contest_clock.json"
        dashboard_path = self.root / "workflow/contest_dashboard.md"
        self.assertTrue(clock_path.is_file())
        self.assertTrue(dashboard_path.is_file())
        saved = json.loads(clock_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["source_registration"]["handled_by"], "scripts/start_competition.py")
        dashboard = dashboard_path.read_text(encoding="utf-8")
        for heading in (
            "## 时钟",
            "## 当前阶段",
            "## 检查点",
            "## 风险聚合",
            "## RED 三项行动",
            "## 人工确认",
        ):
            self.assertIn(heading, dashboard)

    def test_status_refresh_does_not_advance_workflow_state(self) -> None:
        state_path = self.root / "workflow/state.json"
        before = state_path.read_text(encoding="utf-8")
        write_status(self.root, now=self.start + timedelta(hours=50))
        self.assertEqual(state_path.read_text(encoding="utf-8"), before)


if __name__ == "__main__":
    unittest.main()

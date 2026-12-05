"""Tests for code/plan_edit.py: ticking Phase Status and adding Plan Deviations lines."""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("PLAN_EDIT_PATH") or toolkit_paths.CODE_DIR / "plan_edit.py")

PLAN_TEXT = """# Plan

## Phase Status

- [ ] Phase 1: Build (risk: low)
- [x] Phase 2: Done (risk: low)

## Phase 1: Build

### Overview
Build it.

## Phase 2: Done

### Overview
Already done.
"""


class PlanEditTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.plan = pathlib.Path(self.temp.name) / "spec.md"
        self.plan.write_text(PLAN_TEXT)

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)

    def test_tick_phase_marks_open_phase_done_and_refuses_already_done(self):
        done = self.run_cli("tick-phase", str(self.plan), "1")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("- [x] Phase 1: Build (risk: low)", self.plan.read_text())

        again = self.run_cli("tick-phase", str(self.plan), "1")
        self.assertEqual(again.returncode, 2)
        self.assertIn("already done", again.stderr)

    def test_add_deviation_creates_section_then_appends_and_refuses_multiline(self):
        first = self.run_cli("add-deviation", str(self.plan), "--line", "2026-12-04: use helper X")
        self.assertEqual(first.returncode, 0, first.stderr)
        second = self.run_cli("add-deviation", str(self.plan), "--line", "- 2026-12-04: drop step Y")
        self.assertEqual(second.returncode, 0, second.stderr)

        content = self.plan.read_text()
        self.assertIn("## Plan Deviations\n\n- 2026-12-04: use helper X\n- 2026-12-04: drop step Y\n", content)

        bad = self.run_cli("add-deviation", str(self.plan), "--line", "line 1\nline 2")
        self.assertEqual(bad.returncode, 2)


if __name__ == "__main__":
    unittest.main()

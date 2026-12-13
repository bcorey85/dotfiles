#!/usr/bin/env python3
"""End-to-end CLI tests for eng-spec/scripts/goal_blind_research.py."""

import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

SCRIPT = pathlib.Path(
    os.environ.get("GOAL_BLIND_RESEARCH_SCRIPT")
    or toolkit_paths.CLAUDE_DIR / "skills" / "eng-spec" / "scripts" / "goal_blind_research.py"
)

FAKE_CLAUDE = """#!/usr/bin/env python3
import json, os, pathlib, sys

args = sys.argv[1:]
agent = args[args.index("--agent") + 1] if "--agent" in args else ""
prompt = sys.stdin.read()
state_dir = pathlib.Path(os.environ["FAKE_STATE_DIR"])
log_path = state_dir / "calls.jsonl"
with open(log_path, "a", encoding="utf-8") as handle:
    handle.write(json.dumps({"agent": agent, "prompt": prompt}) + "\\n")

mode = os.environ.get("FAKE_MODE", "pass")
task_dir = pathlib.Path(os.getcwd()) / "docs/plans/demo"
task_dir.mkdir(parents=True, exist_ok=True)

if agent == "spec-questions":
    (task_dir / "01-questions.md").write_text("# Research Questions\\n1. How does A work?\\n2. Where is B?\\n")
    print(json.dumps({"result": "2 questions written"}))
elif agent == "spec-leak-check":
    count_file = state_dir / "leak_count"
    n = int(count_file.read_text()) if count_file.exists() else 0
    count_file.write_text(str(n + 1))
    if mode == "pass" or (mode == "repair_once" and n >= 1):
        print(json.dumps({"result": "PASS — all 2 questions survive intent-stripping."}))
    elif mode == "no_rewrite":
        print(json.dumps({"result": "FLAGGED (1 of 2):\\nQ1 original: How to build X?\\nQ1 leakage: names goal"}))
    else:
        msg = "FLAGGED (1 of 2):\\nQ1 original: How to build X?\\nQ1 rewrite: How does A work?\\nQ1 leakage: goal"
        print(json.dumps({"result": msg}))
elif agent == "spec-research":
    (task_dir / "02-research.md").write_text("# Research: A and B\\n")
    if mode == "research_turn_cap":
        print(json.dumps({"subtype": "error_max_turns", "is_error": False, "result": "partial"}))
    else:
        print(json.dumps({"subtype": "success", "result": "docs/plans/demo/02-research.md written"}))
"""


class TestGoalBlindResearch(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = pathlib.Path(self._tmp.name)
        self.repo = self.root / "repo"
        (self.repo / "docs/plans/demo").mkdir(parents=True)
        (self.repo / "docs/plans/demo/00-ticket.md").write_text("secret ticket text\n")
        self.state = self.root / "state"
        self.state.mkdir()
        self.fake_claude = self.root / "fake-claude"
        self.fake_claude.write_text(FAKE_CLAUDE, encoding="utf-8")
        self.fake_claude.chmod(self.fake_claude.stat().st_mode | stat.S_IXUSR)

    def _run(self, mode="pass", source_ticket=None):
        env = os.environ.copy()
        env["FAKE_STATE_DIR"] = str(self.state)
        env["FAKE_MODE"] = mode
        cmd = [
            sys.executable,
            str(SCRIPT),
            "--ticket",
            "docs/plans/demo/00-ticket.md",
            "--task-dir",
            "docs/plans/demo",
            "--repo",
            str(self.repo),
            "--claude-bin",
            str(self.fake_claude),
        ]
        if source_ticket:
            cmd += ["--source-ticket", source_ticket]
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=15)
        calls = [json.loads(line) for line in (self.state / "calls.jsonl").read_text().splitlines()]
        return proc, calls

    def test_clean_pass_keeps_leak_check_and_research_goal_blind(self):
        proc, calls = self._run(mode="pass", source_ticket="tickets/foo/bar.md")
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertEqual([c["agent"] for c in calls], ["spec-questions", "spec-leak-check", "spec-research"])
        self.assertNotIn("00-ticket.md", calls[1]["prompt"])
        self.assertNotIn("00-ticket.md", calls[2]["prompt"])
        self.assertIn("exclude: !{docs/plans/demo/**,tickets/foo/**}", calls[2]["prompt"])
        self.assertIn("docs/plans/demo/02-research.md", proc.stdout)

    def test_bounded_two_cycle_repair_applies_rewrites_and_runs_research(self):
        proc, calls = self._run(mode="always_flag")
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertEqual(
            [c["agent"] for c in calls],
            [
                "spec-questions",
                "spec-leak-check",
                "spec-questions",
                "spec-leak-check",
                "spec-questions",
                "spec-leak-check",
                "spec-questions",
                "spec-research",
            ],
        )
        self.assertIn("rewrites applied after 2 cycles", proc.stdout)

    def test_missing_rewrite_stops_before_spec_research(self):
        proc, calls = self._run(mode="no_rewrite")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual([c["agent"] for c in calls], ["spec-questions", "spec-leak-check"])
        self.assertIn("not run (leak unresolved)", proc.stdout)

    def test_a_research_reply_that_stopped_at_its_turn_cap_is_not_reported_written(self):
        proc, calls = self._run(mode="research_turn_cap")
        self.assertNotEqual(proc.returncode, 0, msg=proc.stdout)
        self.assertEqual(calls[-1]["agent"], "spec-research")
        self.assertIn("error_max_turns", proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()

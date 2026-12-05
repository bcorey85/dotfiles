import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
CODE_DIR = pathlib.Path(os.environ.get("CODE_SCRIPT_DIR") or REPO_ROOT / "claude" / ".claude" / "scripts" / "code")
PLAN_EDIT = CODE_DIR / "plan_edit.py"
CODE_RELAY = CODE_DIR / "code_relay.py"

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_SYSTEM": "/dev/null",
}

SAMPLE_PLAN = """# Plan

## Phase Status

- [ ] Phase 1: Core setup (risk: low)
- [x] Phase 2: Already done (risk: low)

## Phase 1: Core setup

Do setup.

## References

- docs/ref.md
"""


class PlanEditAndRelayCountsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.env = {**os.environ, **GIT_ENV, "HOME": str(self.home)}

    def _run(self, script, *args, cwd=None):
        return subprocess.run(
            [sys.executable, str(script), *args],
            cwd=cwd or self.root,
            env=self.env,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_plan_edit_adds_deviation_ticks_phase_and_refuses_bad_edits(self):
        plan = self.root / "spec.md"
        plan.write_text(SAMPLE_PLAN)

        dev_res = self._run(PLAN_EDIT, "deviation", str(plan), "Phase 1: used helper X (ruling, 2026-12-05)")
        self.assertEqual(dev_res.returncode, 0, dev_res.stderr)
        after_dev = plan.read_text()
        self.assertIn("## Plan Deviations", after_dev)
        self.assertIn("- Phase 1: used helper X (ruling, 2026-12-05)", after_dev)
        self.assertLess(after_dev.index("## Plan Deviations"), after_dev.index("## References"))

        bad_multiline = self._run(PLAN_EDIT, "deviation", str(plan), "line one\nline two")
        self.assertEqual(bad_multiline.returncode, 2)

        tick_res = self._run(PLAN_EDIT, "tick", str(plan), "1")
        self.assertEqual(tick_res.returncode, 0, tick_res.stderr)
        self.assertIn("- [x] Phase 1: Core setup (risk: low)", plan.read_text())

        already_ticked = self._run(PLAN_EDIT, "tick", str(plan), "2")
        self.assertEqual(already_ticked.returncode, 2)

        unknown_verb = self._run(PLAN_EDIT, "rewrite", str(plan), "anything")
        self.assertEqual(unknown_verb.returncode, 2)

    def test_code_relay_prints_applied_skipped_and_open_counts_from_findings_record(self):
        repo = self.root / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-b", "master"], cwd=repo, env=self.env, check=True, capture_output=True)
        (repo / "a.py").write_text("x = 1\n")
        subprocess.run(["git", "add", "a.py"], cwd=repo, env=self.env, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=repo, env=self.env, check=True, capture_output=True)

        git_dir = pathlib.Path(
            subprocess.run(
                ["git", "rev-parse", "--absolute-git-dir"],
                cwd=repo,
                env=self.env,
                text=True,
                capture_output=True,
                check=True,
            ).stdout.strip()
        )
        phase_dir = git_dir / "code-phase"
        phase_dir.mkdir(parents=True)
        (phase_dir / "stop.md").write_text(
            "Phase 1 complete. All 7 findings handled.\n\nTo go on: /code resume\n"
        )
        packet = {
            "status": "converged",
            "iter": 1,
            "fixed": [{"finding": f"fix {i}", "file_line": f"a.py:{i}"} for i in range(1, 5)],
            "skipped_fp": [{"item": "skip 1", "reason": "false positive", "file_line": "a.py:5", "class": "bug"}],
            "blockers": [],
            "findings_remaining": [],
            "ask": [],
            "class_closure": "closed",
            "files_touched": ["a.py"],
            "nit": [
                {"finding": "nit 1", "file_line": "a.py:6"},
                {"finding": "nit 2", "file_line": "a.py:7"},
            ],
        }
        (phase_dir / "review.out").write_text(json.dumps(packet) + "\n")

        relayed = self._run(CODE_RELAY, cwd=repo)
        self.assertEqual(relayed.returncode, 0, relayed.stderr)
        self.assertIn("4 applied, 3 skipped, 0 open", relayed.stdout)


if __name__ == "__main__":
    unittest.main()

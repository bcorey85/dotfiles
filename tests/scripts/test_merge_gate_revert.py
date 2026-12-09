"""Tests for tools/merge_gate_revert.py and merge_gate.py pause / revert-rate self-pause."""
import datetime
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

_TESTS_DIR = pathlib.Path(__file__).resolve().parent
_SCRIPTS_DIR = _TESTS_DIR.parents[1] / "claude" / ".claude" / "scripts"
for _folder in (_TESTS_DIR, _SCRIPTS_DIR / "lib", _SCRIPTS_DIR / "tools", _SCRIPTS_DIR / "review"):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import merge_gate_state
import test_merge_gate
from gh_stub import GIT_ENV, GREEN, GhStub, listing, run_entry

REVERT_RELATIVE = f"{test_merge_gate.SCRIPTS_RELATIVE}/tools/merge_gate_revert.py"


class MergeGateRevertTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.seed = pathlib.Path(temp.name) / "seed"
        with unittest.mock.patch.dict(os.environ, GIT_ENV):
            test_merge_gate.build_seed(cls.seed)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = pathlib.Path(temp.name)
        self.state_dir = self.tmp / "merge-gate-state"
        config_dir = self.tmp / "claude-config"
        (config_dir / "sessions").mkdir(parents=True)
        self.agent_evals = self.tmp / "agent-evals"
        test_merge_gate.write(self.agent_evals, "bin/build_changes.py", test_merge_gate.STUB_BUILD_CHANGES)
        test_merge_gate.write(self.agent_evals, "exit-code", "0")
        self.gh = GhStub(self.tmp / "gh")
        self.gh.set_state(list=[listing(run_entry(1, GREEN))])
        environment = {
            **GIT_ENV,
            **self.gh.environment(),
            "CLAUDE_CONFIG_DIR": str(config_dir),
            "CLAUDE_CODE_SESSION_ID": "self-id",
            "REVIEW_GATE_DIR": str(self.tmp / "review-gate"),
            "AGENT_EVALS_DIR": str(self.agent_evals),
            "SUITE_MARKER": str(self.tmp / "suite-ran"),
            "MERGE_GATE_RUN_TIMEOUT": "0",
            merge_gate_state.STATE_DIR_ENV: str(self.state_dir),
        }
        patcher = unittest.mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("RULE_ANCHORS", None)
        self.remote = self.tmp / "origin.git"
        test_merge_gate.git(self.tmp, "clone", "-q", "--bare", str(self.seed), str(self.remote))
        self.main = self.tmp / "main"
        test_merge_gate.git(self.tmp, "clone", "-q", str(self.remote), str(self.main))
        self.lane = self.tmp / "lane"
        test_merge_gate.git(self.main, "worktree", "add", "-q", "-b", "lane", str(self.lane))
        test_merge_gate.write(self.agent_evals, "expected-lane", os.path.realpath(self.lane))

    def origin_master(self):
        return test_merge_gate.git(self.remote, "rev-parse", "master")

    def run_gate(self, *extra):
        script = self.main / test_merge_gate.GATE_RELATIVE
        return subprocess.run(
            [sys.executable, str(script), str(self.lane), *extra],
            capture_output=True,
            text=True,
            env=os.environ.copy(),
            check=False,
        )

    def run_revert(self, *args):
        script = self.main / REVERT_RELATIVE
        return subprocess.run(
            [sys.executable, str(script), *args],
            capture_output=True,
            text=True,
            env=os.environ.copy(),
            check=False,
        )

    def ready_lane(self, name):
        test_merge_gate.write(self.lane, name, "new\n")
        test_merge_gate.git(self.lane, "add", name)
        test_merge_gate.write(self.lane, test_merge_gate.NOTE_PATH, "A note.\n")
        test_merge_gate.git(self.lane, "add", test_merge_gate.NOTE_PATH)
        test_merge_gate.git(self.lane, "commit", "-qm", f"lane {name}")
        test_merge_gate.write_lane_credit(self.lane)

    def test_revert_last_merge_pushes_revert_and_pauses_gate(self):
        self.ready_lane("tests/scripts/added.txt")
        landed = self.run_gate()
        self.assertEqual(landed.returncode, 0, landed.stdout + landed.stderr)
        self.assertTrue((self.main / "tests/scripts/added.txt").exists())

        reverted = self.run_revert("--main", str(self.main))
        self.assertEqual(reverted.returncode, 0, reverted.stdout + reverted.stderr)
        self.assertFalse((self.main / "tests/scripts/added.txt").exists())
        self.assertEqual(self.origin_master(), test_merge_gate.git(self.main, "rev-parse", "HEAD"))
        pause_file = self.state_dir / merge_gate_state.PAUSE_FILE_NAME
        self.assertTrue(pause_file.exists())
        self.assertIn(str(pause_file), reverted.stdout)

        second = self.run_revert("--main", str(self.main))
        self.assertEqual(second.returncode, 1)

    def test_revert_without_main_uses_the_checkout_the_merge_row_records(self):
        self.ready_lane("tests/scripts/added.txt")
        landed = self.run_gate()
        self.assertEqual(landed.returncode, 0, landed.stdout + landed.stderr)
        reverted = self.run_revert()
        self.assertEqual(reverted.returncode, 0, reverted.stdout + reverted.stderr)
        self.assertFalse((self.main / "tests/scripts/added.txt").exists())

    def test_revert_for_a_checkout_passes_over_a_newer_row_of_another_checkout(self):
        self.ready_lane("tests/scripts/added.txt")
        landed = self.run_gate()
        self.assertEqual(landed.returncode, 0, landed.stdout + landed.stderr)
        merge_gate_state.record_merge("f" * 40, "master", self.tmp / "elsewhere")
        reverted = self.run_revert("--main", str(self.main))
        self.assertEqual(reverted.returncode, 0, reverted.stdout + reverted.stderr)
        self.assertFalse((self.main / "tests/scripts/added.txt").exists())

    def append_legacy_merge_row(self):
        self.state_dir.mkdir(parents=True, exist_ok=True)
        history_file = self.state_dir / merge_gate_state.HISTORY_FILE_NAME
        row = {"at": "2026-01-01T00:00:00.000Z", "base": "master", "commit": self.origin_master(), "event": "merge"}
        history_file.write_text(json.dumps(row) + "\n", encoding="utf-8")

    def test_revert_of_a_legacy_row_without_main_asks_for_main_and_pushes_nothing(self):
        self.append_legacy_merge_row()
        before = self.origin_master()
        refused = self.run_revert()
        self.assertEqual(refused.returncode, 1, refused.stdout + refused.stderr)
        self.assertIn("rerun with --main", refused.stdout)
        self.assertEqual(self.origin_master(), before)

    def test_revert_of_a_legacy_row_with_main_given_succeeds(self):
        self.ready_lane("tests/scripts/added.txt")
        landed = self.run_gate()
        self.assertEqual(landed.returncode, 0, landed.stdout + landed.stderr)
        history_file = self.state_dir / merge_gate_state.HISTORY_FILE_NAME
        rows = [json.loads(line) for line in history_file.read_text(encoding="utf-8").splitlines()]
        for row in rows:
            row.pop("main", None)
        history_file.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
        reverted = self.run_revert("--main", str(self.main))
        self.assertEqual(reverted.returncode, 0, reverted.stdout + reverted.stderr)
        self.assertFalse((self.main / "tests/scripts/added.txt").exists())

    def test_paused_gate_refuses_and_names_pause_file(self):
        paused = self.run_revert("pause", "--reason", "broken deploy")
        self.assertEqual(paused.returncode, 0, paused.stdout + paused.stderr)
        pause_file = self.state_dir / merge_gate_state.PAUSE_FILE_NAME
        self.assertTrue(pause_file.exists())

        before = self.origin_master()
        self.ready_lane("tests/scripts/while-paused.txt")
        refused = self.run_gate()
        self.assertEqual(refused.returncode, 1)
        self.assertIn(str(pause_file), refused.stdout)
        self.assertIn("broken deploy", refused.stdout)
        self.assertEqual(self.origin_master(), before)

    def test_resume_lifts_pause_and_allows_gate_merge(self):
        self.run_revert("pause", "--reason", "hold")
        resumed = self.run_revert("resume")
        self.assertEqual(resumed.returncode, 0, resumed.stdout + resumed.stderr)
        self.assertFalse((self.state_dir / merge_gate_state.PAUSE_FILE_NAME).exists())

        self.ready_lane("tests/scripts/after-resume.txt")
        landed = self.run_gate()
        self.assertEqual(landed.returncode, 0, landed.stdout + landed.stderr)
        self.assertTrue((self.main / "tests/scripts/after-resume.txt").exists())

    def test_self_pause_at_revert_rate_threshold(self):
        now = datetime.datetime.now(datetime.timezone.utc)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        history_file = self.state_dir / merge_gate_state.HISTORY_FILE_NAME
        rows = [
            {
                "at": (now - datetime.timedelta(days=idx)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "base": "master",
                "commit": f"{idx:040x}",
                "event": "merge",
            }
            for idx in range(5)
        ]
        rows.append({
            "at": now.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "event": "revert",
            "revert_commit": "f" * 40,
            "reverted_commit": f"{0:040x}",
        })
        history_file.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")

        before = self.origin_master()
        self.ready_lane("tests/scripts/over-threshold.txt")
        refused = self.run_gate()
        self.assertEqual(refused.returncode, 1)
        pause_file = self.state_dir / merge_gate_state.PAUSE_FILE_NAME
        self.assertTrue(pause_file.exists())
        self.assertIn(str(pause_file), refused.stdout)
        self.assertIn("20.0%", refused.stdout)
        self.assertEqual(self.origin_master(), before)

    def test_resume_after_self_pause_allows_next_gate_merge(self):
        now = datetime.datetime.now(datetime.timezone.utc)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        history_file = self.state_dir / merge_gate_state.HISTORY_FILE_NAME
        rows = [
            {
                "at": (now - datetime.timedelta(days=idx)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "base": "master",
                "commit": f"{idx:040x}",
                "event": "merge",
            }
            for idx in range(5)
        ]
        rows.append({
            "at": now.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "event": "revert",
            "revert_commit": "f" * 40,
            "reverted_commit": f"{0:040x}",
        })
        history_file.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")

        self.ready_lane("tests/scripts/after-self-pause.txt")
        refused = self.run_gate()
        self.assertEqual(refused.returncode, 1)

        resumed = self.run_revert("resume")
        self.assertEqual(resumed.returncode, 0, resumed.stdout + resumed.stderr)

        landed = self.run_gate()
        self.assertEqual(landed.returncode, 0, landed.stdout + landed.stderr)
        self.assertTrue((self.main / "tests/scripts/after-self-pause.txt").exists())

    def test_revert_rolls_back_local_commit_when_push_fails(self):
        self.ready_lane("tests/scripts/push-fail.txt")
        landed = self.run_gate()
        self.assertEqual(landed.returncode, 0, landed.stdout + landed.stderr)
        head_before = test_merge_gate.git(self.main, "rev-parse", "HEAD")

        test_merge_gate.git(self.main, "remote", "set-url", "--push", "origin", str(self.tmp / "missing.git"))
        failed = self.run_revert("--main", str(self.main))
        self.assertEqual(failed.returncode, 1)
        self.assertEqual(test_merge_gate.git(self.main, "rev-parse", "HEAD"), head_before)


if __name__ == "__main__":
    unittest.main()

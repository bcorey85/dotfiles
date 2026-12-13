"""Checks for deny_rule_check.py and its wiring into calibration_guard.py: a deny rule that the tracked settings
file holds and the live settings file lacks is reported by name.

Real files and a real git repo in a temporary folder; the hook runs by subprocess."""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.GATES_DIR))
sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import deny_rule_check

RULES = ["Read(.env)", "Bash(rm -rf:*)", "Bash(sudo:*)"]
SECRET = "hunter2-secret-value"
GIT_IDENTITY = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]


def settings_text(rules):
    return json.dumps({"permissions": {"deny": rules}, "env": {"API_TOKEN": SECRET}, "model": "other-key"})


class DenyRuleFixture(unittest.TestCase):
    """A fixture clone with no commit, and an empty live folder.

    `commit_rules` makes its claude/.claude/settings.json tracked.
    """

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name)
        self.clone = self.root / "clone"
        self.tracked_folder = self.clone / "claude" / ".claude"
        self.tracked_folder.mkdir(parents=True)
        self.home = self.root / "home"
        self.live = self.home / ".claude"
        self.live.mkdir(parents=True)
        self.git("init", "-q", "-b", "master")

    def git(self, *args):
        finished = subprocess.run(["git", *GIT_IDENTITY, *args], cwd=self.clone, capture_output=True, text=True)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        return finished.stdout.strip()

    def commit_rules(self, rules):
        (self.tracked_folder / "settings.json").write_text(settings_text(rules))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "settings")
        return self.git("rev-parse", "HEAD")

    def write_live(self, rules, name="settings.json"):
        (self.live / name).write_text(settings_text(rules))

    def report(self):
        return deny_rule_check.missing_rules_report(self.live, self.tracked_folder)


class ReportTest(DenyRuleFixture):
    def test_a_removed_rule_is_reported_by_name_and_no_other_rule_is(self):
        self.commit_rules(RULES)
        self.write_live(["Bash(rm -rf:*)", "Bash(sudo:*)"])
        report = self.report()
        self.assertIn("  - Read(.env)\n", report)
        self.assertNotIn("rm -rf", report)
        self.assertNotIn("sudo", report)

    def test_an_unchanged_file_reports_nothing(self):
        self.commit_rules(RULES)
        self.write_live(RULES)
        self.assertEqual(self.report(), "")

    def test_a_live_rule_the_tracked_copy_lacks_is_no_finding(self):
        self.commit_rules(RULES)
        self.write_live([*RULES, "Bash(extra:*)"])
        self.assertEqual(self.report(), "")

    def test_a_rule_moved_to_the_local_file_is_reported(self):
        self.commit_rules(RULES)
        self.write_live(RULES[:2])
        self.write_live(RULES[2:], "settings.local.json")
        lines = [line for line in self.report().splitlines() if line.startswith("  - ")]
        self.assertEqual(lines, [f"  - {RULES[2]}"])

    def test_a_broken_local_file_is_not_read(self):
        self.commit_rules(RULES)
        self.write_live(RULES)
        (self.live / "settings.local.json").write_text("{")
        self.assertEqual(self.report(), "")

    def test_missing_rules_come_in_tracked_order(self):
        self.commit_rules(RULES)
        self.write_live([])
        lines = [line for line in self.report().splitlines() if line.startswith("  - ")]
        self.assertEqual(lines, [f"  - {rule}" for rule in RULES])

    def test_no_tracked_copy_reports_nothing(self):
        self.write_live([])
        cases = {
            "no git repo": lambda: shutil.rmtree(self.clone / ".git"),
            "repo with no commit": lambda: self.git("init", "-q", "-b", "master"),
            "repo that does not track the file": self.commit_other_file,
        }
        for name, prepare in cases.items():
            with self.subTest(name):
                prepare()
                self.assertEqual(self.report(), "")

    def commit_other_file(self):
        (self.clone / "other.txt").write_text("x")
        self.git("init", "-q", "-b", "master")
        self.git("add", "other.txt")
        self.git("commit", "-q", "-m", "other")

    def test_no_live_settings_file_reports_nothing(self):
        self.commit_rules(RULES)
        self.write_live(RULES[:1], "settings.local.json")
        self.assertEqual(self.report(), "")

    def test_a_missing_clone_folder_reports_nothing(self):
        self.write_live([])
        self.assertEqual(deny_rule_check.missing_rules_report(self.live, self.root / "absent"), "")

    def test_a_broken_live_file_is_named_and_none_of_its_text_is_printed(self):
        self.commit_rules(RULES)
        marker = "LEAKED-MARKER"
        broken = {
            "invalid json": f'{{"env": {marker}'.encode(),
            "list at the top": f'["{marker}"]'.encode(),
            "deny is a string": f'{{"permissions": {{"deny": "{marker}"}}}}'.encode(),
            "permissions is a string": f'{{"permissions": "{marker}"}}'.encode(),
            "deny holds a number": f'{{"permissions": {{"deny": [1, "{marker}"]}}}}'.encode(),
            "invalid utf-8": b"\xff\xfe" + marker.encode(),
        }
        note = f"could not read {self.live / 'settings.json'} as settings"
        for case, content in broken.items():
            with self.subTest(case):
                (self.live / "settings.json").write_bytes(content)
                report = self.report()
                self.assertIn(note, report)
                self.assertNotIn(marker, report)

    def test_an_unreadable_live_file_counts_no_rule_so_every_tracked_rule_is_named(self):
        self.commit_rules(RULES)
        (self.live / "settings.json").write_text("{")
        lines = [line for line in self.report().splitlines() if line.startswith("  - ")]
        self.assertEqual(lines, [f"  - {rule}" for rule in RULES])

    def test_a_live_file_with_every_rule_and_a_stray_number_is_not_said_to_lack_or_hold_none(self):
        self.commit_rules(RULES)
        (self.live / "settings.json").write_text(json.dumps({"permissions": {"deny": [*RULES, 1]}}))
        report = self.report()
        self.assertNotIn("lacks them", report)
        self.assertIn("counted none of its rules", report)

    def test_a_rule_dropped_by_a_local_commit_that_origin_master_holds_is_reported(self):
        published = self.commit_rules(RULES)
        self.git("update-ref", "refs/remotes/origin/master", published)
        self.commit_rules(RULES[:2])
        self.write_live(RULES[:2])
        self.assertIn("  - Bash(sudo:*)\n", self.report())

    def test_a_rule_on_origin_master_that_head_never_held_is_no_finding(self):
        self.commit_rules(RULES)
        self.git("checkout", "-q", "-b", "other")
        self.commit_rules([*RULES, "Bash(pushed-elsewhere:*)"])
        self.git("update-ref", "refs/remotes/origin/master", "HEAD")
        self.git("checkout", "-q", "master")
        self.write_live(RULES)
        self.assertEqual(self.report(), "")

    def test_a_rule_head_added_that_origin_master_lacks_is_reported_when_removed_live(self):
        published = self.commit_rules(RULES[:2])
        self.git("update-ref", "refs/remotes/origin/master", published)
        self.commit_rules(RULES)
        self.write_live(RULES[:2])
        self.assertIn("  - Bash(sudo:*)\n", self.report())

    def test_head_rules_come_first_with_no_repeat_then_the_merge_base_extras(self):
        published = self.commit_rules(RULES)
        self.git("update-ref", "refs/remotes/origin/master", published)
        self.commit_rules([*RULES, "Bash(new:*)"])
        self.write_live([])
        lines = [line for line in self.report().splitlines() if line.startswith("  - ")]
        self.assertEqual(lines, [f"  - {rule}" for rule in [*RULES, "Bash(new:*)"]])

    def test_a_rule_head_dropped_is_reported_after_the_rules_head_holds(self):
        published = self.commit_rules(RULES)
        self.git("update-ref", "refs/remotes/origin/master", published)
        self.commit_rules([RULES[1], "Bash(new:*)"])
        self.write_live([])
        lines = [line for line in self.report().splitlines() if line.startswith("  - ")]
        expected = [RULES[1], "Bash(new:*)", RULES[0], RULES[2]]
        self.assertEqual(lines, [f"  - {rule}" for rule in expected])

    def test_no_env_value_or_other_key_reaches_the_output(self):
        self.commit_rules(RULES)
        self.write_live([])
        report = self.report()
        self.assertIn("  - Read(.env)\n", report)
        for text in (SECRET, "API_TOKEN", "other-key", "model"):
            self.assertNotIn(text, report)

    def test_the_live_files_are_unchanged_after_a_report(self):
        self.commit_rules(RULES)
        self.write_live(RULES[:1])
        (self.live / "settings.local.json").write_bytes(b"\xff not json")
        before = {file_path.name: file_path.read_bytes() for file_path in self.live.iterdir()}
        self.report()
        after = {file_path.name: file_path.read_bytes() for file_path in self.live.iterdir()}
        self.assertEqual(before, after)


class DeniedRulesTest(unittest.TestCase):
    def test_an_absent_permissions_or_deny_key_gives_no_rules(self):
        for text in ("{}", '{"permissions": {}}', '{"permissions": {"allow": ["x"]}}'):
            with self.subTest(text):
                self.assertEqual(deny_rule_check.denied_rules(text), [])

    def test_a_form_error_holds_nothing_from_the_file(self):
        with self.assertRaises(deny_rule_check.SettingsFormError) as raised:
            deny_rule_check.denied_rules('{"permissions": {"deny": "LEAKED-MARKER"}}')
        self.assertNotIn("LEAKED-MARKER", str(raised.exception))


class CalibrationGuardWiringTest(DenyRuleFixture):
    LOCK = json.dumps(
        {
            "file": "src/a.ts",
            "backup_path": "/tmp/a.ts.bak",
            "class": "off-by-one",
            "ts": "2026-10-01T10:00:00Z",
            "kind": "calibrate",
        }
    )

    def setUp(self):
        super().setUp()
        scripts = self.tracked_folder / "scripts"
        for folder in ("gates", "lib"):
            shutil.copytree(
                toolkit_paths.SCRIPTS_DIR / folder, scripts / folder, ignore=shutil.ignore_patterns("__pycache__")
            )
        self.guard = scripts / "gates" / "calibration_guard.py"
        self.commit_rules(RULES)
        self.write_live(RULES[1:2])

    def run_guard(self, *args, config_dir=None, lock=None):
        environment = {
            key: value for key, value in os.environ.items() if key not in ("CLAUDE_CONFIG_DIR", "XDG_STATE_HOME")
        }
        environment.update(HOME=str(self.home), TMPDIR=str(self.root))
        if config_dir is not None:
            environment["CLAUDE_CONFIG_DIR"] = str(config_dir)
        if lock is not None:
            lock_path = self.home / ".local" / "state" / "claude-calibration" / "lock.json"
            lock_path.parent.mkdir(parents=True)
            lock_path.write_text(lock)
        return subprocess.run([sys.executable, str(self.guard), *args], capture_output=True, text=True, env=environment)

    def test_the_missing_rule_prints_and_the_exit_code_is_zero(self):
        finished = self.run_guard()
        self.assertEqual(finished.returncode, 0)
        self.assertIn("  - Read(.env)\n", finished.stdout)
        self.assertIn("  - Bash(sudo:*)\n", finished.stdout)
        self.assertEqual(finished.stderr, "")

    def test_the_live_flag_prints_nothing(self):
        finished = self.run_guard("--live")
        self.assertEqual((finished.returncode, finished.stdout), (1, ""))
        self.assertEqual(finished.stderr, "")

    def test_the_live_flag_prints_nothing_when_the_check_fails_to_import(self):
        (self.guard.parent / "deny_rule_check.py").write_text("raise ImportError('broken')\n")
        finished = self.run_guard("--live")
        self.assertEqual((finished.returncode, finished.stdout, finished.stderr), (1, "", ""))

    def test_a_broken_tracked_copy_fails_open_with_one_stderr_line(self):
        (self.tracked_folder / "settings.json").write_text("{")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "broken")
        finished = self.run_guard()
        self.assertEqual((finished.returncode, finished.stdout), (0, ""))
        self.assertEqual(len(finished.stderr.splitlines()), 1)
        self.assertIn("deny_rule_check", finished.stderr)

    def test_the_seed_note_still_prints_after_the_report(self):
        finished = self.run_guard(lock=self.LOCK)
        self.assertEqual(finished.returncode, 0)
        report_at = finished.stdout.index("  - Read(.env)")
        seed_at = finished.stdout.index("UNRESTORED CALIBRATION SEED")
        self.assertLess(report_at, seed_at)

    def test_a_check_that_fails_to_import_leaves_the_seed_note_printed(self):
        (self.guard.parent / "deny_rule_check.py").write_text("raise ImportError('broken')\n")
        finished = self.run_guard(lock=self.LOCK)
        self.assertEqual(finished.returncode, 0)
        self.assertIn("UNRESTORED CALIBRATION SEED", finished.stdout)
        self.assertEqual(len(finished.stderr.splitlines()), 1)
        self.assertIn("deny_rule_check", finished.stderr)

    def test_the_config_dir_override_picks_the_live_folder(self):
        self.write_live(RULES)
        other = self.root / "other-config"
        other.mkdir()
        (other / "settings.json").write_text(settings_text(RULES[:2]))
        finished = self.run_guard(config_dir=other)
        self.assertEqual(finished.returncode, 0)
        self.assertIn("  - Bash(sudo:*)\n", finished.stdout)
        self.assertNotIn("rm -rf", finished.stdout)


if __name__ == "__main__":
    unittest.main()

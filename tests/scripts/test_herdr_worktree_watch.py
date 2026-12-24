"""Runs herdr-worktree-watch against stub herdr commands.

Checks what the watcher logs and shows when the forked workspace is still open and when it is gone.
"""

import json
import os
import pathlib
import subprocess
import tempfile
import time
import unittest

import toolkit_paths
from stubs import SCRIPT_LIB_DIR, add_lane, run_through_stow_symlink, write_stub

BIN_DIR = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin"
HERDR_WORKTREE_WATCH = pathlib.Path(os.environ.get("HERDR_WORKTREE_WATCH", BIN_DIR / "herdr-worktree-watch"))
LANES_CLI = pathlib.Path(os.environ.get("HERDR_LANES_CLI", toolkit_paths.TOOLS_DIR / "lanes.py"))
LANE_RECOVERY_LINES = ["workspace w1 closed. Recovery steps:", "1. herdr-lane-resume repo-fork"]
PANE_WITH_SESSION = '{"result":{"pane":{"agent":"claude","agent_session":{"value":"s1"}}}}'
PARENT_PANE = '{"result":{"pane":{"agent":"claude","agent_session":{"value":"parent1"}}}}'
PANE_WITHOUT_SESSION = '{"result":{"pane":null}}'
RESUME_PROMPT = "Go on with the work in this worktree; your brief is already in context."
WORKSPACE_ID_NOTE = "<ws> is the workspace id that step 1 prints (.result.workspace.workspace_id)"
TUIOS_FOCUS = "herdr-api workspace focus <ws> >/dev/null && "
RESUME_IN = "run CLAUDE_CODE_DISABLE_CRON=1 claude --resume in"
WORKSPACE_NOT_FOUND_COMMAND = 'echo \'{"error":{"code":"workspace_not_found"}}\' >&2; exit 1'


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


class HerdrWorktreeWatchTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(os.path.realpath(scratch.name))

        self.main_checkout = self.root / "repo"
        self.main_checkout.mkdir()
        git(self.main_checkout, "init", "-q", "-b", "master")
        git(
            self.main_checkout,
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@t",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "base",
        )
        self.worktree = self.root / "repo-fork"
        git(self.main_checkout, "worktree", "add", "-q", "-b", "fork", str(self.worktree))
        self.log = self.main_checkout / ".git" / "worktrees" / "repo-fork" / "herdr-worktree-watch.log"

        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.state_home = self.root / "state"
        self.herdr_calls = self.root / "herdr-calls"
        write_stub(
            self.bin_dir / "herdr",
            f"""printf "%s\\n" "$*" >> {self.herdr_calls}
exit 0""",
        )

    def recovery_lines(self, reopen=None, focus=""):
        """The numbered steps and the note on <ws> that the log holds for a fork session id of s1."""
        reopen = reopen or f"herdr worktree open --cwd {self.main_checkout} --path {self.worktree} --focus"
        return [
            f"1. {reopen}",
            f"2. {focus}herdr-dev --headless {self.worktree} <ws> s1 '{RESUME_PROMPT}'",
            WORKSPACE_ID_NOTE,
        ]

    def assert_recovery_steps(self, log_text, reopen=None, focus=""):
        log_lines = log_text.splitlines()
        for expected in self.recovery_lines(reopen, focus):
            self.assertIn(expected, log_lines)
        self.assertNotIn("ws=$(", log_text)
        self.assertNotIn("| jq", log_text)

    def stub_herdr_api(self, workspace_open, pane):
        workspace_command = "exit 0" if workspace_open else WORKSPACE_NOT_FOUND_COMMAND
        pane_command = "exit 1" if pane is None else f"echo '{pane}'"
        write_stub(
            self.bin_dir / "herdr-api",
            f"""case "$1 $2" in
    "pane get") {pane_command} ;;
    "workspace get") {workspace_command} ;;
esac""",
        )

    def run_watch(self, tuios=False, watch_seconds="0", parent_session="", lanes_cli=LANES_CLI):
        env = {
            key: value
            for key, value in os.environ.items()
            if key not in ("TUIOS_SOCKET", "HERDR_WORKTREE_WATCH_SECONDS")
        }
        env["HOME"] = str(self.root)
        env["HERDR_LANES_CLI"] = str(lanes_cli)
        env["XDG_STATE_HOME"] = str(self.state_home)
        if watch_seconds is not None:
            env["HERDR_WORKTREE_WATCH_SECONDS"] = watch_seconds
        env["PATH"] = f"{self.bin_dir}:{env['PATH']}"
        if tuios:
            env["TUIOS_SOCKET"] = str(self.root / "tuios.sock")
        return subprocess.run(
            [str(HERDR_WORKTREE_WATCH), "w1", str(self.worktree), str(self.main_checkout), "w1:p1", parent_session],
            env=env,
            capture_output=True,
            text=True,
        )

    def add_lane(self):
        """A lane entry for the fork, as herdr-worktree writes it for a lane: no session id yet."""
        env = dict(os.environ, XDG_STATE_HOME=str(self.state_home))
        self.record_fork_lane(env, self.worktree, self.main_checkout)

    def record_fork_lane(self, env, worktree, main_checkout):
        flags = ("--reports-to", "boss")
        add_lane(LANES_CLI, env, "repo-fork", worktree, main_checkout, "fork", *flags, brief="the brief")

    def lane_session_id(self):
        env = dict(os.environ, XDG_STATE_HOME=str(self.state_home))
        finished = subprocess.run(
            ["python3", str(LANES_CLI), "get", "repo-fork"], env=env, check=True, capture_output=True, text=True
        )
        return json.loads(finished.stdout)["entry"]["session_id"]

    def herdr_calls_text(self):
        return self.herdr_calls.read_text() if self.herdr_calls.exists() else ""

    def run_agy_watch(self, hcom_body):
        write_stub(self.bin_dir / "hcom", hcom_body)
        env = {key: value for key, value in os.environ.items() if key != "TUIOS_SOCKET"}
        env.update(HOME=str(self.root), HERDR_WORKTREE_WATCH_SECONDS="0", PATH=f"{self.bin_dir}:{os.environ['PATH']}")
        command = [str(HERDR_WORKTREE_WATCH), "--agy", "w1", str(self.worktree), str(self.main_checkout), "w1:p1", ""]
        return subprocess.run(command, env=env, capture_output=True, text=True, timeout=30)

    def agy_agents(self, status):
        agent = {
            "directory": str(self.worktree),
            "launch_context": {"pane_id": "w1:p1"},
            "tool": "agy",
            "hooks_bound": True,
            "process_bound": True,
            "status": status,
        }
        return f"echo '{json.dumps([agent])}'"

    def test_a_blocked_agy_lane_is_logged_and_notified(self):
        finished = self.run_agy_watch(self.agy_agents("blocked"))

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.log.read_text(), f"Agy lane {self.worktree} is blocked in pane w1:p1\n")
        self.assertIn("notification show", self.herdr_calls_text())

    def test_an_active_agy_lane_is_neither_logged_nor_notified(self):
        finished = self.run_agy_watch(self.agy_agents("active"))

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertFalse(self.log.exists())
        self.assertNotIn("notification", self.herdr_calls_text())

    def test_a_failed_hcom_list_is_reported_on_stderr(self):
        finished = self.run_agy_watch("echo 'hcom is down' >&2; exit 1")

        self.assertEqual(finished.returncode, 1)
        self.assertIn("hcom list failed: hcom is down", finished.stderr)

    def test_a_lane_entry_gets_the_forks_session_id(self):
        self.add_lane()
        self.stub_herdr_api(workspace_open=True, pane=PANE_WITH_SESSION)

        finished = self.run_watch()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.lane_session_id(), "s1")
        self.assertEqual(self.log.read_text(), "workspace w1 still open\n")

    def test_a_gone_workspace_with_a_stored_session_id_logs_only_the_lane_resume_step(self):
        for tuios in (False, True):
            with self.subTest(tuios=tuios):
                self.log.unlink(missing_ok=True)
                (self.state_home / "herdr-lanes" / "repo-fork.json").unlink(missing_ok=True)
                self.add_lane()
                self.stub_herdr_api(workspace_open=False, pane=PANE_WITH_SESSION)

                finished = self.run_watch(tuios=tuios)

                self.assertEqual(finished.returncode, 0, finished.stderr)
                self.assertEqual(self.log.read_text().splitlines(), LANE_RECOVERY_LINES)
                self.assertEqual(self.lane_session_id(), "s1")

    def test_an_entry_for_another_worktree_with_the_same_name_is_left_alone_and_the_manual_steps_stay(self):
        other_worktree = self.root / "other-clone" / "repo-fork"
        env = dict(os.environ, XDG_STATE_HOME=str(self.state_home))
        self.record_fork_lane(env, other_worktree, self.root / "other-clone")
        subprocess.run(
            ["python3", str(LANES_CLI), "set-session", "repo-fork", "other-id"],
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        self.stub_herdr_api(workspace_open=False, pane=PANE_WITH_SESSION)

        finished = self.run_watch()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.lane_session_id(), "other-id")
        log_text = self.log.read_text()
        self.assertNotIn("herdr-lane-resume", log_text)
        self.assert_recovery_steps(log_text)

    def test_an_entry_with_no_readable_fork_session_id_is_not_given_one_and_keeps_the_manual_steps(self):
        self.add_lane()
        self.stub_herdr_api(workspace_open=False, pane=PANE_WITHOUT_SESSION)

        finished = self.run_watch()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.lane_session_id(), "")
        self.assertIn(f"{RESUME_IN} {self.worktree}", self.log.read_text())

    def test_no_lane_entry_keeps_the_manual_recovery_steps_and_the_log_text(self):
        self.stub_herdr_api(workspace_open=False, pane=PANE_WITH_SESSION)

        finished = self.run_watch()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        log_text = self.log.read_text()
        self.assert_recovery_steps(log_text)
        self.assertEqual(len(log_text.splitlines()), 4)

    def test_a_lane_file_that_cannot_be_read_is_logged_not_taken_for_no_entry(self):
        lanes_stub = self.root / "unreadable-lanes.py"
        lanes_stub.write_text("import sys\nsys.stderr.write('bad lane file\\n')\nsys.exit(2)\n")
        self.stub_herdr_api(workspace_open=False, pane=PANE_WITH_SESSION)

        finished = self.run_watch(lanes_cli=lanes_stub)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        log_lines = self.log.read_text().splitlines()
        self.assertEqual(log_lines.count("lane repo-fork: lane lookup failed: bad lane file"), 1)
        self.assert_recovery_steps("\n".join(line for line in log_lines if "lookup failed" not in line))

    def test_stderr_noise_from_the_lane_lookup_still_finds_the_entry(self):
        self.add_lane()
        self.stub_herdr_api(workspace_open=False, pane=PANE_WITH_SESSION)
        real_python = toolkit_paths.REAL_PYTHON
        write_stub(self.bin_dir / "python3", f"echo 'WARN mise is not reachable' >&2\nexec {real_python} \"$@\"")

        finished = self.run_watch()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.log.read_text().splitlines(), LANE_RECOVERY_LINES)
        self.assertEqual(self.lane_session_id(), "s1")

    def test_a_warning_before_the_not_found_reply_still_logs_the_recovery_steps(self):
        self.add_lane()
        write_stub(
            self.bin_dir / "herdr-api",
            f"""case "$1 $2" in
    "pane get") echo '{PANE_WITH_SESSION}' ;;
    "workspace get") echo 'WARN stale socket ignored' >&2; {WORKSPACE_NOT_FOUND_COMMAND} ;;
esac""",
        )

        finished = self.run_watch()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.log.read_text().splitlines(), LANE_RECOVERY_LINES)

    def test_an_entry_whose_session_id_cannot_be_stored_logs_one_line_and_keeps_the_manual_steps(self):
        lanes_stub = self.root / "stub-lanes.py"
        lanes_stub.write_text(
            "import sys\n"
            "if sys.argv[1] == 'get':\n"
            '    print(\'{"entry": {"name": "repo-fork", "worktree": "'
            f'{self.worktree}", "session_id": ""}}}}\')\n'
            "else:\n"
            "    sys.stderr.write('boom\\n')\n"
            "    sys.exit(1)\n"
        )
        self.stub_herdr_api(workspace_open=False, pane=PANE_WITH_SESSION)

        finished = self.run_watch(lanes_cli=lanes_stub)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        log_lines = self.log.read_text().splitlines()
        self.assertEqual(log_lines[0], "lane repo-fork: session id not stored: boom")
        self.assertEqual(len(log_lines), 5)
        self.assert_recovery_steps("\n".join(log_lines[1:]))

    def test_a_workspace_that_is_still_open_is_logged_and_no_notification_is_shown(self):
        self.stub_herdr_api(workspace_open=True, pane=PANE_WITH_SESSION)

        finished = self.run_watch()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.log.read_text(), "workspace w1 still open\n")
        self.assertNotIn("notification", self.herdr_calls_text())

    def test_a_gone_workspace_logs_two_numbered_steps_with_literal_values_and_no_shell_capture(self):
        self.stub_herdr_api(workspace_open=False, pane=PANE_WITH_SESSION)

        finished = self.run_watch()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        log_text = self.log.read_text()
        self.assert_recovery_steps(log_text)
        self.assertEqual(len(log_text.splitlines()), 4)
        notification = self.herdr_calls_text()
        self.assertIn("notification show herdr-worktree: workspace closed", notification)
        self.assertIn(str(self.log), notification)

    def test_a_gone_workspace_with_no_session_id_logs_the_claude_resume_step(self):
        self.stub_herdr_api(workspace_open=False, pane=PANE_WITHOUT_SESSION)

        finished = self.run_watch()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        log_text = self.log.read_text()
        self.assertIn(f"{RESUME_IN} {self.worktree}", log_text)
        self.assertNotIn("herdr-dev", log_text)

    def test_a_pane_that_is_gone_still_logs_the_claude_resume_step(self):
        self.stub_herdr_api(workspace_open=False, pane=None)

        finished = self.run_watch()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn(f"{RESUME_IN} {self.worktree}", self.log.read_text())

    def test_the_watcher_waits_120_seconds_when_no_wait_is_set(self):
        self.stub_herdr_api(workspace_open=True, pane=PANE_WITH_SESSION)
        sleep_args = self.root / "sleep-args"
        write_stub(self.bin_dir / "sleep", f'echo "$*" > {sleep_args}')

        finished = self.run_watch(watch_seconds=None)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        # The script subtracts wall seconds already spent, so a loaded machine
        # that crosses a clock-second boundary during startup sleeps 119.
        slept = int(sleep_args.read_text().strip())
        self.assertIn(slept, (119, 120))

    def test_a_session_id_reported_after_the_agent_appears_is_polled_for(self):
        pane_calls = self.root / "pane-calls"
        write_stub(self.bin_dir / "sleep", "exit 0")
        write_stub(
            self.bin_dir / "herdr-api",
            f"""case "$1 $2" in
    "pane get")
        echo x >> {pane_calls}
        if [ "$(wc -l < {pane_calls})" -ge 2 ]; then
            echo '{PANE_WITH_SESSION}'
        else
            echo '{PANE_WITHOUT_SESSION}'
        fi ;;
    "workspace get") {WORKSPACE_NOT_FOUND_COMMAND} ;;
esac""",
        )

        finished = self.run_watch(watch_seconds="5")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assert_recovery_steps(self.log.read_text())

    def test_the_parent_session_id_reported_first_is_polled_past_and_the_fork_id_is_logged(self):
        pane_calls = self.root / "pane-calls"
        write_stub(self.bin_dir / "sleep", "exit 0")
        write_stub(
            self.bin_dir / "herdr-api",
            f"""case "$1 $2" in
    "pane get")
        echo x >> {pane_calls}
        if [ "$(wc -l < {pane_calls})" -ge 3 ]; then
            echo '{PANE_WITH_SESSION}'
        else
            echo '{PARENT_PANE}'
        fi ;;
    "workspace get") {WORKSPACE_NOT_FOUND_COMMAND} ;;
esac""",
        )

        finished = self.run_watch(watch_seconds="5", parent_session="parent1")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        log_text = self.log.read_text()
        self.assert_recovery_steps(log_text)
        self.assertNotIn("parent1", log_text)

    def test_a_pane_that_only_ever_reports_the_parent_session_logs_the_claude_resume_step(self):
        write_stub(self.bin_dir / "sleep", "exit 0")
        self.stub_herdr_api(workspace_open=False, pane=PARENT_PANE)

        finished = self.run_watch(watch_seconds="2", parent_session="parent1")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        log_text = self.log.read_text()
        self.assertIn(f"{RESUME_IN} {self.worktree}", log_text)
        self.assertNotIn("herdr-dev", log_text)

    def test_a_session_id_that_never_appears_is_polled_for_the_wait_by_wall_time_and_no_longer(self):
        self.stub_herdr_api(workspace_open=False, pane=PANE_WITHOUT_SESSION)
        started = time.monotonic()

        finished = self.run_watch(watch_seconds="2")

        elapsed = time.monotonic() - started
        self.assertEqual(finished.returncode, 0, finished.stderr)
        # SECONDS ticks on shell-start boundaries, so the loop can stop a second early.
        self.assertGreaterEqual(elapsed, 1)
        self.assertLess(elapsed, 3.5)
        self.assertIn(RESUME_IN, self.log.read_text())

    def test_the_wait_counts_time_spent_polling_not_only_the_sleeps(self):
        # Each poll takes a second; the sleeps are instant. A sleep-counting loop would poll 4 times.
        pane_calls = self.root / "pane-calls"
        write_stub(self.bin_dir / "sleep", "exit 0")
        write_stub(
            self.bin_dir / "herdr-api",
            f"""case "$1 $2" in
    "pane get") echo x >> {pane_calls}; /bin/sleep 1; echo '{PANE_WITHOUT_SESSION}' ;;
    "workspace get") exit 0 ;;
esac""",
        )

        finished = self.run_watch(watch_seconds="3")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertLessEqual(len(pane_calls.read_text().splitlines()), 3)

    def test_a_wait_that_is_not_a_whole_number_reports_the_bad_value_on_stderr_and_exits_non_zero(self):
        for bad_value in ("soon", "08"):
            with self.subTest(bad_value=bad_value):
                self.stub_herdr_api(workspace_open=True, pane=PANE_WITH_SESSION)

                finished = self.run_watch(watch_seconds=bad_value)

                self.assertEqual(finished.returncode, 1)
                self.assertIn(
                    f"HERDR_WORKTREE_WATCH_SECONDS must be a whole number of seconds, got: {bad_value}", finished.stderr
                )

    def test_a_session_id_found_after_one_poll_leaves_the_rest_of_the_wait_to_sleep(self):
        sleep_args = self.root / "sleep-args"
        pane_calls = self.root / "pane-calls"
        write_stub(self.bin_dir / "sleep", f'echo "$*" >> {sleep_args}')
        write_stub(
            self.bin_dir / "herdr-api",
            f"""case "$1 $2" in
    "pane get")
        echo x >> {pane_calls}
        if [ "$(wc -l < {pane_calls})" -ge 2 ]; then
            echo '{PANE_WITH_SESSION}'
        else
            echo '{PANE_WITHOUT_SESSION}'
        fi ;;
    "workspace get") exit 0 ;;
esac""",
        )

        finished = self.run_watch(watch_seconds="5")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        sleeps = sleep_args.read_text().splitlines()
        # The stub sleep is instant; the clock ticks in whole seconds, so a tick can land between the reads.
        self.assertIn(sleeps, (["1", "5"], ["1", "4"]))

    def test_recovery_steps_quote_a_path_with_a_space(self):
        spaced = self.root / "my repo"
        self.main_checkout.rename(spaced)
        git(spaced, "worktree", "repair", str(self.worktree))
        self.main_checkout = spaced
        self.log = spaced / ".git" / "worktrees" / "repo-fork" / "herdr-worktree-watch.log"
        self.stub_herdr_api(workspace_open=False, pane=PANE_WITH_SESSION)

        finished = self.run_watch()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn(
            f"1. herdr worktree open --cwd {str(spaced).replace(' ', chr(92) + ' ')} --path",
            self.log.read_text().splitlines()[1],
        )

    def test_under_tuios_no_notification_is_shown_and_step_one_creates_the_workspace_through_herdr_api(self):
        self.stub_herdr_api(workspace_open=False, pane=PANE_WITH_SESSION)

        finished = self.run_watch(tuios=True)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        log_text = self.log.read_text()
        reopen = f"herdr-api workspace create --cwd {self.worktree} --label repo-fork --focus"
        self.assert_recovery_steps(log_text, reopen, TUIOS_FOCUS)
        self.assertNotIn("herdr worktree open", log_text)
        self.assertNotIn("notification", self.herdr_calls_text())

    def test_a_workspace_check_that_fails_for_another_reason_is_not_reported_as_closed(self):
        write_stub(
            self.bin_dir / "herdr-api",
            f"""case "$1 $2" in
    "pane get") echo '{PANE_WITH_SESSION}' ;;
    "workspace get") echo '{{"error":{{"code":"server_unavailable"}}}}' >&2; exit 1 ;;
esac""",
        )

        finished = self.run_watch()

        self.assertEqual(finished.returncode, 1)
        self.assertIn("could not check workspace w1: ", finished.stderr)
        self.assertIn("server_unavailable", finished.stderr)
        self.assertNotIn("closed", finished.stderr)
        self.assertNotIn("notification", self.herdr_calls_text())

    def test_capture_apart_with_a_failed_mktemp_returns_1_and_says_so(self):
        write_stub(self.bin_dir / "mktemp", "exit 1")
        library = SCRIPT_LIB_DIR / "capture-apart.bash"
        env = {**os.environ, "PATH": f"{self.bin_dir}:{os.environ['PATH']}"}

        finished = subprocess.run(
            ["bash", "-c", 'source "$1"; capture_apart echo hi; echo "$?|$captured_err"', "bash", str(library)],
            env=env,
            capture_output=True,
            text=True,
        )

        self.assertEqual(finished.stdout.strip(), "1|capture_apart: mktemp failed")

    def test_the_script_finds_its_library_when_run_through_a_stow_symlink(self):
        finished = run_through_stow_symlink(HERDR_WORKTREE_WATCH, self.root / "symlink-run")

        self.assertEqual(finished.returncode, 1)
        self.assertTrue(finished.stderr.startswith("usage: herdr-worktree-watch "), finished.stderr)
        self.assertNotIn("toolkit-tools.bash", finished.stderr)


if __name__ == "__main__":
    unittest.main()

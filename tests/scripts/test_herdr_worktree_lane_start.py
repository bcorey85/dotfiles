"""Test lane launch, entry and watcher behavior."""

import os
import shutil
import subprocess
import time
import unittest

import toolkit_paths
from herdr_worktree_fixture import (
    BIN_DIR,
    CLAUDE_PANE,
    FORK_COMMAND,
    HERDR_WORKTREE,
    LANES_CLI,
    SESSION_PANE,
    SHELL_PANE,
    HerdrWorktreeFixture,
    git,
    git_output,
)
from stubs import copy_sourced_libs, write_stub


class HerdrWorktreeLaneStartTest(HerdrWorktreeFixture):
    def test_a_fork_from_a_linked_worktree_starts_the_forked_session_on_the_prompt_file(self):
        herdr_dev_args = self.stub_fork(CLAUDE_PANE)
        brief = 'Fix the "limit" bug.\nThe fork owns it now.\n'
        brief_file = self.root / "brief.md"
        brief_file.write_text(brief)

        finished = self.run_herdr_worktree(
            self.linked_worktree, "--fork", "--prompt-file", str(brief_file), "fix/new-thing"
        )

        self.assertEqual(finished.returncode, 0, finished.stderr)
        herdr_dev_values = herdr_dev_args.read_text().split("\0")
        self.assertEqual(herdr_dev_values[0], "--headless")
        self.assertEqual(herdr_dev_values[3:5], ["s1", brief.rstrip("\n")])

    def test_a_brief_without_fork_opens_a_headless_lane_on_an_empty_session_id_with_entry_and_watcher(self):
        herdr_dev_args = self.stub_fork(CLAUDE_PANE)
        watch_args = self.stub_watcher()

        finished = self.run_herdr_worktree(
            self.linked_worktree, "--prompt", "Fix it.", "fix/new-thing", session_id="s1"
        )

        self.assertEqual(finished.returncode, 0, finished.stderr)
        herdr_dev_values = herdr_dev_args.read_text().split("\0")
        self.assertEqual(herdr_dev_values[0], "--headless")
        self.assertEqual(herdr_dev_values[3:5], ["", "Fix it."])
        self.assertEqual(self.lane_entry("repo-new-thing")["brief"], "Fix it.")
        self.wait_for_file(watch_args)
        worktree = self.root / "repo-new-thing"
        self.assertEqual(
            watch_args.read_text().splitlines(), ["w1", str(worktree), str(self.main_checkout), "w1:p1", ""]
        )

    def test_a_brief_without_fork_whose_pane_never_shows_claude_exits_non_zero(self):
        self.stub_fork(SHELL_PANE)
        watch_args = self.stub_watcher()

        finished = self.run_herdr_worktree(
            self.linked_worktree, "--prompt", "Fix it.", "fix/new-thing", fork_start_timeout="1"
        )

        self.assertNotEqual(finished.returncode, 0)
        time.sleep(0.5)
        self.assertFalse(watch_args.exists())

    def test_an_empty_brief_file_exits_non_zero_naming_the_file(self):
        self.stub_fork(CLAUDE_PANE)
        brief_file = self.root / "empty-brief.md"
        brief_file.write_text("")

        finished = self.run_herdr_worktree(self.linked_worktree, "--prompt-file", str(brief_file), "fix/new-thing")

        self.assertNotEqual(finished.returncode, 0)
        self.assertIn(f"the brief is empty: {brief_file}", finished.stderr)

    def test_an_empty_prompt_exits_non_zero_and_opens_no_worktree(self):
        self.stub_fork(CLAUDE_PANE)

        finished = self.run_herdr_worktree(self.linked_worktree, "--prompt", "", "fix/new-thing")

        self.assertNotEqual(finished.returncode, 0)
        self.assertIn("the brief is empty", finished.stderr)
        self.assertIsNone(self.lane_entry("repo-new-thing"))

    def test_a_run_without_fork_opens_the_layout_with_its_hunk_pane(self):
        herdr_dev_args = self.stub_fork(CLAUDE_PANE)

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        herdr_dev_values = herdr_dev_args.read_text().split("\0")
        self.assertNotIn("--headless", herdr_dev_values)
        self.assertEqual(herdr_dev_values[0], str(self.root / "repo-new-thing"))

    def test_a_fork_writes_a_lane_entry_with_the_brief_worktree_branch_and_sender_before_the_session_id_is_known(self):
        self.stub_fork(CLAUDE_PANE)

        finished = self.run_herdr_worktree(
            self.linked_worktree, "--fork", "--prompt", "Fix it.\nGo on.", "fix/new-thing"
        )

        self.assertEqual(finished.returncode, 0, finished.stderr)
        entry = self.lane_entry("repo-new-thing")
        self.assertEqual(entry["worktree"], str(self.root / "repo-new-thing"))
        self.assertEqual(entry["branch"], "fix/new-thing")
        self.assertEqual(entry["brief"], "Fix it.\nGo on.")
        self.assertEqual(entry["session_id"], "")
        self.assertEqual(entry["reports_to"], "orchestrator")
        self.assertEqual(entry["base_commit"], git_output(self.linked_worktree, "rev-parse", "linked"))

    def test_the_lane_entry_holds_the_sender_session_id(self):
        self.stub_fork(CLAUDE_PANE)

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        entry = self.lane_entry("repo-new-thing")
        self.assertEqual(entry["orchestrator"], "s1")
        self.assertEqual(entry["reports_to"], "orchestrator")

    def test_a_lane_started_by_a_and_reowned_to_b_lists_b_as_its_live_owner(self):
        self.stub_fork(CLAUDE_PANE)
        self.add_session_row("second", "s2", "other-session")
        status_bin = self.root / "status-bin"
        status_bin.mkdir()
        write_stub(status_bin / "herdr-api", """echo '{"result":{"agents":[]}}'""")

        def listed_owner():
            env = dict(
                os.environ,
                XDG_STATE_HOME=str(self.state_home),
                CLAUDE_CONFIG_DIR=str(self.config_dir),
                LANE_STATUS_MIN_MEMORY_GB="0",
                PATH=f"{status_bin}:{os.environ['PATH']}",
            )
            listed = subprocess.run(
                ["python3", str(toolkit_paths.TOOLS_DIR / "lane_status.py"), "--git"],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(listed.returncode, 0, listed.stderr)
            lines = [line for line in listed.stdout.splitlines() if line.startswith("repo-new-thing: ")]
            self.assertEqual(1, len(lines), listed.stdout)
            return lines[0].rsplit(", ", 1)[1]

        started = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertEqual("owner orchestrator (live)", listed_owner())

        env = dict(
            os.environ,
            XDG_STATE_HOME=str(self.state_home),
            CLAUDE_CONFIG_DIR=str(self.config_dir),
            HERDR_LANES_CLI=str(LANES_CLI),
            HERDR_SESSION_PANE=str(SESSION_PANE),
            PATH=str(self.bin_dir) + ":" + os.environ["PATH"],
        )
        reowned = subprocess.run(
            [str(BIN_DIR / "herdr-lane-resume"), "--reown", "repo-new-thing", "s2"],
            env=env,
            capture_output=True,
            text=True,
        )

        self.assertEqual(reowned.returncode, 0, reowned.stderr)
        self.assertEqual("owner other-session (live)", listed_owner())

    def test_a_fork_whose_worktree_head_cannot_be_read_still_starts_and_the_entry_has_no_base_commit(self):
        self.stub_fork(CLAUDE_PANE)
        real_git = shutil.which("git")
        write_stub(
            self.bin_dir / "git", f'case " $* " in *" rev-parse --verify HEAD "*) exit 1;; esac\nexec {real_git} "$@"'
        )

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Fix it.", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        entry = self.lane_entry("repo-new-thing")
        self.assertEqual(entry["branch"], "fix/new-thing")
        self.assertNotIn("base_commit", entry)

    def test_a_fork_from_a_prompt_file_stores_the_brief_the_fork_is_sent(self):
        herdr_dev_args = self.stub_fork(CLAUDE_PANE)
        brief_file = self.root / "brief.md"
        brief_file.write_text("Fix the bug.\nGo on.\n")

        finished = self.run_herdr_worktree(
            self.linked_worktree, "--fork", "--prompt-file", str(brief_file), "fix/new-thing"
        )

        self.assertEqual(finished.returncode, 0, finished.stderr)
        sent_brief = herdr_dev_args.read_text().split("\0")[4]
        self.assertEqual(self.lane_entry("repo-new-thing")["brief"], sent_brief)

    def test_a_fork_whose_sender_cannot_be_named_writes_the_entry_with_no_reports_to(self):
        self.stub_fork(CLAUDE_PANE)
        (self.config_dir / "sessions" / f"{os.getpid()}.json").unlink()

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        entry = self.lane_entry("repo-new-thing")
        self.assertEqual(entry["reports_to"], "")
        self.assertNotIn("orchestrator", entry)

    def test_a_lane_replaces_a_stale_entry_of_the_same_label_with_no_live_worktree(self):
        for lane_flags in (["--fork"], []):
            with self.subTest(lane_flags=lane_flags):
                self.stub_fork(CLAUDE_PANE)
                env = dict(os.environ, XDG_STATE_HOME=str(self.state_home))
                gone = self.root / "gone"
                subprocess.run(
                    [
                        "python3",
                        str(LANES_CLI),
                        "add",
                        "--name",
                        "repo-new-thing",
                        "--worktree",
                        str(gone),
                        "--main-checkout",
                        str(self.main_checkout),
                        "--branch",
                        "old",
                        "--reports-to",
                        "someone",
                    ],
                    input="old",
                    env=env,
                    capture_output=True,
                    text=True,
                    check=True,
                )

                try:
                    finished = self.run_herdr_worktree(
                        self.linked_worktree, *lane_flags, "--prompt", "new brief", "fix/new-thing"
                    )

                    self.assertEqual(finished.returncode, 0, finished.stderr)
                    entry = self.lane_entry("repo-new-thing")
                    self.assertEqual(entry["brief"], "new brief")
                    self.assertEqual(entry["reports_to"], "orchestrator")
                    self.assertEqual(entry["worktree"], str(self.root / "repo-new-thing"))
                finally:
                    git(self.main_checkout, "worktree", "remove", "--force", str(self.root / "repo-new-thing"))
                    git(self.main_checkout, "branch", "-D", "fix/new-thing")

    def test_a_lane_does_not_remove_a_live_lane_entry_for_another_worktree(self):
        self.stub_fork(CLAUDE_PANE)
        other_wt = self.root / "other-live-wt"
        other_wt.mkdir()
        env = dict(os.environ, XDG_STATE_HOME=str(self.state_home))
        subprocess.run(
            [
                "python3",
                str(LANES_CLI),
                "add",
                "--name",
                "repo-new-thing",
                "--worktree",
                str(other_wt),
                "--main-checkout",
                str(self.main_checkout),
                "--branch",
                "old",
                "--reports-to",
                "someone",
            ],
            input="old brief",
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )

        finished = self.run_herdr_worktree(self.linked_worktree, "--prompt", "new brief", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        entry = self.lane_entry("repo-new-thing")
        self.assertEqual(entry["worktree"], str(other_wt))
        self.assertEqual(entry["brief"], "old brief")
        self.assertIn("lane entry not written:", finished.stderr)

    def test_a_run_without_fork_writes_no_lane_entry(self):
        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIsNone(self.lane_entry("repo-new-thing"))

    def test_a_lane_entry_that_cannot_be_written_warns_with_the_file_and_the_fork_still_starts(self):
        self.stub_fork(CLAUDE_PANE)
        watch_args = self.stub_watcher()
        self.state_home.write_text("a file where the state folder should be")

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        lane_file = self.state_home / "herdr-lanes" / "repo-new-thing.json"
        self.assertIn(f"herdr-worktree: lane entry not written: lanes: {lane_file}: ", finished.stderr)
        self.assertIn("herdr-lane-resume will not know this lane", finished.stderr)
        self.wait_for_file(watch_args)

    def test_a_missing_lanes_script_warns_and_the_fork_still_starts(self):
        self.stub_fork(CLAUDE_PANE)
        watch_args = self.stub_watcher()
        finished = self.run_herdr_worktree(
            self.linked_worktree,
            "--fork",
            "--prompt",
            "Go on.",
            "fix/new-thing",
            lanes_cli=self.root / "no-such-lanes.py",
        )

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("herdr-worktree: lane entry not written: ", finished.stderr)
        self.assertNotIn("the lane file is", finished.stderr)
        self.wait_for_file(watch_args)

    def test_a_fork_whose_pane_never_shows_claude_exits_non_zero_naming_the_pane_and_its_command(self):
        self.stub_fork(SHELL_PANE)
        watch_args = self.stub_watcher()

        finished = self.run_herdr_worktree(
            self.linked_worktree, "--fork", "--prompt", "Fix it.", "fix/new-thing", fork_start_timeout="1"
        )

        self.assertNotEqual(finished.returncode, 0)
        self.assertIn("w1:p1", finished.stderr)
        self.assertIn(FORK_COMMAND, finished.stderr)
        time.sleep(0.5)
        self.assertFalse(watch_args.exists())

    def test_a_fork_whose_pane_shows_claude_starts_the_watcher_on_the_new_workspace(self):
        self.stub_fork(CLAUDE_PANE)
        watch_args = self.stub_watcher()

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.wait_for_file(watch_args)
        worktree = self.root / "repo-new-thing"
        self.assertEqual(
            watch_args.read_text().splitlines(), ["w1", str(worktree), str(self.main_checkout), "w1:p1", "s1"]
        )
        self.assertIn("herdr-worktree: watching workspace w1 for 120s; recovery steps go to", finished.stderr)

    def test_a_watcher_that_fails_leaves_its_message_in_the_watch_log(self):
        self.stub_fork(CLAUDE_PANE)
        write_stub(self.bin_dir / "herdr-worktree-watch", 'echo "watcher blew up" >&2\nexit 3')

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        watch_log = self.main_checkout / ".git" / "worktrees" / "repo-new-thing" / "herdr-worktree-watch.log"
        self.wait_for_file(watch_log)
        self.assertEqual(watch_log.read_text(), "watcher blew up\n")

    def stub_launcher(self, name):
        """A launcher that records its argv, one per line, then runs the command it was given."""
        launcher_args = self.root / f"{name}-args"
        write_stub(self.bin_dir / name, f'printf "%s\\n" "$@" > {launcher_args}\nexec "$@"')
        return launcher_args

    def path_without_setsid(self):
        """A folder of links to every command on PATH except setsid."""
        links = self.root / "path-without-setsid"
        links.mkdir()
        for path_dir in os.environ["PATH"].split(os.pathsep):
            if not os.path.isdir(path_dir):
                continue
            for name in os.listdir(path_dir):
                if name != "setsid" and not os.path.lexists(links / name):
                    os.symlink(os.path.join(path_dir, name), links / name)
        return str(links)

    def test_the_watcher_is_launched_through_setsid(self):
        self.stub_fork(CLAUDE_PANE)
        watch_args = self.stub_watcher()
        setsid_args = self.stub_launcher("setsid")

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.wait_for_file(setsid_args)
        self.assertEqual(setsid_args.read_text().splitlines()[0], str(self.bin_dir / "herdr-worktree-watch"))
        self.wait_for_file(watch_args)

    def test_the_watcher_falls_back_to_a_perl_setsid_when_setsid_is_missing(self):
        self.stub_fork(CLAUDE_PANE)
        watch_args = self.stub_watcher()
        perl_args = self.root / "perl-args"
        real_perl = shutil.which("perl")
        write_stub(self.bin_dir / "perl", f'printf "%s\\n" "$@" > {perl_args}\nexec {real_perl} "$@"')

        finished = self.run_herdr_worktree(
            self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing", base_path=self.path_without_setsid()
        )

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.wait_for_file(perl_args)
        perl_lines = perl_args.read_text().splitlines()
        self.assertEqual(perl_lines[0], "-MPOSIX")
        # The perl program is one multi-line argument, so it spans several lines of the record.
        separator = perl_lines.index("--")
        self.assertIn("POSIX::setsid()", "\n".join(perl_lines[2:separator]))
        self.assertEqual(perl_lines[separator + 1], str(self.bin_dir / "herdr-worktree-watch"))
        self.wait_for_file(watch_args)

    def test_a_fork_with_a_helper_not_yet_stowed_fails_naming_it_and_prints_no_watch_line(self):
        for helper in ("herdr-worktree-watch", "detach"):
            with self.subTest(helper=helper):
                self.stub_fork(CLAUDE_PANE)
                self.stub_watcher()
                (self.bin_dir / helper).chmod(0o644)
                self.addCleanup((self.bin_dir / helper).chmod, 0o755)

                finished = self.run_herdr_worktree(
                    self.linked_worktree, "--fork", "--prompt", "Go on.", f"fix/new-thing-{helper}"
                )

                self.assertNotEqual(finished.returncode, 0)
                self.assertIn(f"missing helpers: {self.bin_dir / helper};", finished.stderr)
                self.assertNotIn("watching workspace", finished.stderr)
                self.assertFalse((self.root / f"repo-new-thing-{helper}").exists())
                self.assertFalse(self.herdr_args.exists())

    def test_a_fork_with_both_helpers_missing_names_both_and_the_stow_command_for_the_real_checkout(self):
        spaced_bin_dir = self.root / "spaced bin"
        self.bin_dir.rename(spaced_bin_dir)
        self.bin_dir = spaced_bin_dir
        self.stub_fork(CLAUDE_PANE)
        (self.bin_dir / "detach").unlink()
        (self.bin_dir / "herdr-worktree-watch").unlink()
        checkout = self.root / "dotfiles checkout"
        real_bin = checkout / "scripts" / ".local" / "bin"
        real_bin.mkdir(parents=True)
        real_script = real_bin / "herdr-worktree"
        shutil.copy(HERDR_WORKTREE, real_script)
        copy_sourced_libs(checkout / "scripts" / ".local")
        # The library exists only beside the real script, so a source line that skips the links fails.
        shutil.rmtree(self.root / "lib")
        stowed_script = self.bin_dir / "herdr-worktree"
        stowed_script.unlink()
        stowed_script.symlink_to(os.path.relpath(real_script, self.bin_dir))

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertEqual(len(finished.stderr.splitlines()), 1, finished.stderr)
        escaped_bin_dir = str(self.bin_dir).replace(" ", chr(92) + " ")
        self.assertIn(f"{escaped_bin_dir}/detach {escaped_bin_dir}/herdr-worktree-watch;", finished.stderr)
        self.assertIn(f'stow -d {str(checkout).replace(" ", chr(92) + " ")} -t "$HOME" -R scripts', finished.stderr)
        self.assertFalse((self.root / "repo-new-thing").exists())
        self.assertFalse(self.herdr_args.exists())

    def test_a_fork_with_a_bad_watch_wait_fails_before_creating_anything(self):
        self.stub_fork(CLAUDE_PANE)

        finished = self.run_herdr_worktree(
            self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing", watch_seconds="08"
        )

        self.assertNotEqual(finished.returncode, 0)
        self.assertIn("HERDR_WORKTREE_WATCH_SECONDS must be a whole number of seconds, got: 08", finished.stderr)
        self.assertFalse((self.root / "repo-new-thing").exists())
        self.assertFalse(self.herdr_args.exists())

    def test_a_fork_with_a_bad_fork_timeout_fails_before_creating_anything(self):
        self.stub_fork(CLAUDE_PANE)

        for bad_value in ("abc", "0"):
            with self.subTest(bad_value=bad_value):
                finished = self.run_herdr_worktree(
                    self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing", fork_start_timeout=bad_value
                )

                self.assertNotEqual(finished.returncode, 0)
                self.assertIn(
                    f"HERDR_WORKTREE_FORK_TIMEOUT must be a whole number of seconds, at least 1, got: {bad_value}",
                    finished.stderr,
                )
                self.assertFalse((self.root / "repo-new-thing").exists())
                self.assertFalse(self.herdr_args.exists())

    def test_a_create_reply_without_a_workspace_id_exits_1_and_runs_no_pane_or_watcher_command(self):
        write_stub(self.bin_dir / "herdr", "echo '{\"result\":{}}'")
        other_calls = self.root / "other-calls"
        for name in ("herdr-dev", "herdr-worktree-watch"):
            write_stub(self.bin_dir / name, f"echo {name} >> {other_calls}")
        # The claim step asks the current pane for its session name, so that call is not a pane command here.
        write_stub(self.bin_dir / "herdr-api", f'[ "$*" = "pane current" ] || echo herdr-api >> {other_calls}')

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertIn('herdr-worktree: create reply has no workspace id: {"result":{}}', finished.stderr)
        time.sleep(0.5)
        self.assertFalse(other_calls.exists())

    def test_a_run_without_fork_starts_no_watcher(self):
        watch_args = self.stub_watcher()

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        time.sleep(0.5)
        self.assertFalse(watch_args.exists())
        self.assertNotIn("watching workspace", finished.stderr)

    def test_the_lane_sweep_runs_before_the_workspace_is_created(self):
        sweep_saw = self.root / "sweep-saw"
        sweep_body = (
            f"if [ -e {self.herdr_args} ]; then echo workspace-existed > {sweep_saw}; "
            f"else echo first > {sweep_saw}; fi; echo closed-x"
        )
        write_stub(self.bin_dir / "herdr-lane-sweep", sweep_body)

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(sweep_saw.read_text().strip(), "first")
        self.assertIn("closed-x", finished.stderr)
        self.assertNotIn("closed-x", finished.stdout)
        self.assertTrue(self.herdr_args.exists())

    def test_a_failing_lane_sweep_warns_and_the_run_goes_on(self):
        write_stub(self.bin_dir / "herdr-lane-sweep", "echo sweep-output; exit 1")

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("herdr-worktree: lane sweep failed; the run goes on", finished.stderr)
        self.assertIn("sweep-output", finished.stderr)
        self.assertTrue(self.herdr_args.exists())

    def test_a_run_with_a_bad_argument_never_calls_the_lane_sweep(self):
        sweep_calls = self.stub_recording_sweep()

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "fix/new-thing")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertIn("--fork needs a brief", finished.stderr)
        self.assertFalse(sweep_calls.exists())

    def test_a_run_outside_a_git_repo_never_calls_the_lane_sweep(self):
        sweep_calls = self.stub_recording_sweep()
        outside = self.root / "not-a-repo"
        outside.mkdir()

        finished = self.run_herdr_worktree(outside, "fix/new-thing")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertIn("not inside a git repo", finished.stderr)
        self.assertFalse(sweep_calls.exists())

    def test_a_fork_without_a_claude_pane_never_calls_the_lane_sweep(self):
        sweep_calls = self.stub_recording_sweep()
        write_stub(self.bin_dir / "herdr-api", "exit 0")

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertIn("--fork needs a claude pane", finished.stderr)
        self.assertFalse(sweep_calls.exists())

    def test_help_names_the_recovery_steps(self):
        finished = self.run_herdr_worktree(self.linked_worktree, "--help")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("1. herdr worktree open --cwd", finished.stdout)
        self.assertIn("1. herdr-api workspace create --cwd <worktree>", finished.stdout)
        self.assertIn("2. herdr-dev --headless <worktree> <ws> <lane session id>", finished.stdout)
        self.assertIn("herdr-api workspace focus <ws> >/dev/null && ", finished.stdout)
        self.assertIn("CLAUDE_CODE_DISABLE_CRON=1 claude --resume", finished.stdout)
        self.assertNotIn("ws=$(", finished.stdout)

    def test_pnpm_found_only_in_the_default_mise_shims_folder_still_installs(self):
        installs = self.root / "installs"
        shims_dir = self.root / ".local" / "share" / "mise" / "shims"
        shims_dir.mkdir(parents=True)
        write_stub(shims_dir / "pnpm", f'echo "$PWD pnpm $*" >> {installs}')
        self.commit_lockfiles("pnpm-lock.yaml")

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        worktree = self.root / "repo-new-thing"
        self.assertEqual(installs.read_text().splitlines(), [f"{worktree} pnpm install --frozen-lockfile"])

    def test_the_lane_sweep_is_found_from_the_scripts_real_path_when_run_through_a_stow_symlink(self):
        real_bin = self.root / "dotfiles" / "scripts" / ".local" / "bin"
        real_bin.mkdir(parents=True)
        shutil.copy(HERDR_WORKTREE, real_bin / "herdr-worktree")
        copy_sourced_libs(real_bin.parent)
        sweep_calls = self.root / "stow-sweep-calls"
        write_stub(real_bin / "herdr-lane-sweep", f"echo called >> {sweep_calls}")
        (self.bin_dir / "herdr-worktree").unlink()
        (self.bin_dir / "herdr-worktree").symlink_to(real_bin / "herdr-worktree")

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertTrue(sweep_calls.exists(), finished.stderr)
        self.assertNotIn("lane sweep failed", finished.stderr)


if __name__ == "__main__":
    unittest.main()

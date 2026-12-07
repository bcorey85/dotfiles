"""Checks for `review_fix.py launch` (review_launch.py): what a launch consumes from the code-fork run folder, and which
earlier loops it stops.

Set REVIEW_FIX_SCRIPT to run against another copy of review_fix.py."""
import argparse
import contextlib
import io
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import fake_ledger
import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
sys.path.insert(0, str(toolkit_paths.REVIEW_DIR))
sys.path.insert(0, str(toolkit_paths.CODE_DIR))
import code_wait
import handback_store
import merge_free_base
import process_group
import resume_review_gate
import review_fix_names
import review_launch
import reviewed_tree
import reviewer_dispatch
import stop_file_names

SCRIPT = pathlib.Path(os.environ.get("REVIEW_FIX_SCRIPT") or toolkit_paths.REVIEW_DIR / "review_fix.py")
SESSION = "11111111-aaaa-bbbb-cccc-222222222222"
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_SYSTEM": "/dev/null",
}
FINDINGS = "- README.md:1 the greeting is wrong\n"
HANDOFF = "Fix the greeting.\n"
WAIT_SECONDS = 10


def process_is_running(pid):
    command = process_group.command_line(pid)
    return bool(command) and "<defunct>" not in command


def wait_until_gone(pid):
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        if not process_is_running(pid):
            return True
        time.sleep(0.1)
    return False


FOLD_NOTE = "; what merge commits brought in is folded into that base."


class ReviewLaunchTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.temp_root = pathlib.Path(temp_dir.name)
        self.ledger_env = fake_ledger.install(self.temp_root)
        self.loop_stub = self.temp_root / "loop_stub.py"
        self.loop_stub.write_text("import time\ntime.sleep(60)\n")
        self.repo = self.make_repo("myrepo")
        self.run_folder = self.repo / ".git" / code_wait.PHASE_DIR_NAME
        self.run_folder.mkdir()
        self.addCleanup(self.stop_every_loop)
        # An in-process launch moves the review stop of the cwd's run folder: keep it off the checkout under test.
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.repo)

    def make_repo(self, name):
        repo = self.temp_root / name
        repo.mkdir()
        self.git(repo, "init", "-q")
        (repo / "README.md").write_text("hi\n")
        self.git(repo, "add", "README.md")
        self.git(repo, "commit", "-q", "-m", "init")
        return repo

    def git(self, repo, *args):
        subprocess.run(["git", *args], cwd=repo, env={**os.environ, **GIT_ENV}, check=True, capture_output=True)

    def rev(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True,
                              check=True).stdout.strip()

    def head_sha(self):
        return self.rev("rev-parse", "HEAD")

    def loop_dirs(self, repo):
        loop_root = repo / ".git" / "review-script" / reviewer_dispatch.LOOP_FOLDER
        return sorted(loop_root.iterdir()) if loop_root.is_dir() else []

    def stop_every_loop(self):
        for repo in self.temp_root.iterdir():
            for loop_dir in self.loop_dirs(repo):
                pid = reviewer_dispatch.loop_pid(loop_dir)
                if pid is None:
                    continue
                try:
                    os.killpg(pid, signal.SIGKILL)
                except ProcessLookupError:
                    continue

    def launch_environment(self):
        return {**os.environ, **GIT_ENV, **self.ledger_env, "CLAUDE_CODE_SESSION_ID": SESSION,
                "HANDBACK_STORE_DIR": str(self.temp_root / "store"),
                "REVIEW_FIX_LOOP_SCRIPT": str(self.loop_stub), "CLAUDE_TOOLKIT_TELEMETRY": "1"}

    def run_launch(self, *flags, repo=None, env_overrides=None, detach=True, edit_readme=True):
        repo = repo or self.repo
        detach_flags = ["--detach"] if detach else []
        if "--fix" in flags and "--source" not in flags:
            flags = (*flags, "--source", "conversation")
        if edit_readme:
            (repo / "README.md").write_text(f"hi, edited {time.monotonic()}\n")
        environment = {**self.launch_environment(), **(env_overrides or {})}
        return subprocess.run([sys.executable, "-I", str(SCRIPT), "launch", *detach_flags, *flags], cwd=repo,
                              text=True, capture_output=True, env=environment, check=False)

    def launch(self, *flags, repo=None, env_overrides=None):
        done = self.run_launch(*flags, repo=repo, env_overrides=env_overrides)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def write_inputs(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        fix_file = folder / "fix-findings.md"
        handoff_file = folder / "review-handoff.txt"
        fix_file.write_text(FINDINGS)
        handoff_file.write_text(HANDOFF)
        return fix_file, handoff_file

    def test_a_launch_deletes_the_run_folder_inputs_it_read(self):
        fix_file, handoff_file = self.write_inputs(self.run_folder)

        self.launch("--fix", str(fix_file), "--handoff", str(handoff_file))

        self.assertFalse(fix_file.exists(), "the run-folder findings file stays for the next launch")
        self.assertFalse(handoff_file.exists(), "the run-folder handoff file stays for the next launch")
        loop_dir = self.loop_dirs(self.repo)[-1]
        self.assertEqual((loop_dir / "handoff.txt").read_text(), HANDOFF)
        self.assertTrue((loop_dir / "findings.json").is_file())

    def test_a_fix_launch_names_its_source_and_a_handoff_source_needs_a_handoff(self):
        fix_file, handoff_file = self.write_inputs(self.run_folder)
        with self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.launch_arguments(["--fix", str(fix_file)])
        self.assertIn("--source", str(raised.exception))
        with self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.launch_arguments(["--fix", str(fix_file), "--source", "handoff"])
        self.assertIn("--handoff", str(raised.exception))
        options = review_launch.launch_arguments(
            ["--fix", str(fix_file), "--source", "handoff", "--handoff", str(handoff_file)])
        self.assertEqual(options.source, "handoff")

    def test_a_review_launch_refuses_the_fix_only_flags_and_a_relaunch_of_one_drops_them(self):
        with self.assertRaises(review_launch.LaunchError):
            review_launch.launch_arguments(["--source", "conversation"])
        relaunch = ["--source", "conversation", "--aikido", "a.ts:1=2", "--pr", "7", "--lane", "code"]
        self.assertEqual(review_launch.relaunch_args_for([], relaunch), ["--lane", "code"])

    def test_a_launch_in_a_resume_run_lets_the_stop_write_pass_the_resume_gate(self):
        resume_review_gate.record_resume(self.run_folder, self.repo)
        stop_path = self.run_folder / stop_file_names.STOP_FILE
        fix_file, _ = self.write_inputs(self.run_folder)

        self.launch("--fix", str(fix_file))

        loop_dir = self.loop_dirs(self.repo)[-1]
        recorded = (self.run_folder / stop_file_names.LOOP_DIR_FILE).read_text().strip()
        self.assertEqual(recorded, str(loop_dir))
        self.assertIsNone(resume_review_gate.resume_deny_reason(stop_path))

    def test_a_launch_with_no_resume_record_writes_no_loop_dir_file(self):
        fix_file, _ = self.write_inputs(self.run_folder)

        self.launch("--fix", str(fix_file))

        self.assertFalse((self.run_folder / stop_file_names.LOOP_DIR_FILE).exists())

    def test_also_fix_findings_follow_the_fix_findings_and_the_run_folder_file_is_consumed(self):
        fix_file = self.run_folder / "asks.md"
        also_file = self.run_folder / review_fix_names.RUN_FOLDER_FINDINGS_NAME
        fix_file.write_text("- README.md:1 first bug\n- README.md:2 second bug\n")
        also_file.write_text("- README.md:3 deferred bug\n  continued\n")

        self.launch("--fix", str(fix_file), "--also-fix", str(also_file), "--user-ruled", "2")

        loop_dir = self.loop_dirs(self.repo)[-1]
        kept = json.loads((loop_dir / "findings.json").read_text())
        self.assertEqual(
            kept, ["README.md:1 first bug", "README.md:2 second bug", "README.md:3 deferred bug continued"])
        prompt_file = next((self.repo / ".git" / "review-script" / "loop-script").glob("*/prompt.txt"))
        self.assertRegex(prompt_file.read_text(), r"(?m)^user-ruled: 2$")
        self.assertFalse(fix_file.exists(), "the run-folder --fix file is consumed by the launch")
        self.assertFalse(also_file.exists(), "the run-folder --also-fix file is consumed by the launch")
        launch_record = json.loads((loop_dir / reviewer_dispatch.LAUNCH_FILE).read_text())
        self.assertNotIn("--also-fix", json.dumps(launch_record))

    def test_each_ruled_out_file_reaches_the_prompt_header_and_the_relaunch_args_as_a_repo_relative_path(self):
        absolute = str(self.repo / "sub" / "b.py")

        self.launch("--ruled-out", "a.py", "--ruled-out", absolute)

        prompt_file = next((self.repo / ".git" / "review-script" / "loop-script").glob("*/prompt.txt"))
        self.assertRegex(prompt_file.read_text(), r"(?m)^ruled-out files: a\.py, sub/b\.py$")
        loop_dir = self.loop_dirs(self.repo)[-1]
        relaunch = json.loads((loop_dir / reviewer_dispatch.LAUNCH_FILE).read_text())["relaunch_args"]
        self.assertEqual([relaunch[index + 1] for index, word in enumerate(relaunch) if word == "--ruled-out"],
                         ["a.py", "sub/b.py"])

    def prompt_text(self):
        return (self.loop_dirs(self.repo)[-1] / "prompt.txt").read_text()

    def write_plan(self):
        plan_file = self.repo / "docs" / "plans" / "p" / "plan.md"
        plan_file.parent.mkdir(parents=True)
        plan_file.write_text("# Plan\n")
        return plan_file

    def assert_plan_carried(self, plan):
        self.assertRegex(self.prompt_text(), rf"(?m)^plan: {re.escape(plan)}$")
        self.assertRegex(self.prompt_text(), rf"(?m)^repo: {re.escape(str(self.repo.resolve()))}$")
        loop_dir = self.loop_dirs(self.repo)[-1]
        relaunch = json.loads((loop_dir / reviewer_dispatch.LAUNCH_FILE).read_text())["relaunch_args"]
        self.assertEqual(relaunch[relaunch.index("--plan") + 1], plan)
        packet = reviewer_dispatch.packet_command(loop_dir)
        self.assertTrue(packet.endswith(f"--plan {self.repo.resolve()}/{plan}"), packet)

    def test_the_plan_of_the_code_phase_record_reaches_the_prompt_header(self):
        self.write_plan()
        record = {"lane": "code", "phase": "1", "plan": "docs/plans/p/plan.md"}
        (self.run_folder / code_wait.PHASE_RUN_FILE).write_text(json.dumps(record))

        self.launch()

        self.assert_plan_carried("docs/plans/p/plan.md")

    def test_a_plan_flag_wins_over_the_plan_of_the_code_phase_record(self):
        self.write_plan()
        other = self.repo / "docs" / "plans" / "q" / "plan.md"
        other.parent.mkdir(parents=True)
        other.write_text("# Plan\n")
        record = {"lane": "code", "phase": "1", "plan": "docs/plans/p/plan.md"}
        (self.run_folder / code_wait.PHASE_RUN_FILE).write_text(json.dumps(record))

        self.launch("--plan", "docs/plans/q/plan.md")

        self.assert_plan_carried("docs/plans/q/plan.md")

    def test_a_relative_plan_flag_is_read_against_the_repo_root(self):
        self.write_plan()

        self.launch("--plan", "docs/plans/p/plan.md")

        self.assert_plan_carried("docs/plans/p/plan.md")

    def test_a_tree_whose_only_changes_are_plan_documents_stops_as_an_empty_scope(self):
        plan_file = self.write_plan()
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "plan")
        plan_file.write_text("# Plan, edited\n")
        environment = self.launch_environment()

        with mock.patch.dict(os.environ, environment), self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.command_launch(["--detach", "--repo", str(self.repo), "--plan", str(plan_file)],
                                         str(self.loop_stub))

        self.assertIn("is under the plan folder docs/plans/p/", str(raised.exception))
        self.assertNotIn("--ruled-out", str(raised.exception))
        self.assertEqual(self.loop_dirs(self.repo), [])

    def test_a_file_flag_on_a_plan_document_is_reviewed_though_a_plan_is_given(self):
        plan_file = self.write_plan()
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "plan")
        plan_file.write_text("# Plan, edited\n")

        self.launch("--plan", str(plan_file), "--file", "docs/plans/p/plan.md")

        self.assertEqual(len(self.loop_dirs(self.repo)), 1)
        self.assertRegex(self.prompt_text(), r"(?m)^files: .*docs/plans/p/plan\.md")

    def test_a_launch_with_no_plan_has_no_plan_in_the_relaunch_args(self):
        self.launch()

        loop_dir = self.loop_dirs(self.repo)[-1]
        relaunch = json.loads((loop_dir / reviewer_dispatch.LAUNCH_FILE).read_text())["relaunch_args"]
        self.assertEqual(relaunch[:2], ["--repo", str(self.repo.resolve())])
        self.assertNotIn("--plan", relaunch)

    def test_a_plan_flag_reaches_the_header_and_the_relaunch_args_as_a_repo_relative_path(self):
        plan_file = self.write_plan()

        self.launch("--plan", str(plan_file))

        self.assert_plan_carried("docs/plans/p/plan.md")

    def test_a_recorded_plan_that_is_not_a_file_in_the_repo_adds_no_plan_line(self):
        (self.repo / "docs" / "plans" / "dir").mkdir(parents=True)
        (self.temp_root / "plan.md").write_text("# Plan\n")
        outside = str(self.temp_root / "plan.md")
        for recorded in ("docs/plans/gone/plan.md", outside, "docs/plans/dir"):
            with self.subTest(recorded=recorded):
                record = {"lane": "code", "phase": "1", "plan": recorded}
                (self.run_folder / code_wait.PHASE_RUN_FILE).write_text(json.dumps(record))

                self.launch()

                self.assertRegex(self.prompt_text(), r"(?m)^mode: ")
                self.assertNotRegex(self.prompt_text(), r"(?m)^plan: ")

    def test_an_unreadable_phase_record_stops_the_launch_with_a_delete_and_rerun_message(self):
        for label, text in (("not json", "not json"), ("not a json object", "[1, 2]")):
            with self.subTest(label):
                (self.run_folder / code_wait.PHASE_RUN_FILE).write_text(text)

                done = self.run_launch()

                self.assertNotEqual(done.returncode, 0)
                self.assertIn("delete it and run the command again", done.stdout + done.stderr)

    def test_a_recorded_plan_whose_folder_has_only_changed_plan_documents_stops_as_an_empty_scope(self):
        plan_file = self.write_plan()
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "plan")
        plan_file.write_text("# Plan, edited\n")
        record = {"lane": "code", "phase": "1", "plan": "docs/plans/p/plan.md"}
        (self.run_folder / code_wait.PHASE_RUN_FILE).write_text(json.dumps(record))

        with mock.patch.dict(os.environ, self.launch_environment()), \
                self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.command_launch(["--detach", "--repo", str(self.repo)], str(self.loop_stub))

        self.assertIn("is under the plan folder docs/plans/p/", str(raised.exception))
        self.assertEqual(self.loop_dirs(self.repo), [])

    def test_a_plan_flag_that_is_no_file_in_the_repo_stops_the_launch(self):
        outside = self.temp_root / "plan.md"
        outside.write_text("# Plan\n")
        for given in ("docs/plans/gone/plan.md", str(outside)):
            with self.subTest(given=given):
                done = self.run_launch("--plan", given)

                self.assertNotEqual(done.returncode, 0)
                self.assertIn(f"--plan {given} is not a file inside the repo", done.stdout + done.stderr)

    def test_a_base_branch_that_moved_ahead_is_replaced_by_the_merge_base_in_the_prompt(self):
        fork_point = self.head_sha()
        self.git(self.repo, "branch", "-M", "master")
        self.git(self.repo, "checkout", "-q", "-b", "feature")
        (self.repo / "own.py").write_text("own\n")
        self.git(self.repo, "add", "own.py")
        self.git(self.repo, "commit", "-q", "-m", "own")
        self.git(self.repo, "checkout", "-q", "master")
        (self.repo / "master_only.py").write_text("moved\n")
        self.git(self.repo, "add", "master_only.py")
        self.git(self.repo, "commit", "-q", "-m", "master moved")
        self.git(self.repo, "checkout", "-q", "feature")

        self.launch("--base", "master")

        prompt_file = next((self.repo / ".git" / "review-script" / "loop-script").glob("*/prompt.txt"))
        self.assertRegex(prompt_file.read_text(), rf"(?m)^base: {fork_point}$")
        self.assertRegex(prompt_file.read_text(), r"(?m)^given-base: master$")

    def test_an_ancestor_base_ref_writes_no_given_base_line(self):
        master_commit = self.head_sha()
        self.git(self.repo, "branch", "-M", "master")
        self.git(self.repo, "checkout", "-q", "-b", "feature")
        (self.repo / "own.py").write_text("own\n")
        self.git(self.repo, "add", "own.py")
        self.git(self.repo, "commit", "-q", "-m", "own")

        self.launch("--base", "master")

        prompt_file = next((self.repo / ".git" / "review-script" / "loop-script").glob("*/prompt.txt"))
        self.assertRegex(prompt_file.read_text(), rf"(?m)^base: {master_commit}$")
        self.assertNotIn("given-base", prompt_file.read_text())

    def test_an_ancestor_sha_base_is_used_as_given_with_no_given_base_line(self):
        fork_point = self.head_sha()
        self.git(self.repo, "checkout", "-q", "-b", "feature")
        (self.repo / "own.py").write_text("own\n")
        self.git(self.repo, "add", "own.py")
        self.git(self.repo, "commit", "-q", "-m", "own")

        self.launch("--base", fork_point)

        prompt_file = next((self.repo / ".git" / "review-script" / "loop-script").glob("*/prompt.txt"))
        self.assertRegex(prompt_file.read_text(), rf"(?m)^base: {fork_point}$")
        self.assertNotIn("given-base", prompt_file.read_text())

    def test_a_git_failure_while_resolving_the_base_becomes_a_launch_error_naming_the_flag(self):
        failure = review_launch.merge_free_base.MergeBaseGitError("git exploded")

        with (
            mock.patch.object(review_launch.merge_free_base, "resolve_base", side_effect=failure),
            self.assertRaises(review_launch.LaunchError) as raised,
        ):
            review_launch.resolved_base(self.repo.resolve(), "HEAD")

        self.assertEqual(str(raised.exception), "--base HEAD: git exploded. Nothing was launched.")

    def test_a_base_with_no_merge_base_stops_the_launch_with_the_recovery_command(self):
        self.git(self.repo, "branch", "-M", "master")
        self.git(self.repo, "checkout", "-q", "--orphan", "unrelated")
        (self.repo / "other.py").write_text("other\n")
        self.git(self.repo, "add", "other.py")
        self.git(self.repo, "commit", "-q", "-m", "unrelated")
        self.git(self.repo, "checkout", "-q", "master")

        done = self.run_launch("--base", "unrelated")

        self.assertNotEqual(done.returncode, 0)
        self.assertIn("no merge base", done.stdout + done.stderr)
        self.assertIn("git merge-base HEAD unrelated", done.stdout + done.stderr)
        self.assertEqual(self.loop_dirs(self.repo), [])

    def test_a_launch_with_no_ruled_out_file_writes_no_ruled_out_line(self):
        self.launch()

        prompt_file = next((self.repo / ".git" / "review-script" / "loop-script").glob("*/prompt.txt"))
        self.assertNotIn("ruled-out", prompt_file.read_text())

    def test_a_ruled_out_file_outside_the_repo_stops_the_launch_and_the_error_names_the_flag(self):
        outside = self.temp_root / "elsewhere.py"

        with self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.ruled_out_files(self.repo.resolve(), [str(outside)])

        self.assertIn(f"--ruled-out {outside} is outside the repo", str(raised.exception))

    def session_brief(self, root_name, text):
        root = self.temp_root / root_name / f"claude-{os.getuid()}"
        root.mkdir(parents=True)
        brief = root / "brief.md"
        brief.write_text(text)
        return brief

    def test_a_file_flag_naming_a_brief_under_the_tmpdir_session_root_reaches_the_reviewer_prompt(self):
        brief = self.session_brief("tmpdir", "Check the retry path first.\n")

        self.launch("--file", str(brief), "--file", "README.md",
                    env_overrides={"TMPDIR": str(self.temp_root / "tmpdir")})

        prompt_file = next((self.repo / ".git" / "review-script" / "loop-script").glob("*/prompt.txt"))
        self.assertIn("Check the retry path first.", prompt_file.read_text())
        loop_dir = self.loop_dirs(self.repo)[-1]
        self.assertIn("Check the retry path first.", (loop_dir / "handoff.txt").read_text())
        relaunch = json.loads((loop_dir / reviewer_dispatch.LAUNCH_FILE).read_text())["relaunch_args"]
        self.assertNotIn(str(brief), relaunch)

    def test_a_brief_under_the_claude_code_tmpdir_root_is_read_as_a_brief(self):
        brief = self.session_brief("cct", "brief\n")

        with mock.patch.dict(os.environ, {"CLAUDE_CODE_TMPDIR": str(self.temp_root / "cct")}):
            split = review_launch.split_brief_files(self.repo.resolve(), [str(brief)])

        self.assertEqual((split.repo_files, split.briefs), ([], [brief.resolve()]))

    def test_a_relative_file_flag_outside_the_repo_is_read_against_the_repo_and_kept_as_a_brief(self):
        brief = self.session_brief("tmpdir", "brief\n")
        relative = os.path.relpath(brief, self.repo)

        with mock.patch.dict(os.environ, {"TMPDIR": str(self.temp_root / "tmpdir")}):
            split = review_launch.split_brief_files(self.repo.resolve(), [relative])

        self.assertEqual(split.briefs, [brief.resolve()])

    def test_a_brief_that_is_not_utf8_stops_with_a_launch_error_naming_the_file(self):
        brief = self.session_brief("tmpdir", "")
        brief.write_bytes(b"\xff\xfe")

        with self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.with_briefs("handoff", [brief])

        self.assertIn(str(brief), str(raised.exception))

    def test_a_file_flag_outside_the_repo_and_the_session_root_stops_and_names_every_root_form(self):
        with self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.split_brief_files(self.repo.resolve(), ["/etc/hosts"])

        message = str(raised.exception)
        self.assertIn("--file /etc/hosts is outside the repo", message)
        self.assertIn("/tmp/claude-<uid>/", message)
        self.assertIn("$TMPDIR/claude-<uid>/", message)
        self.assertIn("$CLAUDE_CODE_TMPDIR/claude-<uid>/", message)

    def test_a_missing_file_under_the_session_root_stops(self):
        missing = self.temp_root / "tmpdir" / f"claude-{os.getuid()}" / "nope.md"

        tmpdir = {"TMPDIR": str(self.temp_root / "tmpdir")}
        with mock.patch.dict(os.environ, tmpdir), self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.split_brief_files(self.repo.resolve(), [str(missing)])

        self.assertIn(f"--file {missing} is outside the repo", str(raised.exception))

    def test_a_folder_given_to_ruled_out_stops_the_launch(self):
        (self.repo / "sub").mkdir()
        (self.repo / "sub" / "b.py").write_text("x = 1\n")

        with self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.ruled_out_files(self.repo.resolve(), ["sub"])

        self.assertIn("--ruled-out sub is a folder; --ruled-out takes one file per flag", str(raised.exception))

    def test_a_tree_whose_only_changes_are_ruled_out_files_stops_as_an_empty_scope(self):
        environment = self.launch_environment()
        (self.repo / "README.md").write_text("hi, edited\n")

        with mock.patch.dict(os.environ, environment), self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.command_launch(["--detach", "--repo", str(self.repo), "--ruled-out", "README.md"],
                                         str(self.loop_stub))

        self.assertIn("every changed file against HEAD was given to --ruled-out", str(raised.exception))
        self.assertEqual(self.loop_dirs(self.repo), [])

    def test_plan_documents_mixed_with_ruled_out_files_stop_naming_both_exclusions(self):
        plan_file = self.write_plan()
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "plan")
        plan_file.write_text("# Plan, edited\n")
        (self.repo / "README.md").write_text("hi, edited\n")
        environment = self.launch_environment()
        arguments = ["--detach", "--repo", str(self.repo), "--plan", str(plan_file), "--ruled-out", "README.md"]

        with mock.patch.dict(os.environ, environment), self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.command_launch(arguments, str(self.loop_stub))

        self.assertIn("every changed file against HEAD outside the plan folder docs/plans/p/ "
                      "was given to --ruled-out", str(raised.exception))
        self.assertEqual(self.loop_dirs(self.repo), [])

    def test_also_fix_without_fix_stops_the_launch(self):
        with self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.launch_arguments(["--also-fix", "x.md"])
        self.assertIn("needs --fix", str(raised.exception))

    def test_a_launch_keeps_inputs_outside_the_run_folder_and_the_asks_findings_file(self):
        outside_fix, outside_handoff = self.write_inputs(self.temp_root / "elsewhere")
        self.launch("--fix", str(outside_fix), "--handoff", str(outside_handoff))
        self.assertTrue(outside_fix.exists(), "a findings file outside the run folder was deleted")
        self.assertTrue(outside_handoff.exists(), "a handoff file outside the run folder was deleted")

        asks_folder = self.repo / ".git" / review_fix_names.REVIEW_FIX_FOLDER
        asks_file = asks_folder / review_fix_names.ASK_FINDINGS_NAME
        asks_folder.mkdir()
        asks_file.write_text(FINDINGS)
        self.launch("--fix", str(asks_file))
        self.assertTrue(asks_file.exists(), "the asks findings file was deleted")

    def test_a_second_launch_of_the_repo_stops_the_first_loops_process_group(self):
        self.launch()
        first_dir = self.loop_dirs(self.repo)[-1]
        first_pid = reviewer_dispatch.loop_pid(first_dir)
        self.assertTrue(process_is_running(first_pid))

        output = self.launch()

        self.assertTrue(wait_until_gone(first_pid), "the first loop is still running")
        self.assertIn(first_dir.name, output)
        # Loop folder names sort by second, so two launches in one second sort in random order: pick by name.
        second_dir = next(loop_dir for loop_dir in self.loop_dirs(self.repo) if loop_dir != first_dir)
        second_pid = reviewer_dispatch.loop_pid(second_dir)
        self.assertTrue(process_is_running(second_pid), "the new loop was stopped")

    def commit_side_branch(self, message):
        """Commits side.txt on a new `side` branch, then returns to the branch it started from."""
        self.git(self.repo, "checkout", "-q", "-b", "side")
        (self.repo / "side.txt").write_text("side\n")
        self.git(self.repo, "add", "side.txt")
        self.git(self.repo, "commit", "-q", "-m", message)
        self.git(self.repo, "checkout", "-q", "-")

    def commit_merge(self):
        """Commits a merge of a side branch onto HEAD, with a change of its own in the merge commit."""
        self.commit_side_branch("side")
        self.git(self.repo, "merge", "-q", "--no-ff", "--no-commit", "side")
        (self.repo / "README.md").write_text("hi, resolved in the merge\n")
        self.git(self.repo, "commit", "-q", "-am", "merge side")

    def commit_file(self, name):
        (self.repo / name).write_text(f"{name}\n")
        self.git(self.repo, "add", name)
        self.git(self.repo, "commit", "-q", "-m", f"add {name}")

    def merged_branch(self, own_commit=True):
        """The repo's branch commits its own file (unless own_commit is False), then merges a side branch that adds
        another file. Returns the commit the branch started from."""
        start = self.head_sha()
        self.commit_side_branch("side change")
        if own_commit:
            (self.repo / "own.txt").write_text("own\n")
            self.git(self.repo, "add", "own.txt")
            self.git(self.repo, "commit", "-q", "-m", "own change")
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "merge side", "side")
        return start

    def test_a_launch_base_before_a_merge_leaves_the_merged_in_files_out_of_the_review(self):
        start = self.merged_branch()

        self.launch("--base", start)

        prompt_file = next((self.repo / ".git" / "review-script" / "loop-script").glob("*/prompt.txt"))
        review_base = next(line.split(": ", 1)[1] for line in prompt_file.read_text().splitlines()
                           if line.startswith("base: "))
        changed = subprocess.run(["git", "diff", "--name-only", review_base], cwd=self.repo, capture_output=True,
                                 text=True, check=True).stdout.split()
        self.assertIn("own.txt", changed)
        self.assertNotIn("side.txt", changed)

    def test_a_launch_base_whose_only_later_change_is_a_merge_stops_with_an_empty_scope(self):
        start = self.merged_branch(own_commit=False)

        done = self.run_launch("--base", start, edit_readme=False)

        output = done.stdout + done.stderr
        self.assertNotEqual(done.returncode, 0, output)
        self.assertIn("no changes of its own", output)
        self.assertNotIn("--base <ref>", output)
        self.assertEqual(self.loop_dirs(self.repo), [])

    def test_a_merged_in_parent_that_conflicts_with_the_base_stops_the_launch_and_names_the_merge(self):
        self.git(self.repo, "checkout", "-q", "-b", "side")
        (self.repo / "README.md").write_text("the side branch's readme\n")
        self.git(self.repo, "commit", "-q", "-am", "side readme")
        self.git(self.repo, "checkout", "-q", "-")
        (self.repo / "README.md").write_text("the base's readme\n")
        self.git(self.repo, "commit", "-q", "-am", "base readme")
        self.git(self.repo, "tag", "conflicting-base")
        git_env = {**os.environ, **GIT_ENV}
        subprocess.run(["git", "merge", "-q", "--no-ff", "-m", "merge side", "side"], cwd=self.repo, env=git_env,
                       capture_output=True, check=False)
        (self.repo / "README.md").write_text("both readmes\n")
        self.git(self.repo, "commit", "-q", "-am", "merge side")
        merge = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, capture_output=True, text=True,
                               check=True).stdout.strip()

        done = self.run_launch("--base", "conflicting-base")

        self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(merge, done.stdout + done.stderr)
        self.assertIn("does not merge cleanly", done.stdout + done.stderr)
        self.assertIn("Nothing was launched", done.stdout + done.stderr)
        self.assertEqual(self.loop_dirs(self.repo), [])

    def home_environment(self):
        """A HOME of the test's own, with no reviewed-bases record."""
        home = self.temp_root / "home"
        home.mkdir(exist_ok=True)
        return {"HOME": str(home)}

    def record_review(self):
        """Records the work tree as a converged review's tree in the test HOME's shared record, through the
        source's own writer, and returns the HOME environment."""
        home_environment = self.home_environment()
        with mock.patch.dict(os.environ, home_environment):
            recorded = reviewed_tree.record_reviewed("recording-session", self.repo.resolve())
        self.assertTrue(recorded, "the tree could not be recorded as reviewed")
        return home_environment

    def prompt_base(self):
        prompt_file = next((self.repo / ".git" / "review-script" / "loop-script").glob("*/prompt.txt"))
        return next(line.split(": ", 1)[1] for line in prompt_file.read_text().splitlines()
                    if line.startswith("base: "))

    def changed_since(self, base):
        return self.rev("diff", "--name-only", base).split()

    def test_a_bare_launch_on_a_clean_merge_head_reviews_only_what_the_merge_itself_changed(self):
        self.commit_merge()

        done = self.run_launch(edit_readme=False, env_overrides=self.home_environment())

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("the first parent of the HEAD merge commit", done.stdout)
        self.assertEqual(self.changed_since(self.prompt_base()), ["README.md"])

    def test_the_empty_scope_stop_on_a_clean_merge_head_names_the_folded_base_not_the_picked_ref(self):
        self.merged_branch(own_commit=False)
        first_parent = self.rev("rev-parse", "HEAD^1")

        done = self.run_launch(edit_readme=False, env_overrides=self.home_environment())

        output = done.stdout + done.stderr
        self.assertNotEqual(done.returncode, 0, output)
        stop_line = next((line for line in output.splitlines() if "no changes of its own since" in line), None)
        self.assertIsNotNone(stop_line, output)
        self.assertNotIn(first_parent, stop_line)
        named_base = stop_line.split("no changes of its own since ", 1)[1].split(",", 1)[0]
        self.assertEqual(self.changed_since(named_base), [])

    def test_a_bare_launch_on_a_clean_tree_reviews_the_commits_since_the_last_reviewed_base(self):
        reviewed = self.head_sha()
        home_environment = self.record_review()
        self.commit_file("own.txt")

        done = self.run_launch(edit_readme=False, env_overrides=home_environment)

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"reviewing every change since {reviewed} (the last reviewed base)", done.stdout)
        self.assertEqual(self.prompt_base(), reviewed)

    def test_a_reviewed_uncommitted_change_committed_with_a_later_one_is_reviewed_from_the_recorded_base(self):
        reviewed = self.head_sha()
        (self.repo / "reviewed.txt").write_text("reviewed\n")
        home_environment = self.record_review()
        self.git(self.repo, "add", "reviewed.txt")
        self.git(self.repo, "commit", "-q", "-m", "commit the reviewed change")
        self.commit_file("later.txt")

        done = self.run_launch(edit_readme=False, env_overrides=home_environment)

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.prompt_base(), reviewed)
        self.assertEqual(sorted(self.changed_since(self.prompt_base())), ["later.txt", "reviewed.txt"])

    def newest_reviewable_base(self, home_environment):
        with mock.patch.dict(os.environ, home_environment):
            return reviewed_tree.newest_reviewable_base(self.repo.resolve())

    def write_repo_file(self, name, text):
        target = self.repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        self.git(self.repo, "add", "--", name)

    def test_the_push_gates_base_is_launchable_after_a_fix_and_a_master_merge_with_a_resolved_page_conflict(self):
        page = "docs/changes/changelog.md"
        self.write_repo_file(page, "orig\n")
        self.git(self.repo, "commit", "-q", "-m", "add the generated page")
        self.git(self.repo, "checkout", "-q", "-b", "master-side")
        self.write_repo_file("master_code.txt", "master's code\n")
        self.write_repo_file(page, "master\n")
        self.git(self.repo, "commit", "-q", "-m", "master moves")
        self.git(self.repo, "checkout", "-q", "-")
        self.write_repo_file(page, "base\n")
        self.git(self.repo, "commit", "-q", "-m", "the reviewed page edit")
        reviewed = self.head_sha()
        home_environment = self.record_review()
        self.write_repo_file("fix.txt", "the fix\n")
        self.write_repo_file(page, "branch\n")
        self.git(self.repo, "commit", "-q", "-m", "the fix")
        conflicted = subprocess.run(["git", "merge", "--no-ff", "--no-commit", "master-side"], cwd=self.repo,
                                    env={**os.environ, **GIT_ENV}, capture_output=True, text=True, check=False)
        self.assertEqual(conflicted.returncode, 1, conflicted.stdout + conflicted.stderr)
        self.write_repo_file(page, "master\n")
        self.git(self.repo, "commit", "-q", "-m", "merge master")

        fold = subprocess.run(["git", "merge-tree", "--write-tree", reviewed, "master-side"], cwd=self.repo,
                              capture_output=True, text=True, check=False)
        self.assertEqual(fold.returncode, 1, "folding master-side into the reviewed base must conflict on the page")

        push_gate_base = self.newest_reviewable_base(home_environment)
        done = self.run_launch("--base", push_gate_base, edit_readme=False, env_overrides=home_environment)

        self.assertEqual(push_gate_base, reviewed)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.changed_since(self.prompt_base()), ["fix.txt"])

    def test_a_bare_launch_on_a_clean_head_a_converged_review_covered_stops_with_an_empty_scope(self):
        # A merge HEAD, so that a fall-through from the reviewed state to the merge rule would launch.
        self.commit_merge()
        home_environment = self.record_review()

        done = self.run_launch(edit_readme=False, env_overrides=home_environment)

        output = done.stdout + done.stderr
        self.assertNotEqual(done.returncode, 0, output)
        self.assertIn("review scope is empty", output)
        self.assertNotIn("No --base was given", output)
        self.assertEqual(self.loop_dirs(self.repo), [])

    def test_an_explicit_base_on_a_clean_merge_head_is_kept(self):
        first_commit = self.rev("rev-list", "--max-parents=0", "HEAD")
        self.commit_file("pre.txt")
        self.commit_merge()
        first_parent = self.rev("rev-parse", "HEAD^1")

        done = self.run_launch("--base", first_commit, edit_readme=False, env_overrides=self.home_environment())

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        # The launch folds merged-in commits out of the typed base, so the prompt's base can equal the first-parent
        # pick; the missing "No --base was given" line is what shows the typed base was not replaced.
        self.assertNotIn("No --base was given", done.stdout)
        self.assertNotEqual(first_parent, first_commit)
        # The prompt's base is the typed base with the merged-in commits folded in: a commit whose parent is the typed
        # base, not the first-parent pick.
        folded_parent = self.rev("rev-parse", f"{self.prompt_base()}^")
        self.assertEqual(folded_parent, first_commit)
        self.assertNotEqual(self.prompt_base(), first_parent)
        handoff = (self.loop_dirs(self.repo)[-1] / "handoff.txt").read_text()
        self.assertEqual(handoff, f"Review every change since {self.prompt_base()}, commits included{FOLD_NOTE}")

    def test_a_clean_merge_head_with_only_a_ruled_out_file_dirty_still_picks_the_first_parent(self):
        self.commit_merge()
        (self.repo / "side.txt").write_text("side, edited\n")

        done = self.run_launch("--ruled-out", "side.txt", edit_readme=False, env_overrides=self.home_environment())

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("the first parent of the HEAD merge commit", done.stdout)

    def test_a_dirty_tree_on_a_merge_head_picks_no_base(self):
        self.commit_merge()

        done = self.run_launch(edit_readme=True, env_overrides=self.home_environment())

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("No --base was given", done.stdout + done.stderr)
        loop_dir = self.loop_dirs(self.repo)[-1]
        self.assertEqual((loop_dir / "handoff.txt").read_text(), review_launch.DEFAULT_HANDOFF)

    def test_a_tree_dirty_only_under_the_plan_folder_on_a_merge_head_still_picks_a_base(self):
        plan_file = self.write_plan()
        self.git(self.repo, "add", str(plan_file))
        self.git(self.repo, "commit", "-q", "-m", "plan")
        self.commit_merge()
        plan_file.write_text("# Plan, edited\n")

        done = self.run_launch("--plan", str(plan_file), edit_readme=False, env_overrides=self.home_environment())

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("the first parent of the HEAD merge commit", done.stdout)

    def test_a_launch_with_a_base_hands_off_every_change_since_it_commits_included(self):
        first_commit = self.rev("rev-list", "--max-parents=0", "HEAD")

        done = self.run_launch("--base", first_commit, edit_readme=True, env_overrides=self.home_environment())

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        loop_dir = self.loop_dirs(self.repo)[-1]
        self.assertEqual((loop_dir / "handoff.txt").read_text(),
                         f"Review every change since {first_commit}, commits included{FOLD_NOTE}")

    def record_review_with_base(self, base):
        """Records the work tree as reviewed with `base` as its recorded base, and returns the HOME environment.
        `record_reviewed` always writes a base string, so the record's base is rewritten in place: `None` stands for
        a record from before bases were kept."""
        home_environment = self.record_review()
        with mock.patch.dict(os.environ, home_environment):
            record_file = reviewed_tree.shared_bases_file()
            record = json.loads(record_file.read_text())
            record = {top: [{"base": base, "tree": entries[-1]["tree"]}] for top, entries in record.items()}
            record_file.write_text(json.dumps(record) + "\n")
        return home_environment

    def test_a_bare_launch_on_a_changed_merge_head_with_no_recorded_base_takes_the_merge_rule(self):
        home_environment = self.record_review_with_base(None)
        self.commit_merge()

        done = self.run_launch(edit_readme=False, env_overrides=home_environment)

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("the first parent of the HEAD merge commit", done.stdout)
        self.assertEqual(self.changed_since(self.prompt_base()), ["README.md"])

    def test_a_bare_launch_on_a_changed_merge_head_with_a_recorded_base_takes_the_recorded_base(self):
        recorded = self.head_sha()
        home_environment = self.record_review()
        self.commit_merge()

        done = self.run_launch(edit_readme=False, env_overrides=home_environment)

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"reviewing every change since {recorded} (the last reviewed base)", done.stdout)
        self.assertNotIn("the first parent of the HEAD merge commit", done.stdout)

    def test_a_fix_launch_whose_findings_were_all_left_out_on_a_clean_merge_head_picks_no_base(self):
        self.commit_merge()
        fix_file, _handoff = self.write_inputs(self.run_folder)
        left_out = review_launch.FixRunFindings([], [], [], ["the greeting is wrong"], [], {})

        with mock.patch.dict(os.environ, {**self.launch_environment(), **self.home_environment()}), \
                mock.patch.object(review_launch, "fix_run_findings", return_value=left_out), \
                contextlib.redirect_stdout(io.StringIO()) as stdout, \
                self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.command_launch(["--detach", "--repo", str(self.repo), "--fix", str(fix_file),
                                          "--source", "conversation"],
                                         str(self.loop_stub))

        self.assertIn("was left out", str(raised.exception))
        self.assertNotIn("No --base was given", stdout.getvalue())
        self.assertEqual(self.loop_dirs(self.repo), [])

    def test_a_fix_launch_with_findings_on_a_clean_merge_head_picks_no_base(self):
        self.commit_merge()
        fix_file, _handoff = self.write_inputs(self.run_folder)

        done = self.run_launch("--fix", str(fix_file), edit_readme=False, env_overrides=self.home_environment())

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("No --base was given", done.stdout)
        handoff = (self.loop_dirs(self.repo)[-1] / "handoff.txt").read_text()
        self.assertNotIn("Review every change since", handoff)

    def test_a_file_launch_on_a_clean_merge_head_picks_no_base(self):
        self.commit_merge()

        done = self.run_launch("--file", "README.md", edit_readme=False, env_overrides=self.home_environment())

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("No --base was given", done.stdout)

    def test_a_bare_launch_skips_a_recorded_base_that_is_no_ancestor_of_head(self):
        home_environment = self.record_review_with_base("0" * 40)
        self.commit_merge()

        done = self.run_launch(edit_readme=False, env_overrides=home_environment)

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("the first parent of the HEAD merge commit", done.stdout)

    def test_a_bare_launch_skips_a_recorded_base_on_a_branch_head_never_merged(self):
        self.git(self.repo, "checkout", "-q", "-b", "elsewhere")
        self.commit_file("elsewhere.txt")
        elsewhere = self.head_sha()
        self.git(self.repo, "checkout", "-q", "-")
        home_environment = self.record_review_with_base(elsewhere)
        self.commit_merge()

        done = self.run_launch(edit_readme=False, env_overrides=home_environment)

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn(elsewhere, done.stdout)
        self.assertIn("the first parent of the HEAD merge commit", done.stdout)

    def test_a_bare_launch_takes_an_older_recorded_base_when_the_newest_is_no_ancestor_of_head(self):
        older = self.head_sha()
        self.git(self.repo, "checkout", "-q", "-b", "elsewhere")
        self.commit_file("elsewhere.txt")
        elsewhere = self.head_sha()
        self.git(self.repo, "checkout", "-q", "-")
        home_environment = self.record_review()
        with mock.patch.dict(os.environ, home_environment):
            record_file = reviewed_tree.shared_bases_file()
            record = json.loads(record_file.read_text())
            record = {top: [{"base": older, "tree": entries[-1]["tree"]}, {"base": elsewhere, "tree": "t"}]
                      for top, entries in record.items()}
            record_file.write_text(json.dumps(record) + "\n")
        self.commit_file("own.txt")

        done = self.run_launch(edit_readme=False, env_overrides=home_environment)

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"reviewing every change since {older} (the last reviewed base)", done.stdout)

    def test_a_bare_launch_skips_a_recorded_base_that_is_head_itself_for_an_older_one(self):
        older = self.head_sha()
        home_environment = self.record_review()
        self.commit_file("own.txt")
        (self.repo / "scratch.txt").write_text("thrown away\n")
        with mock.patch.dict(os.environ, home_environment):
            self.assertTrue(reviewed_tree.record_reviewed("recording-session", self.repo.resolve()))
        (self.repo / "scratch.txt").unlink()

        done = self.run_launch(edit_readme=False, env_overrides=home_environment)

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(f"reviewing every change since {older} (the last reviewed base)", done.stdout)
        self.assertEqual(self.changed_since(self.prompt_base()), ["own.txt"])

    def test_a_bare_launch_on_a_clean_tree_with_no_base_to_pick_names_the_fresh_review_form(self):
        done = self.run_launch(edit_readme=False, env_overrides=self.home_environment())

        output = done.stdout + done.stderr
        self.assertNotEqual(done.returncode, 0, output)
        self.assertIn("start a fresh `/review base=<ref>`", output)
        self.assertIn("a `/review resume` launches nothing when no run is pending", output)
        self.assertEqual(self.loop_dirs(self.repo), [])

    def test_a_launch_moves_an_earlier_review_stop_aside_so_the_fork_writes_a_new_file(self):
        old_stop = self.run_folder / stop_file_names.REVIEW_STOP_FILE
        old_stop.write_text("Review converged.\n")

        self.launch()

        self.assertFalse(old_stop.exists())
        moved = self.run_folder / stop_file_names.PREVIOUS_REVIEW_STOP_FILE
        self.assertEqual(moved.read_text(), "Review converged.\n")

    def test_a_launch_that_stops_still_moves_the_earlier_review_stop_aside(self):
        old_stop = self.run_folder / stop_file_names.REVIEW_STOP_FILE
        old_stop.write_text("Review converged.\n")

        done = self.run_launch(edit_readme=False, env_overrides=self.home_environment())

        self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertFalse(old_stop.exists())
        moved = self.run_folder / stop_file_names.PREVIOUS_REVIEW_STOP_FILE
        self.assertEqual(moved.read_text(), "Review converged.\n")

    def test_a_launch_refused_for_a_bad_findings_file_still_moves_the_earlier_review_stop_aside(self):
        old_stop = self.run_folder / stop_file_names.REVIEW_STOP_FILE
        old_stop.write_text("Review converged.\n")
        bad_findings = self.run_folder / "bad-findings.md"
        bad_findings.write_text("not a finding line\n")

        done = self.run_launch("--fix", str(bad_findings), env_overrides=self.home_environment())

        self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertFalse(old_stop.exists())
        moved = self.run_folder / stop_file_names.PREVIOUS_REVIEW_STOP_FILE
        self.assertEqual(moved.read_text(), "Review converged.\n")

    def test_a_launch_with_repo_moves_the_review_stop_of_the_starting_folder_not_of_the_reviewed_repo(self):
        start = self.make_repo("start")
        start_run_folder = start / ".git" / code_wait.PHASE_DIR_NAME
        start_run_folder.mkdir()
        (start_run_folder / stop_file_names.REVIEW_STOP_FILE).write_text("the fork's earlier stop\n")
        (self.run_folder / stop_file_names.REVIEW_STOP_FILE).write_text("another session's stop\n")
        (self.repo / "README.md").write_text("hi, edited\n")

        done = subprocess.run([sys.executable, "-I", str(SCRIPT), "launch", "--detach", "--repo", str(self.repo)],
                              cwd=start, text=True, capture_output=True, env=self.launch_environment(), check=False)

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual((start_run_folder / stop_file_names.PREVIOUS_REVIEW_STOP_FILE).read_text(),
                         "the fork's earlier stop\n")
        self.assertEqual((self.run_folder / stop_file_names.REVIEW_STOP_FILE).read_text(), "another session's stop\n")

    def test_a_launch_saves_its_skill_in_the_launch_record(self):
        self.launch()
        record = json.loads((self.loop_dirs(self.repo)[-1] / reviewer_dispatch.LAUNCH_FILE).read_text())
        self.assertEqual(record["packet_args"][:2], ["--skill", "review"])

    def test_a_launch_saves_its_branch_launch_time_and_detach_flag(self):
        before = time.time()
        self.launch()
        record = json.loads((self.loop_dirs(self.repo)[-1] / reviewer_dispatch.LAUNCH_FILE).read_text())
        branch = subprocess.run(["git", "-C", str(self.repo), "branch", "--show-current"], capture_output=True,
                                text=True, check=True).stdout.strip()
        self.assertEqual(record["branch"], branch)
        self.assertGreaterEqual(record["launched_at"], before)
        self.assertIs(record["detach"], True)

    def test_a_launch_from_a_detached_head_saves_an_empty_branch(self):
        subprocess.run(["git", "-C", str(self.repo), "checkout", "--detach"], capture_output=True, check=True)
        self.launch()
        record = json.loads((self.loop_dirs(self.repo)[-1] / reviewer_dispatch.LAUNCH_FILE).read_text())
        self.assertEqual(record["branch"], "")

    def test_a_launch_without_detach_saves_detach_false(self):
        done = self.run_launch(detach=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        record = json.loads((self.loop_dirs(self.repo)[-1] / reviewer_dispatch.LAUNCH_FILE).read_text())
        self.assertIs(record["detach"], False)

    def test_a_refusal_comes_before_any_loop_is_stopped(self):
        # The fix loop sorts first, so a single pass that checks and then stops each loop would stop it before it
        # reached the review loop and refused.
        fix_loop = self.plant_loop(self.repo, "review-script-a-fix", record_repo=self.repo, skill="fix")
        review_loop = self.plant_loop(self.repo, "review-script-b-review", record_repo=self.repo, skill="review")
        fix_file, _handoff = self.write_inputs(self.run_folder)

        done = self.run_launch("--fix", str(fix_file))

        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertTrue(process_is_running(reviewer_dispatch.loop_pid(review_loop)), "the review loop was stopped")
        self.assertTrue(process_is_running(reviewer_dispatch.loop_pid(fix_loop)), "the fix loop was stopped")

    def test_a_loop_of_another_repo_or_another_command_does_not_refuse_a_launch(self):
        other_repo = self.make_repo("otherrepo")
        foreign = self.plant_loop(self.repo, "review-script-foreign-fix", record_repo=other_repo, skill="fix")
        stranger = self.plant_loop(self.repo, "review-script-stranger-none", record_repo=self.repo, skill=None,
                                   command_names_agent=False)

        done = self.run_launch()

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        for planted in (foreign, stranger):
            self.assertTrue(process_is_running(reviewer_dispatch.loop_pid(planted)), f"{planted.name} was stopped")

    def test_a_fix_launch_refuses_a_live_review_loop_and_leaves_it_running(self):
        review_loop = self.plant_loop(self.repo, "review-script-review", record_repo=self.repo, skill="review")
        review_pid = reviewer_dispatch.loop_pid(review_loop)
        fix_file, _handoff = self.write_inputs(self.run_folder)

        done = self.run_launch("--fix", str(fix_file))

        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        output = done.stdout + done.stderr
        for named in (review_loop.name, "started as a review run, not a fix run", str(review_pid)):
            self.assertIn(named, output)
        self.assertIn(f"End the run with a stop that names this loop; launch again after pid {review_pid} exits.",
                      output)
        self.assertNotIn(reviewer_dispatch.WAIT_COMMAND, output)
        self.assertTrue(process_is_running(review_pid), "the review loop was stopped")
        self.assertEqual(self.loop_dirs(self.repo), [review_loop], "a loop folder was made")

    def test_a_loop_record_with_no_skill_reads_as_another_skill(self):
        unlabeled = self.plant_loop(self.repo, "review-script-unlabeled", record_repo=self.repo, skill=None)

        done = self.run_launch()

        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn(unlabeled.name, done.stdout + done.stderr)
        self.assertTrue(process_is_running(reviewer_dispatch.loop_pid(unlabeled)), "the loop was stopped")

    def test_a_fix_relaunch_stops_the_live_fix_loop(self):
        fix_file, _handoff = self.write_inputs(self.run_folder)
        self.launch("--fix", str(fix_file))
        first_dir = self.loop_dirs(self.repo)[-1]
        first_pid = reviewer_dispatch.loop_pid(first_dir)
        fix_file, _handoff = self.write_inputs(self.run_folder)

        output = self.launch("--fix", str(fix_file))

        self.assertIn(f"Stopped the earlier review loop {first_dir.name}", output)
        self.assertTrue(wait_until_gone(first_pid), "the first fix loop is still running")

    def test_a_launch_leaves_a_loop_of_another_repo_and_a_pid_of_another_command_running(self):
        other_repo = self.make_repo("otherrepo")
        self.launch(repo=other_repo)
        other_pid = reviewer_dispatch.loop_pid(self.loop_dirs(other_repo)[-1])
        # A loop folder of this repo's state whose launch record names the other repo.
        foreign_dir = self.plant_loop(self.repo, "review-script-foreign", record_repo=other_repo)
        # A loop folder of this repo whose pid runs a command that does not name its agent id.
        stranger_dir = self.plant_loop(self.repo, "review-script-stranger", record_repo=self.repo,
                                       command_names_agent=False)

        self.launch()

        self.assertTrue(process_is_running(other_pid), "a loop of another repo was stopped")
        for planted in (foreign_dir, stranger_dir):
            self.assertTrue(process_is_running(reviewer_dispatch.loop_pid(planted)),
                            f"{planted.name} was stopped")

    def test_a_launch_goes_on_and_reports_when_ps_fails(self):
        planted = self.plant_loop(self.repo, "review-script-planted", record_repo=self.repo)
        stub_dir = self.temp_root / "failing_ps"
        stub_dir.mkdir()
        stub = stub_dir / "ps"
        stub.write_text("#!/bin/sh\necho 'ps broke' >&2\nexit 2\n")
        stub.chmod(0o755)
        env_overrides = {"PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}"}

        output = self.launch(env_overrides=env_overrides)

        self.assertIn("could not stop the loop", output)
        self.assertTrue(process_is_running(reviewer_dispatch.loop_pid(planted)), "the planted loop was stopped")
        new_dir = [loop_dir for loop_dir in self.loop_dirs(self.repo) if loop_dir != planted][-1]
        self.assertTrue(process_is_running(reviewer_dispatch.loop_pid(new_dir)), "the new loop did not start")

    def test_a_launch_goes_on_and_reports_a_loop_record_it_cannot_read(self):
        corrupt = self.plant_loop(self.repo, "review-script-corrupt", record_repo=self.repo)
        (corrupt / reviewer_dispatch.LAUNCH_FILE).write_text("not json\n")
        wrong_shape = self.plant_loop(self.repo, "review-script-wrongshape", record_repo=self.repo)
        (wrong_shape / reviewer_dispatch.LAUNCH_FILE).write_text(json.dumps({"relaunch_args": {"a": 1}}) + "\n")

        output = self.launch()

        self.assertEqual(output.count("could not stop the loop"), 2, output)
        new_dir = [loop_dir for loop_dir in self.loop_dirs(self.repo) if loop_dir not in (corrupt, wrong_shape)][-1]
        self.assertTrue(process_is_running(reviewer_dispatch.loop_pid(new_dir)), "the new loop did not start")

    def test_a_launch_skips_a_gone_loop_without_reading_its_record(self):
        gone = self.plant_loop(self.repo, "review-script-gone", record_repo=self.repo)
        (gone / reviewer_dispatch.LAUNCH_FILE).write_text(json.dumps({"packet_args": []}) + "\n")
        # A reaped child: its pid is gone. Killing the planted loop would leave a zombie, which still counts as live.
        finished = subprocess.Popen([sys.executable, "-c", "pass"])
        finished.wait()
        (gone / reviewer_dispatch.PID_FILE).write_text(f"{finished.pid}\n")

        output = self.launch()

        self.assertNotIn("could not stop the loop", output)

    def test_a_launch_that_leaves_out_one_ruled_impact_renumbers_user_ruled_and_fixes_the_rest(self):
        impact = "PLAN-IMPACT: AC2 reworded. acceptance_criteria: AC2"
        store = self.temp_root / "store"
        with mock.patch.dict(os.environ, {"HANDBACK_STORE_DIR": str(store)}):
            handback_store.record_ruled_impact(SESSION, impact, os.path.realpath(self.repo), finding_text=impact)
        findings_file = self.temp_root / "three-findings.md"
        findings_file.write_text(f"- README.md:1 first bug\n- {impact}\n- README.md:3 third bug\n")

        output = self.launch("--fix", str(findings_file), "--user-ruled", "2", "--user-ruled", "3")

        self.assertIn("Left out of the fix run", output)
        loop_dir = self.loop_dirs(self.repo)[-1]
        kept = json.loads((loop_dir / "findings.json").read_text())
        self.assertEqual(kept, ["README.md:1 first bug", "README.md:3 third bug"])
        prompt_file = next((self.repo / ".git" / "review-script" / "loop-script").glob("*/prompt.txt"))
        self.assertRegex(prompt_file.read_text(), r"(?m)^user-ruled: 2$")

    def test_a_fix_launch_that_leaves_out_every_finding_gets_the_plain_review_handoff(self):
        impact = "PLAN-IMPACT: AC2 reworded. acceptance_criteria: AC2"
        store = self.temp_root / "store"
        with mock.patch.dict(os.environ, {"HANDBACK_STORE_DIR": str(store)}):
            handback_store.record_ruled_impact(SESSION, impact, os.path.realpath(self.repo), finding_text=impact)
        findings_file = self.temp_root / "one-finding.md"
        findings_file.write_text(f"- {impact}\n")

        self.launch("--fix", str(findings_file), "--user-ruled", "1")

        loop_dir = self.loop_dirs(self.repo)[-1]
        self.assertEqual((loop_dir / "handoff.txt").read_text(), review_launch.DEFAULT_HANDOFF)

    def test_a_session_ruled_flag_reaches_the_prompt_header_of_the_fix_run(self):
        findings_file = self.temp_root / "two-findings.md"
        findings_file.write_text("- README.md:1 first bug\n- README.md:2 second bug\n")

        self.launch("--fix", str(findings_file), "--session-ruled", "2")

        prompt_file = next((self.repo / ".git" / "review-script" / "loop-script").glob("*/prompt.txt"))
        prompt = prompt_file.read_text()
        self.assertRegex(prompt, r"(?m)^session-ruled: 2$")
        self.assertNotIn("user-ruled", prompt)

    def test_the_session_ruled_header_follows_a_ruled_impact_dropped_before_it(self):
        impact = "PLAN-IMPACT: AC2 reworded. acceptance_criteria: AC2"
        store = self.temp_root / "store"
        with mock.patch.dict(os.environ, {"HANDBACK_STORE_DIR": str(store)}):
            handback_store.record_ruled_impact(SESSION, impact, os.path.realpath(self.repo), finding_text=impact)
        findings_file = self.temp_root / "impact-then-bug.md"
        findings_file.write_text(f"- {impact}\n- README.md:2 second bug\n")

        self.launch("--fix", str(findings_file), "--session-ruled", "2")

        prompt_file = next((self.repo / ".git" / "review-script" / "loop-script").glob("*/prompt.txt"))
        self.assertRegex(prompt_file.read_text(), r"(?m)^session-ruled: 1$")

    def test_a_launch_with_no_fix_still_carries_an_adopted_ruling_as_a_finding(self):
        impact = "PLAN-IMPACT: AC2 reworded. acceptance_criteria: AC2"
        store = self.temp_root / "store"
        with mock.patch.dict(os.environ, {"HANDBACK_STORE_DIR": str(store), "CLAUDE_CODE_SESSION_ID": SESSION}):
            handback_store.record_ruled_impact(SESSION, impact, os.path.realpath(self.repo), finding_text=impact,
                                               decision="adopt", owner="the user", ruled_at="2026-11-19 10:00")
            options = review_launch.launch_arguments([])
            found = review_launch.fix_run_findings(options, self.repo)

        self.assertEqual(len(found.findings), 1)
        self.assertIn(impact, found.findings[0])
        self.assertEqual(found.user_ruled_numbers, [1])

    def test_a_session_ruled_flag_with_no_fix_stops_the_launch(self):
        with self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.launch_arguments(["--session-ruled", "1"])
        self.assertIn("needs --fix", str(raised.exception))

    def test_a_session_ruled_number_past_the_findings_stops_the_launch_like_a_user_ruled_one(self):
        findings_file = self.temp_root / "one-finding.md"
        findings_file.write_text("- README.md:1 only bug\n")
        for flag in ("--user-ruled", "--session-ruled"):
            arguments = ["--fix", str(findings_file), "--source", "conversation", flag, "3"]
            options = review_launch.launch_arguments(arguments)
            with self.assertRaises(review_launch.LaunchError) as raised:
                review_launch.fix_run_findings(options, self.repo)
            self.assertIn(f"{flag} 3 names no finding", str(raised.exception))

    def test_relaunch_flags_with_no_repo_value_or_no_repo_flag_name_no_repo(self):
        self.assertIsNone(review_launch.relaunch_repo(["--repo"]))
        self.assertIsNone(review_launch.relaunch_repo([]))

    def plant_loop(self, repo, agent_id, record_repo, command_names_agent=True, skill="review"):
        loop_dir = repo / ".git" / "review-script" / reviewer_dispatch.LOOP_FOLDER / agent_id
        loop_dir.mkdir(parents=True)
        marker = agent_id if command_names_agent else "unrelated"
        process = subprocess.Popen([sys.executable, str(self.loop_stub), marker], start_new_session=True)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        (loop_dir / reviewer_dispatch.PID_FILE).write_text(f"{process.pid}\n")
        record = {"relaunch_args": ["--repo", str(record_repo)]}
        if skill:
            record["packet_args"] = ["--skill", skill]
        (loop_dir / reviewer_dispatch.LAUNCH_FILE).write_text(json.dumps(record) + "\n")
        return loop_dir


class ResolvedBaseGitErrorTest(unittest.TestCase):
    def test_git_failure_in_merge_free_base_stops_the_launch(self):
        error = merge_free_base.MergeBaseGitError("git log failed.")
        with (
            mock.patch.object(review_launch.script_utils, "git_output", return_value="abc123\n"),
            mock.patch.object(merge_free_base, "resolve_base",
                              return_value=merge_free_base.BaseResolution("main", "abc123", "abc123")),
            mock.patch.object(merge_free_base, "merge_free_base", side_effect=error),
            self.assertRaises(review_launch.LaunchError) as raised,
        ):
            review_launch.resolved_base("/repo", "main")
        self.assertIn("Nothing was launched", str(raised.exception))
        self.assertIn("git log failed", str(raised.exception))


class UserRuledHeaderTest(unittest.TestCase):
    def test_the_user_ruled_time_is_the_plan_ruling_form_the_deviation_entry_takes(self):
        options = argparse.Namespace(fix="findings.md", skill="code", lane="code", no_review=False, fast=False,
                                     iter=None, fix_rounds=0, post_cap_passes="", user_ruled=[1],
                                     session_ruled=[], ci_gate="", skip_gates=[])

        pairs = dict(review_launch.header_pairs(options, "", [], pathlib.Path("findings.md")))

        self.assertRegex(pairs["user-ruled-at"], r"^\d{4}-\d\d-\d\d \d\d:\d\d$")
        self.assertEqual(pairs["user-ruled"], "1")

    def test_session_ruled_numbers_are_written_as_a_header_pair_with_no_ruling_time(self):
        options = argparse.Namespace(fix="findings.md", skill="code", lane="code", no_review=False, fast=False,
                                     iter=None, fix_rounds=0, post_cap_passes="", user_ruled=[],
                                     session_ruled=[2, 3], ci_gate="", skip_gates=[])

        pairs = dict(review_launch.header_pairs(options, "", [], pathlib.Path("findings.md")))

        self.assertEqual(pairs["session-ruled"], "2, 3")
        self.assertNotIn("user-ruled-at", pairs)

    def test_a_launch_with_no_fix_flag_but_findings_to_apply_writes_the_fix_first_mode(self):
        options = argparse.Namespace(fix=None, skill="code", lane="code", no_review=False, fast=False,
                                     iter=None, fix_rounds=0, post_cap_passes="", user_ruled=[],
                                     session_ruled=[], ci_gate="", skip_gates=[])

        with_findings = dict(review_launch.header_pairs(options, "", [], pathlib.Path("findings.json")))
        without_findings = dict(review_launch.header_pairs(options, "", [], None))

        self.assertEqual(with_findings["mode"], "fix-first")
        self.assertEqual(without_findings["mode"], "review-first")

    def test_a_ci_gate_option_is_written_as_a_header_pair(self):
        options = argparse.Namespace(fix="findings.md", skill="code", lane="code", no_review=False, fast=False,
                                     iter=None, fix_rounds=0, post_cap_passes="", user_ruled=[],
                                     session_ruled=[], ci_gate="run-42", skip_gates=[])

        pairs = dict(review_launch.header_pairs(options, "", [], pathlib.Path("findings.md")))

        self.assertEqual(pairs["ci-gate"], "run-42")

    def test_the_ci_gate_argument_is_parsed_and_reaches_the_launch_header(self):
        options = review_launch.launch_arguments(["--ci-gate", "run-42"])

        pairs = dict(review_launch.header_pairs(options, "", [], None))

        self.assertEqual(options.ci_gate, "run-42")
        self.assertEqual(pairs["ci-gate"], "run-42")

    def test_a_relaunch_keeps_the_ci_gate_when_one_is_set(self):
        options = argparse.Namespace(base="", fast=False, deep=False, tests=[], lane="code", ci_gate="run-42",
                                     source="", aikido_targets=[], pr="",
                                     skip_gates=[])

        args = review_launch.relaunch_args(options, pathlib.Path("repo"), [], pathlib.Path("handoff.md"))

        position = args.index("--ci-gate")
        self.assertEqual(args[position:position + 2], ["--ci-gate", "run-42"])

    def test_the_skip_gate_argument_is_written_as_a_skip_gates_header_pair(self):
        options = review_launch.launch_arguments(["--skip-gate", "full-check"])

        pairs = dict(review_launch.header_pairs(options, "", [], None))

        self.assertEqual(pairs["skip-gates"], "full-check")

    def test_an_unknown_skip_gate_argument_is_refused(self):
        with self.assertRaises(review_launch.LaunchError) as caught:
            review_launch.launch_arguments(["--skip-gate", "lint"])

        self.assertIn("--skip-gate", str(caught.exception))
        self.assertIn("full-check", str(caught.exception))

    def test_no_skip_gate_argument_writes_no_skip_gates_pair(self):
        options = review_launch.launch_arguments([])

        self.assertNotIn("skip-gates", dict(review_launch.header_pairs(options, "", [], None)))

    def test_a_relaunch_keeps_the_skip_gate_when_one_is_set(self):
        options = argparse.Namespace(base="", fast=False, deep=False, tests=[], lane="code", ci_gate="",
                                     source="", aikido_targets=[], pr="",
                                     skip_gates=["full-check"])

        args = review_launch.relaunch_args(options, pathlib.Path("repo"), [], pathlib.Path("handoff.md"))

        position = args.index("--skip-gate")
        self.assertEqual(args[position:position + 2], ["--skip-gate", "full-check"])

    def test_a_relaunch_adds_no_ci_gate_flag_when_none_is_set(self):
        options = argparse.Namespace(base="", fast=False, deep=False, tests=[], lane="code", ci_gate="",
                                     source="", aikido_targets=[], pr="",
                                     skip_gates=[])

        args = review_launch.relaunch_args(options, pathlib.Path("repo"), [], pathlib.Path("handoff.md"))

        self.assertNotIn("--ci-gate", args, "no gate set must add no flag")

    def test_no_ci_gate_option_writes_no_ci_gate_pair(self):
        options = argparse.Namespace(fix="findings.md", skill="code", lane="code", no_review=False, fast=False,
                                     iter=None, fix_rounds=0, post_cap_passes="", user_ruled=[],
                                     session_ruled=[], ci_gate="", skip_gates=[])

        pairs = dict(review_launch.header_pairs(options, "", [], pathlib.Path("findings.md")))

        self.assertNotIn("ci-gate", pairs)

    def test_no_user_ruled_pair_is_written_without_user_ruled_numbers(self):
        options = argparse.Namespace(fix="findings.md", skill="code", lane="code", no_review=False, fast=False,
                                     iter=None, fix_rounds=0, post_cap_passes="", user_ruled=[],
                                     session_ruled=[], ci_gate="", skip_gates=[])

        pairs = dict(review_launch.header_pairs(options, "", [], pathlib.Path("findings.md")))

        self.assertNotIn("user-ruled", pairs)
        self.assertNotIn("user-ruled-at", pairs)


class StopLoopTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.loop_dir = pathlib.Path(temp_dir.name) / "review-script-x"
        self.loop_dir.mkdir()
        self.repo = pathlib.Path(temp_dir.name).resolve()
        self.launch_file = self.loop_dir / reviewer_dispatch.LAUNCH_FILE

    def write_record(self, relaunch_args):
        self.launch_file.write_text(json.dumps({"packet_args": [], "relaunch_args": relaunch_args}) + "\n")

    def stop(self, wait_seconds):
        with mock.patch.object(review_launch.process_group, "group_id", return_value=4242), \
                mock.patch.object(review_launch.process_group, "terminate_group", return_value=True), \
                mock.patch.object(review_launch.process_group, "group_is_alive", return_value=True), \
                mock.patch.object(review_launch.process_group, "STOP_WAIT_SECONDS", wait_seconds), \
                contextlib.redirect_stderr(io.StringIO()) as stderr, \
                contextlib.redirect_stdout(io.StringIO()) as stdout:
            review_launch.stop_loop(self.loop_dir, 4242, self.repo)
        return stdout.getvalue(), stderr.getvalue()

    def test_stop_waits_for_a_child_that_outlives_the_leader(self):
        # The leader dies on SIGTERM at once; its child ignores SIGTERM for a moment, then exits.
        # The child prints its pid only once SIGTERM is ignored, so the signal cannot arrive before that.
        child_code = ("import os, signal, time\n"
                      "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                      "print(os.getpid(), flush=True)\n"
                      "time.sleep(1.0)\n")
        leader_code = ("import subprocess, sys, time\n"
                       f"subprocess.Popen([sys.executable, '-c', {child_code!r}])\n"
                       "time.sleep(60)\n")
        leader = subprocess.Popen([sys.executable, "-c", leader_code], stdout=subprocess.PIPE, text=True,
                                  start_new_session=True)
        child_pid = int(leader.stdout.readline())
        self.addCleanup(self.kill_if_running, child_pid)
        group = process_group.group_id(leader.pid)
        # Reap the leader as soon as it dies: a zombie leader would keep the group alive.
        reaper = threading.Thread(target=leader.wait)
        reaper.start()
        self.addCleanup(reaper.join)
        # Registered after the join so it runs first: a failed stop_loop must not leave the join waiting 60 s.
        self.addCleanup(leader.kill)

        with contextlib.redirect_stderr(io.StringIO()) as stderr, contextlib.redirect_stdout(io.StringIO()):
            review_launch.stop_loop(self.loop_dir, leader.pid, self.repo)

        self.assertFalse(process_group.group_is_alive(group), "stop_loop returned while the child still lived")
        self.assertEqual(stderr.getvalue(), "")

    @staticmethod
    def kill_if_running(pid):
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            return

    def stop_with(self, group, signalled):
        with mock.patch.object(review_launch.process_group, "group_id", return_value=group), \
                mock.patch.object(review_launch.process_group, "terminate_group", return_value=signalled), \
                mock.patch.object(review_launch.process_group, "wait_until_group_gone") as waited, \
                contextlib.redirect_stderr(io.StringIO()) as stderr, \
                contextlib.redirect_stdout(io.StringIO()) as stdout:
            review_launch.stop_loop(self.loop_dir, 4242, self.repo)
        return stdout.getvalue(), stderr.getvalue(), waited

    def test_a_leader_with_no_group_prints_nothing_and_does_not_wait(self):
        stdout, stderr, waited = self.stop_with(group=None, signalled=True)
        self.assertEqual((stdout, stderr), ("", ""))
        waited.assert_not_called()

    def test_a_leader_that_was_not_signalled_prints_nothing_and_does_not_wait(self):
        stdout, stderr, waited = self.stop_with(group=4242, signalled=False)
        self.assertEqual((stdout, stderr), ("", ""))
        waited.assert_not_called()

    def test_a_stopped_loop_is_announced_on_stdout(self):
        stdout, stderr, waited = self.stop_with(group=4242, signalled=True)
        waited.assert_called_once()
        self.assertIn("Stopped the earlier review loop", stdout)
        self.assertIn("pid 4242", stdout)
        self.assertEqual(stderr, "")

    def test_a_loop_that_outlives_the_wait_is_named_on_stderr(self):
        announcement, errors = self.stop(wait_seconds=0.1)
        self.assertIn("Stopped the earlier review loop", announcement)
        self.assertIn("pid 4242", announcement)
        self.assertIn("pid 4242", errors)
        self.assertIn("is still running after", errors)

    def test_a_record_with_no_repo_is_a_launch_error_that_stop_reports(self):
        self.write_record(["--lane", "none"])
        with self.assertRaises(review_launch.LaunchError):
            review_launch.loop_repo(self.launch_file)
        with mock.patch.object(review_launch.process_group, "command_line", return_value="loop review-script-x"), \
                contextlib.redirect_stderr(io.StringIO()) as stderr:
            loop = review_launch.live_loop_of(self.loop_dir, 4242, self.repo)
        self.assertIsNone(loop, "a loop whose record cannot be read must not be stopped")
        self.assertIn("names no --repo", stderr.getvalue())

    def test_a_record_that_is_not_a_json_object_is_a_launch_error_from_loop_skill(self):
        self.launch_file.write_text("[]\n")
        with self.assertRaises(review_launch.LaunchError) as raised:
            review_launch.loop_skill(self.launch_file)
        self.assertIn(str(self.launch_file), str(raised.exception))
        self.assertNotIn("--launch", str(raised.exception))


if __name__ == "__main__":
    unittest.main()

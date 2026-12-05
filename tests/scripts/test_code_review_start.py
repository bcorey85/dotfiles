"""Tests for code_review_start.py: the prompt header of the review loop and the detached run."""
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

import edit_transcripts
import toolkit_paths

REVIEW_START = toolkit_paths.CODE_DIR / "code_review_start.py"
PLAN = "\n".join([
    "## Phase Status", "", "- [ ] Phase 1: First (risk: low)", "- [ ] Phase 2: Second (risk: low)", "",
    "## Phase 1: First", "", "### Changes Required", "", "#### 1. One", "**File**: `src/one.py`", "",
    "## Phase 2: Second", "", "### Changes Required", "", "#### 1. Two", "**File**: `src/two.py`", ""])


BASE = "abc1234"
SAMPLE_COMMANDS = ["ruff check {files:.py}", "python3 -m pytest {tests:.py}"]
STALE_PROSE_COMMAND = f"python3 {toolkit_paths.CODE_DIR / 'stale_prose.py'} --base {BASE}"


def writer_of(live_row):
    """A holder_with_paths stand-in: `live_row` wrote every dirty path asked about; None means no writer. Like the
    real function, it finds no holder for an empty own session id."""
    def find(_repo, dirty, own_session_id, _commit="HEAD"):
        if live_row is None or not own_session_id:
            return None
        return types.SimpleNamespace(row=live_row, paths=list(dirty))
    return find


class CodeReviewStartTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = pathlib.Path(folder.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / "docs/plans/p").mkdir(parents=True)
        (self.repo / "docs/plans/p/spec.md").write_text(PLAN)
        (self.repo / "handoff.txt").write_text("  Phase 1 is done.\n")

    def start(self, *extra, env=None):
        return subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "docs/plans/p/spec.md", "1",
                               "handoff.txt", "--base", BASE, *extra], cwd=self.repo, capture_output=True, text=True,
                              check=False,
                              env={**os.environ, "CLAUDE_CODE_SESSION_ID": "test-session", **(env or {})})

    def test_a_dry_run_prints_the_header_the_later_phase_files_and_the_handoff(self):
        done = self.start("--dry-run")

        self.assertEqual(done.returncode, 0, done.stderr)
        header, _, handoff = done.stdout.partition("\n\n")
        self.assertEqual(header.splitlines(), [
            "mode: review-first", "caller: code", "lane: lane-a", f"repo: {self.repo}", "plan: docs/plans/p/spec.md",
            "phase: 1", "later-phase files: src/two.py"])
        self.assertEqual(handoff.strip(), "Phase 1 is done.")

    def test_the_prompt_gate_env_line_carries_the_personal_file_assignment(self):
        subprocess.run(["git", "-C", str(self.repo), "remote", "add", "origin", "git@x:org/app.git"], check=True)
        gate_env_file = self.repo / "personal-gate-env.json"
        gate_env_file.write_text(json.dumps({"app": ["PLUGINS=1"]}))

        done = self.start("--dry-run", env={"CLAUDE_GATE_ENV_FILE": str(gate_env_file)})

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("gate-env: PLUGINS=1\n", done.stdout)

    def test_a_malformed_personal_gate_env_file_stops_the_start_with_a_traceback_naming_the_file(self):
        gate_env_file = self.repo / "personal-gate-env.json"
        gate_env_file.write_text("{nope")

        done = self.start("--dry-run", env={"CLAUDE_GATE_ENV_FILE": str(gate_env_file)})

        self.assertNotEqual(done.returncode, 0)
        self.assertIn(str(gate_env_file), done.stderr)

    def test_a_later_phase_file_this_phase_already_changed_is_not_a_later_phase_file(self):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                        "--allow-empty", "-m", "base"], check=True)
        (self.repo / "src").mkdir()
        (self.repo / "src/two.py").write_text("# guide lines phase 1 wrote\n")

        done = subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "docs/plans/p/spec.md", "1",
                               "handoff.txt", "--base", "HEAD", "--dry-run"], cwd=self.repo, capture_output=True,
                              text=True, check=False, env={**os.environ, "CLAUDE_CODE_SESSION_ID": "test-session"})

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("later-phase files:", done.stdout)

    def load_module(self):
        module_spec = importlib.util.spec_from_file_location("code_review_start", REVIEW_START)
        code_review_start = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(code_review_start)
        return code_review_start

    def test_the_gate_commands_come_from_the_phase_section_of_the_plan(self):
        (self.repo / "pyproject.toml").write_text("[tool.ruff]\n")
        code_review_start = self.load_module()

        commands = code_review_start.phase_gate_commands(self.repo, "docs/plans/p/spec.md", "2", BASE)

        self.assertEqual(commands, [*SAMPLE_COMMANDS, STALE_PROSE_COMMAND])

    def test_a_plan_with_no_entry_for_the_phase_gives_the_gate_commands_of_the_whole_plan(self):
        (self.repo / "pyproject.toml").write_text("[tool.ruff]\n")
        code_review_start = self.load_module()

        commands = code_review_start.phase_gate_commands(self.repo, "docs/plans/p/spec.md", "9", BASE)

        self.assertEqual(commands, SAMPLE_COMMANDS)

    def test_the_live_run_passes_each_gate_command_to_the_loop(self):
        (self.repo / "pyproject.toml").write_text("[tool.ruff]\n")
        code_review_start = self.load_module()

        _printed, _prompt_folder, _loop_folder, command = self.run_live(code_review_start, write_packet=False)

        self.fake_handback.record_script_dispatch.assert_called_once_with("test-session", self.repo)
        passed = [command[at + 1] for at, word in enumerate(command) if word == "--gate-command"]
        self.assertEqual(passed, [*SAMPLE_COMMANDS, STALE_PROSE_COMMAND])
        self.assertTrue(code_review_start.coder_gate.is_stale_prose_check(passed[-1]))

    def run_live(self, code_review_start, write_packet, packet_text="status: converged\n",
                 plan="docs/plans/p/spec.md"):
        # Runs main with the loop mocked; `write_packet` puts `packet_text` in packet.txt beside the prompt file.
        argv = ["code_review_start.py", "lane-a", plan, "1", str(self.repo / "handoff.txt"),
                "--base", BASE]
        output = io.StringIO()

        with mock.patch.object(code_review_start, "subprocess") as fake_subprocess, \
                mock.patch.object(code_review_start, "handback_hook") as self.fake_handback, \
                mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "test-session"}), \
                mock.patch.object(pathlib.Path, "cwd", return_value=self.repo), \
                contextlib.redirect_stdout(output):
            fake_subprocess.run.return_value = mock.Mock(returncode=0)
            real_write_script_prompt = code_review_start.write_script_prompt
            prompt_folders = []

            def write_script_prompt(*args):
                prompt_file, log_path = real_write_script_prompt(*args)
                prompt_folders.append(prompt_file.parent)
                if write_packet:
                    (prompt_file.parent / "packet.txt").write_text(packet_text)
                return prompt_file, log_path

            with mock.patch.object(code_review_start, "write_script_prompt", write_script_prompt):
                code_review_start.main(argv)

        command = fake_subprocess.run.call_args.args[0]
        state_dir = command[command.index("--state-dir") + 1]
        agent_id = command[command.index("--agent-id") + 1]
        loop_folder = pathlib.Path(state_dir) / "loop-script" / agent_id

        return output.getvalue(), prompt_folders[0], loop_folder, command

    def test_the_live_run_hands_the_reviewers_to_the_fork_and_names_the_loop_folder(self):
        code_review_start = self.load_module()

        _printed, prompt_folder, _loop_folder, command = self.run_live(code_review_start, write_packet=False)

        self.assertEqual(command[command.index("--reviewers") + 1], "main")
        loop_dir_file = self.repo / ".git/code-phase/loop-dir"
        self.assertEqual(loop_dir_file.read_text().strip(), str(prompt_folder))

    def test_a_missing_handoff_file_stops_with_its_path_and_no_traceback(self):
        done = subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "docs/plans/p/spec.md", "1",
                               str(self.repo / ".git/code-phase/handoff.txt"), "--base", "HEAD", "--detach"],
                              cwd=self.repo, capture_output=True, text=True, check=False,
                              env={**os.environ, "CLAUDE_CODE_SESSION_ID": "test-session"})

        self.assertNotEqual(done.returncode, 0)
        self.assertIn(f"no hand-off file at {self.repo / '.git/code-phase/handoff.txt'}", done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def test_a_handoff_an_earlier_phase_review_read_stops_the_next_phase_review(self):
        code_review_start = self.load_module()
        handoff_text = (self.repo / "handoff.txt").read_text()
        self.assertIsNone(code_review_start.record_handoff_phase(self.repo, "docs/plans/p/spec.md", "1", handoff_text))
        self.assertIsNone(code_review_start.record_handoff_phase(self.repo, "docs/plans/p/spec.md", "1", handoff_text),
                          "a rerun passes")

        done = subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "docs/plans/p/spec.md", "2",
                               "handoff.txt", "--base", "HEAD", "--detach"], cwd=self.repo, capture_output=True,
                              text=True, check=False, env={**os.environ, "CLAUDE_CODE_SESSION_ID": "test-session"})

        self.assertEqual(done.returncode, 1)
        self.assertIn("Phase 1's review read, not one for Phase 2", done.stderr)
        self.assertIn(str(self.repo / ".git/code-phase/handoff.txt"), done.stderr)
        self.assertIn(str(self.repo / ".git/code-phase/handoff-phases.json"), done.stderr)
        self.assertFalse((self.repo / ".git/code-phase/pid").exists(), "no loop starts")

    def test_a_new_handoff_for_the_next_phase_is_recorded_for_that_phase(self):
        code_review_start = self.load_module()
        code_review_start.record_handoff_phase(self.repo, "plan-a", "1", "handoff one\n")

        self.assertIsNone(code_review_start.record_handoff_phase(self.repo, "plan-a", "2", "handoff two\n"))
        self.assertEqual(code_review_start.record_handoff_phase(self.repo, "plan-a", "3", "handoff two\n"), "2")

    def test_the_same_handoff_text_under_a_different_plan_passes(self):
        code_review_start = self.load_module()
        code_review_start.record_handoff_phase(self.repo, "plan-a", "1", "handoff one\n")

        self.assertIsNone(code_review_start.record_handoff_phase(self.repo, "plan-b", "2", "handoff one\n"))

    def test_detach_drops_the_loop_folder_an_earlier_phase_named(self):
        code_review_start = self.load_module()
        phase_dir = self.repo / ".git/code-phase"
        phase_dir.mkdir()
        (phase_dir / "loop-dir").write_text("/old/loop\n")

        with mock.patch.object(code_review_start, "subprocess") as fake_subprocess, \
                contextlib.redirect_stdout(io.StringIO()):
            fake_subprocess.Popen.return_value = mock.Mock(pid=4242)
            code_review_start.detach(self.repo, ["code_review_start.py", "lane-a", "--detach"],
                                     code_review_start.ReviewScope([], "", [], None))

        self.assertFalse((phase_dir / "loop-dir").exists())

    def test_detach_refuses_while_another_review_loop_of_this_repo_runs(self):
        code_review_start = self.load_module()
        phase_dir = self.repo / ".git/code-phase"
        phase_dir.mkdir()
        (phase_dir / "pid").write_text(str(os.getpid()))
        (phase_dir / "loop-dir").write_text("/running/loop\n")
        (phase_dir / "review.out").write_text("running loop output\n")

        with mock.patch.object(code_review_start, "subprocess") as fake_subprocess, \
                self.assertRaises(SystemExit) as stop:
            code_review_start.detach(self.repo, ["code_review_start.py", "lane-a", "--detach"],
                                     code_review_start.ReviewScope([], "", [], None))

        self.assertIn(str(os.getpid()), str(stop.exception.code))
        self.assertIn("/running/loop", str(stop.exception.code))
        fake_subprocess.Popen.assert_not_called()
        self.assertEqual((phase_dir / "pid").read_text(), str(os.getpid()))
        self.assertEqual((phase_dir / "review.out").read_text(), "running loop output\n")

    def test_the_live_run_records_the_lane_and_phase_for_the_ask_rows(self):
        self.run_live(self.load_module(), write_packet=False)

        run_record = json.loads((self.repo / ".git/code-phase/run.json").read_text())
        self.assertEqual(set(run_record), {"lane", "phase", "loop_dir", "plan"})
        self.assertEqual((run_record["lane"], run_record["phase"]), ("lane-a", "1"))
        self.assertEqual(run_record["plan"], str((self.repo / "docs/plans/p/spec.md").resolve()))

    def test_the_live_run_with_no_plan_records_no_plan_key(self):
        self.run_live(self.load_module(), write_packet=False, plan="-")

        run_record = json.loads((self.repo / ".git/code-phase/run.json").read_text())
        self.assertEqual(set(run_record), {"lane", "phase", "loop_dir"})

    def test_the_live_run_records_the_loop_folder_that_loop_dir_names(self):
        _printed, prompt_folder, _loop_folder, _command = self.run_live(self.load_module(), write_packet=False)

        run_record = json.loads((self.repo / ".git/code-phase/run.json").read_text())
        self.assertEqual(run_record["loop_dir"], str(prompt_folder))

    def git(self, *args):
        done = subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                              capture_output=True, text=True, check=True)
        return done.stdout.strip()

    def test_a_merge_commit_after_the_phase_is_left_out_of_the_review_diff(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("branch", "-M", "main")
        base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "-b", "integration")
        (self.repo / "integration.py").write_text("from the integration branch\n")
        self.git("add", "integration.py")
        self.git("commit", "-q", "-m", "integration change")
        self.git("checkout", "-q", "main")
        (self.repo / "phase.py").write_text("the phase\n")
        self.git("add", "phase.py")
        self.git("commit", "-q", "-m", "the phase")
        self.git("merge", "-q", "--no-ff", "-m", "merge integration", "integration")
        (self.repo / "handoff.txt").write_text("  files:\n    - path: x\n      why: the phase\n")

        done = subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "-", "1", "handoff.txt", "--base", base,
                               "--dry-run"], cwd=self.repo, capture_output=True, text=True, check=False,
                              env={**os.environ, "CLAUDE_CODE_SESSION_ID": "test-session"})

        self.assertEqual(done.returncode, 0, done.stderr)
        header, _, handoff = done.stdout.partition("\n\n")
        base_line = next(line for line in header.splitlines() if line.startswith("base: "))
        review_base = base_line.removeprefix("base: ")
        self.assertNotEqual(review_base, base)
        self.assertIn("- path: phase.py", handoff)
        self.assertNotIn("integration.py", handoff)
        diff_names = self.git("diff", "--name-only", review_base).splitlines()
        self.assertIn("phase.py", diff_names)
        self.assertNotIn("integration.py", diff_names)

    def master_and_feature(self):
        """Commit f.py on master, branch feature off it with phase.py. Returns the fork point."""
        (self.repo / "f.py").write_text("base\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("branch", "-M", "master")
        fork_point = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "-b", "feature")
        (self.repo / "phase.py").write_text("the phase\n")
        self.git("add", "phase.py")
        self.git("commit", "-q", "-m", "the phase")
        (self.repo / "handoff.txt").write_text("  files:\n    - path: x\n      why: the phase\n")
        return fork_point

    def merge_side_branch_into_feature(self, fork_point):
        self.git("checkout", "-q", "-b", "side", fork_point)
        (self.repo / "side.py").write_text("from the side branch\n")
        self.git("add", "side.py")
        self.git("commit", "-q", "-m", "side change")
        self.git("checkout", "-q", "feature")
        self.git("merge", "-q", "--no-ff", "-m", "merge side", "side")

    def advance_master(self):
        self.git("checkout", "-q", "master")
        (self.repo / "master_only.py").write_text("master moved\n")
        self.git("add", "master_only.py")
        self.git("commit", "-q", "-m", "master moved")
        self.git("checkout", "-q", "feature")
        return self.git("rev-parse", "master")

    def dry_run_result(self, base):
        return subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "-", "1", "handoff.txt", "--base", base,
                               "--dry-run"], cwd=self.repo, capture_output=True, text=True, check=False,
                              env={**os.environ, "CLAUDE_CODE_SESSION_ID": "test-session"})

    def dry_run(self, base):
        done = self.dry_run_result(base)
        self.assertEqual(done.returncode, 0, done.stderr)
        header, _, handoff = done.stdout.partition("\n\n")
        return header.splitlines(), handoff

    def test_a_moved_base_with_a_merge_on_the_branch_is_folded_from_the_merge_base(self):
        fork_point = self.master_and_feature()
        self.merge_side_branch_into_feature(fork_point)
        master_tip = self.advance_master()

        header_lines, handoff = self.dry_run("master")

        base_line = next(line for line in header_lines if line.startswith("base: "))
        review_base = base_line.removeprefix("base: ")
        self.assertNotIn(review_base, (fork_point, master_tip))
        self.assertIn("given-base: master", header_lines)
        base_files = self.git("ls-tree", "-r", "--name-only", review_base).splitlines()
        self.assertIn("side.py", base_files)
        self.assertNotIn("master_only.py", base_files)
        self.assertIn("- path: phase.py", handoff)
        self.assertNotIn("side.py", handoff)

    def test_an_ancestor_base_with_a_merge_on_the_branch_names_the_typed_base_as_given(self):
        fork_point = self.master_and_feature()
        self.merge_side_branch_into_feature(fork_point)

        header_lines, handoff = self.dry_run("master")

        base_line = next(line for line in header_lines if line.startswith("base: "))
        self.assertNotEqual(base_line, f"base: {fork_point}")
        self.assertIn("given-base: master", header_lines)
        self.assertNotIn("side.py", handoff)

    def test_a_base_with_no_merge_base_stops_the_run_with_the_recovery_command(self):
        (self.repo / "f.py").write_text("base\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("branch", "-M", "master")
        self.git("checkout", "-q", "--orphan", "unrelated")
        (self.repo / "other.py").write_text("unrelated\n")
        self.git("add", "other.py")
        self.git("commit", "-q", "-m", "unrelated")
        self.git("checkout", "-q", "master")
        (self.repo / "handoff.txt").write_text("handoff\n")

        done = self.dry_run_result("unrelated")

        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(done.stdout, "")
        self.assertIn("no merge base", done.stderr)
        self.assertIn("git merge-base HEAD unrelated", done.stderr)

    def test_a_base_branch_that_moved_ahead_is_replaced_by_the_merge_base_and_both_are_named(self):
        fork_point = self.master_and_feature()
        self.advance_master()

        header_lines, handoff = self.dry_run("master")

        self.assertIn(f"base: {fork_point}", header_lines)
        self.assertIn("given-base: master", header_lines)
        self.assertIn("- path: phase.py", handoff)

    def test_an_ancestor_base_ref_writes_no_given_base_line(self):
        fork_point = self.master_and_feature()

        header_lines, _ = self.dry_run("master")

        self.assertIn(f"base: {fork_point}", header_lines)
        self.assertFalse([line for line in header_lines if line.startswith("given-base")])

    def test_a_merge_that_cannot_fold_into_the_base_stops_the_run_naming_it(self):
        (self.repo / "f.py").write_text("base\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("branch", "-M", "main")
        base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "--orphan", "unrelated")
        (self.repo / "f.py").write_text("another history\n")
        self.git("add", "f.py")
        self.git("commit", "-q", "-m", "unrelated")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--allow-unrelated-histories", "-X", "ours", "-m", "merge unrelated", "unrelated")
        merge = self.git("rev-parse", "HEAD")

        done = subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "-", "1", "handoff.txt", "--base", base,
                               "--dry-run"], cwd=self.repo, capture_output=True, text=True, check=False,
                              env={**os.environ, "CLAUDE_CODE_SESSION_ID": "test-session"})

        self.assertNotEqual(done.returncode, 0)
        self.assertIn(merge, done.stderr)

    def test_a_start_refused_while_a_loop_runs_leaves_the_run_record_as_it_was(self):
        phase_dir = self.repo / ".git/code-phase"
        phase_dir.mkdir()
        (phase_dir / "pid").write_text(str(os.getpid()))
        run_file = phase_dir / "run.json"
        run_file.write_text('{"lane": "running-lane", "phase": "9"}\n')

        done = self.start("--detach")

        self.assertEqual(done.returncode, 1)
        self.assertIn("another review loop of this repo still runs", done.stderr)
        self.assertEqual(run_file.read_text(), '{"lane": "running-lane", "phase": "9"}\n')

    def test_the_live_run_prints_the_packet_the_loop_wrote_beside_the_prompt(self):
        printed, prompt_folder, loop_folder, _command = self.run_live(self.load_module(), write_packet=True)

        self.assertIn("status: converged", printed)
        self.assertEqual(loop_folder, prompt_folder, "the loop writes its packet where the run looks for it")

    def test_the_live_run_names_the_log_when_the_loop_wrote_no_packet(self):
        printed, folder, _loop_folder, _command = self.run_live(self.load_module(), write_packet=False)

        self.assertIn("No packet. Log: ", printed)
        self.assertIn(str(self.repo / ".git/code-step/loop-script"), str(folder))

    def test_a_dash_for_the_plan_leaves_out_the_plan_lines_and_takes_the_gate_files_from_the_handoff(self):
        (self.repo / "pyproject.toml").write_text("[tool.ruff]\n")
        (self.repo / "handoff.txt").write_text("handoff:\n  files:\n    - path: src/one.py\n      change: x\n")
        base = self.commit_base()
        code_review_start = self.load_module()

        done = subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "-", "1", "handoff.txt", "--base", base,
                               "--dry-run"], cwd=self.repo, capture_output=True, text=True, check=False)
        commands = code_review_start.phase_gate_commands(self.repo, "-", "1", BASE,
                                                         (self.repo / "handoff.txt").read_text())

        self.assertEqual(done.returncode, 0, done.stderr)
        header = done.stdout.partition("\n\n")[0].splitlines()
        self.assertEqual(["mode: review-first", "caller: code", "lane: lane-a", f"repo: {self.repo}",
                          f"base: {base}"], header)
        self.assertEqual(SAMPLE_COMMANDS, commands)

    def test_a_handoff_that_names_a_repo_root_file_gets_its_gate(self):
        (self.repo / "pyproject.toml").write_text("[tool.ruff]\n")
        (self.repo / "app.py").write_text("")
        code_review_start = self.load_module()

        commands = code_review_start.phase_gate_commands(self.repo, "-", "1", BASE,
                                                         "handoff:\n  files:\n    - path: app.py\n      change: x\n")

        self.assertEqual(SAMPLE_COMMANDS, commands)

    def commit_base(self):
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run([*git, "add", "-A"], cwd=self.repo, check=True)
        subprocess.run([*git, "commit", "-q", "-m", "base"], cwd=self.repo, check=True)
        done = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, capture_output=True, text=True, check=True)
        return done.stdout.strip()

    def test_the_handoff_files_come_from_git_and_only_the_coders_why_lines_are_kept(self):
        base = self.commit_base()
        (self.repo / "src").mkdir()
        (self.repo / "src/tracked.py").write_text("a = 1\n")
        subprocess.run(["git", "add", "src/tracked.py"], cwd=self.repo, check=True)
        (self.repo / "docs/plans/p/spec.md").write_text(PLAN + "edited\n")
        (self.repo / "src/untracked.py").write_text("b = 2\n")
        coder_handoff = "\n".join([
            "handoff:", "  files:", "    - path: src/untracked.py", "      change: invented export foo",
            "      why:", "        - lines: 1-1", "          note: kept", "    - path: src/forgotten_by_git.py",
            "      change: not changed at all", "  tests-run: none", "  iter: 0", ""])
        (self.repo / "handoff.txt").write_text(coder_handoff)

        done = subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "-", "1", "handoff.txt", "--base", base,
                               "--dry-run"], cwd=self.repo, capture_output=True, text=True, check=False)

        self.assertEqual(done.returncode, 0, done.stderr)
        handoff = done.stdout.partition("\n\n")[2]
        paths = [line.split("path: ")[1] for line in handoff.splitlines() if "path: " in line]
        self.assertEqual(["docs/plans/p/spec.md", "handoff.txt", "src/tracked.py", "src/untracked.py"], paths)
        self.assertNotIn("invented export", handoff)
        self.assertNotIn("forgotten_by_git", handoff)
        self.assertIn("      why:\n        - lines: 1-1\n          note: kept\n  tests-run: none", handoff)

    def test_the_handoff_files_leave_out_the_plan_folder(self):
        base = self.commit_base()
        (self.repo / "src").mkdir()
        (self.repo / "src/one.py").write_text("a = 1\n")
        (self.repo / "docs/plans/p/spec.md").write_text(PLAN + "edited\n")
        (self.repo / "docs/plans/p/research.md").write_text("notes\n")
        (self.repo / "handoff.txt").write_text("handoff:\n  files:\n    - path: src/one.py\n  iter: 0\n")

        done = subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "docs/plans/p/spec.md", "1", "handoff.txt",
                               "--base", base, "--dry-run"], cwd=self.repo, capture_output=True, text=True, check=False)

        self.assertEqual(done.returncode, 0, done.stderr)
        handoff = done.stdout.partition("\n\n")[2]
        paths = [line.split("path: ")[1] for line in handoff.splitlines() if "path: " in line]
        self.assertEqual(["handoff.txt", "src/one.py"], paths)

    def test_a_dry_run_records_no_handoff_phase(self):
        done = self.start("--dry-run")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((self.repo / ".git/code-phase/handoff-phases.json").exists())

    def test_an_unreadable_handoff_phases_file_stops_with_its_path_and_the_recovery(self):
        phases_file = self.repo / ".git/code-phase/handoff-phases.json"
        for bad_text in ('{"digest": ', '["a"]', '{"digest": 3}'):
            with self.subTest(bad_text=bad_text):
                phases_file.parent.mkdir(exist_ok=True)
                phases_file.write_text(bad_text)

                done = self.start()

                self.assertEqual(done.returncode, 1, done.stderr)
                self.assertIn(str(phases_file), done.stderr)
                self.assertIn('{"<sha256>": "<plan>#<phase>"}', done.stderr)
                self.assertIn("Delete it and run this step again", done.stderr)

    def test_a_base_that_is_not_a_commit_stops_the_run_when_the_handoff_lists_files(self):
        (self.repo / "handoff.txt").write_text("handoff:\n  files:\n    - path: a.py\n  iter: 0\n")

        done = self.start("--dry-run")

        self.assertNotEqual(done.returncode, 0)
        self.assertIn("is not a commit", done.stderr)

    def dirty_record(self, unchanged, holder=None):
        """A start record whose dirty files are all recorded as gone, so each is unchanged while it stays absent."""
        return {"head": BASE, "dirty": dict.fromkeys(unchanged), "holder": holder, "sessions": [],
                "started_at": None}

    def held_rows(self, unchanged, live_row, phase="2"):
        code_review_start = self.load_module()
        record = self.dirty_record(unchanged)
        with mock.patch.object(code_review_start, "checked_start_record", return_value=record), \
                mock.patch.object(code_review_start, "foreign_untracked", return_value=[]), \
                mock.patch.object(code_review_start.phase_start.dirty_writers, "holder_with_paths",
                                  side_effect=writer_of(live_row)), \
                mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "test-session"}), \
                contextlib.redirect_stderr(io.StringIO()):
            held = code_review_start.held_scope(self.repo, "abc", "docs/plans/p/spec.md", phase)
            return held.dirty











    def other_session_setup(self, code_review_start, other_written, dirty_files):
        """Commits a base, makes `dirty_files` dirty and records them, lets the session "other-session" write
        `other_written` and the run's own coder write phase.py. Returns (config dir, start record)."""
        git = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t"]
        (self.repo / "base.py").write_text("base\n")
        subprocess.run([*git, "add", "base.py"], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "base"], check=True)
        config = self.config_dir()
        (config / "sessions").mkdir(exist_ok=True)
        (config / "projects" / "p").mkdir(parents=True, exist_ok=True)

        row = {"pid": os.getpid(), "sessionId": "other-session", "name": "lane-b", "cwd": str(self.repo)}
        (config / "sessions" / "other.json").write_text(json.dumps(row))
        (config / "projects" / "p" / "other-session.jsonl").write_text(
            edit_transcripts.edit_lines([self.repo / name for name in other_written]))
        (config / "projects" / "p" / "test-session.jsonl").write_text("")
        subagents = config / "projects" / "p" / "test-session" / "subagents"
        subagents.mkdir(parents=True)
        (subagents / "agent-coder.jsonl").write_text(edit_transcripts.edit_lines([self.repo / "phase.py"]))
        dirty = {}
        for name in dirty_files:
            (self.repo / name).write_text(f"{name}\n")
            dirty[name] = code_review_start.phase_start.worktree_snapshot.file_hash(self.repo, name)
        head = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        record = {"head": head, "dirty": dirty, "holder": None, "sessions": [], "started_at": None}
        return config, record




    def test_a_dry_run_with_no_session_id_prints_the_prompt(self):
        (self.repo / "src").mkdir()
        (self.repo / "src/two.py").write_text("x\n")
        environment = {key: value for key, value in os.environ.items() if key != "CLAUDE_CODE_SESSION_ID"}

        done = subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "docs/plans/p/spec.md", "1",
                               "handoff.txt", "--base", BASE, "--dry-run"], cwd=self.repo, capture_output=True,
                              text=True, check=False, env=environment)

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("lane: lane-a", done.stdout)

    def commit_empty(self):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                        "--allow-empty", "-m", "base"], check=True)

    def run_main(self, code_review_start, extra, environment):
        """Runs main in this process with the loop's repo as the cwd; returns (stdout, stderr)."""
        argv = ["code_review_start.py", "lane-a", "docs/plans/p/spec.md", "1", str(self.repo / "handoff.txt"),
                "--base", "HEAD", *extra]
        output = io.StringIO()
        errors = io.StringIO()
        with mock.patch.dict(os.environ, environment, clear=True), \
                mock.patch.object(pathlib.Path, "cwd", return_value=self.repo), \
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            code_review_start.main(argv)
        return output.getvalue(), errors.getvalue()


    def test_a_detached_run_hands_its_review_scope_to_the_child_which_does_not_compute_it_again(self):
        self.commit_empty()
        code_review_start = self.load_module()
        environment = {**os.environ, "CLAUDE_CODE_SESSION_ID": "test-session"}

        with mock.patch.object(code_review_start, "subprocess") as fake_subprocess:
            fake_subprocess.Popen.return_value = mock.Mock(pid=4242)
            self.run_main(code_review_start, ["--detach"], environment)
        child_command = fake_subprocess.Popen.call_args.args[0]

        self.assertIn("--scope-file", child_command)
        with mock.patch.object(code_review_start, "review_scope", side_effect=AssertionError("computed twice")):
            printed, _errors = self.run_main(code_review_start, [*child_command[2:], "--dry-run"], environment)
        self.assertIn("lane: lane-a", printed)

    def test_a_coder_model_option_writes_the_coder_model_header_line(self):
        done = self.start("--coder-model", "haiku", "--dry-run")

        self.assertEqual(done.returncode, 0, done.stderr)
        header = done.stdout.partition("\n\n")[0]
        self.assertEqual(header.splitlines()[-1], "coder-model: haiku")

    def test_no_coder_model_option_writes_no_coder_model_line(self):
        done = self.start("--dry-run")

        self.assertNotIn("coder-model", done.stdout)

    def test_a_detached_run_keeps_the_coder_model_for_its_child(self):
        self.commit_empty()
        code_review_start = self.load_module()
        environment = {**os.environ, "CLAUDE_CODE_SESSION_ID": "test-session"}

        with mock.patch.object(code_review_start, "subprocess") as fake_subprocess:
            fake_subprocess.Popen.return_value = mock.Mock(pid=4242)
            self.run_main(code_review_start, ["--coder-model", "haiku", "--detach"], environment)
        child_command = fake_subprocess.Popen.call_args.args[0]

        printed, _errors = self.run_main(code_review_start, [*child_command[2:], "--dry-run"], environment)
        self.assertIn("coder-model: haiku", printed)

    def test_a_ci_gate_option_writes_the_ci_gate_header_line(self):
        done = self.start("--ci-gate", "run-42", "--dry-run")

        self.assertEqual(done.returncode, 0, done.stderr)
        header = done.stdout.partition("\n\n")[0]
        self.assertIn("ci-gate: run-42", header.splitlines())

    def test_a_skip_gate_option_writes_the_skip_gates_header_line(self):
        done = self.start("--skip-gate", "full-check", "--dry-run")

        self.assertEqual(done.returncode, 0, done.stderr)
        header = done.stdout.partition("\n\n")[0]
        self.assertIn("skip-gates: full-check", header.splitlines())

    def test_a_skip_gate_option_with_a_ci_gate_option_writes_both_header_lines(self):
        done = self.start("--skip-gate", "full-check", "--ci-gate", "run-42", "--dry-run")

        self.assertEqual(done.returncode, 0, done.stderr)
        header_lines = done.stdout.partition("\n\n")[0].splitlines()
        self.assertIn("skip-gates: full-check", header_lines)
        self.assertIn("ci-gate: run-42", header_lines)

    def test_no_skip_gate_option_writes_no_skip_gates_line(self):
        done = self.start("--dry-run")

        self.assertNotIn("skip-gates:", done.stdout.partition("\n\n")[0])

    def test_an_unknown_skip_gate_name_stops_naming_the_known_gates(self):
        done = self.start("--skip-gate", "lint", "--dry-run")

        self.assertNotEqual(done.returncode, 0)
        self.assertIn("'lint'", done.stderr)
        self.assertIn("full-check", done.stderr)

    def test_a_skip_gate_option_with_no_value_or_a_flag_as_value_prints_usage(self):
        for args in (("--skip-gate",), ("--skip-gate", "--dry-run")):
            with self.subTest(args=args):
                done = self.start(*args)

                self.assertNotEqual(done.returncode, 0)
                self.assertIn("code_review_start.py", done.stderr)
                self.assertNotIn("is not a gate", done.stderr)

    def test_a_repeated_skip_gate_option_is_written_once_and_an_unknown_second_name_stops(self):
        done = self.start("--skip-gate", "full-check", "--skip-gate", "full-check", "--dry-run")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.partition("\n\n")[0].count("skip-gates:"), 1)
        self.assertIn("skip-gates: full-check", done.stdout.partition("\n\n")[0].splitlines())

        done = self.start("--skip-gate", "full-check", "--skip-gate", "lint", "--dry-run")

        self.assertNotEqual(done.returncode, 0)
        self.assertIn("'lint'", done.stderr)

    def test_a_detached_run_keeps_the_skip_gate_option_for_its_child(self):
        self.commit_empty()
        code_review_start = self.load_module()
        environment = {**os.environ, "CLAUDE_CODE_SESSION_ID": "test-session"}

        with mock.patch.object(code_review_start, "subprocess") as fake_subprocess:
            fake_subprocess.Popen.return_value = mock.Mock(pid=4242)
            self.run_main(code_review_start, ["--skip-gate", "full-check", "--detach"], environment)
        child_command = fake_subprocess.Popen.call_args.args[0]

        flag_index = child_command.index("--skip-gate")
        self.assertEqual(child_command[flag_index + 1], "full-check")

    def test_no_ci_gate_option_writes_no_ci_gate_line(self):
        done = self.start("--dry-run")

        self.assertEqual(done.returncode, 0, done.stderr)
        header = done.stdout.partition("\n\n")[0]
        self.assertNotIn("ci-gate:", header)

    def test_a_coder_model_option_whose_value_is_another_option_stops_with_the_usage(self):
        done = self.start("--coder-model", "--detach")

        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--coder-model", done.stderr)
        self.assertNotIn("coder-model:", done.stdout)

    def test_a_ci_gate_option_with_no_value_stops_with_the_usage(self):
        done = self.start("--dry-run", "--ci-gate")

        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--ci-gate", done.stderr)
        self.assertNotIn("ci-gate:", done.stdout)

    def test_a_ci_gate_option_whose_value_is_another_option_stops_with_the_usage(self):
        done = self.start("--ci-gate", "--detach")

        self.assertNotEqual(done.returncode, 0)
        self.assertIn("--ci-gate", done.stderr)
        self.assertNotIn("ci-gate:", done.stdout)

    def test_a_detached_run_keeps_the_ci_gate_for_its_child(self):
        self.commit_empty()
        code_review_start = self.load_module()
        environment = {**os.environ, "CLAUDE_CODE_SESSION_ID": "test-session"}

        with mock.patch.object(code_review_start, "subprocess") as fake_subprocess:
            fake_subprocess.Popen.return_value = mock.Mock(pid=4242)
            self.run_main(code_review_start, ["--ci-gate", "run-42", "--detach"], environment)
        child_command = fake_subprocess.Popen.call_args.args[0]

        printed, _errors = self.run_main(code_review_start, [*child_command[2:], "--dry-run"], environment)
        self.assertIn("ci-gate: run-42", printed)

    def test_a_run_with_no_session_id_stops_before_it_starts(self):
        environment = {key: value for key, value in os.environ.items() if key != "CLAUDE_CODE_SESSION_ID"}

        done = subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "docs/plans/p/spec.md", "1",
                               "handoff.txt", "--base", BASE], cwd=self.repo, capture_output=True, text=True,
                              check=False, env=environment)

        self.assertNotEqual(done.returncode, 0)
        self.assertIn("CLAUDE_CODE_SESSION_ID", done.stderr)



    def test_too_few_arguments_print_the_usage(self):
        done = subprocess.run([sys.executable, str(REVIEW_START), "lane-a"], cwd=self.repo, capture_output=True,
                              text=True, check=False)

        self.assertEqual(done.returncode, 1)
        self.assertIn("code_review_start.py <lane> <plan> <phase> <handoff file>", done.stderr)

    def test_ruled_out_flag_writes_header_and_excludes_path_from_handoff_files(self):
        self.commit_empty()
        base = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
        (self.repo / "kept.py").write_text("x = 1\n")
        (self.repo / "ruled.py").write_text("y = 2\n")
        (self.repo / "handoff.txt").write_text("handoff:\n  files:\n    - path: kept.py\n")

        done = subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "docs/plans/p/spec.md", "1",
                               "handoff.txt", "--base", base, "--ruled-out", "ruled.py", "--dry-run"],
                              cwd=self.repo, capture_output=True, text=True, check=False)

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("ruled-out files: ruled.py", done.stdout)
        self.assertIn("- path: kept.py", done.stdout)
        self.assertNotIn("- path: ruled.py", done.stdout)

    def test_detach_refusal_names_own_live_loop_and_unserved_reviewer_request(self):
        phase_dir = self.repo / ".git" / "code-phase"
        phase_dir.mkdir(exist_ok=True)
        loop_folder = self.repo / ".git" / "code-step" / "loop-script-live"
        requests_dir = loop_folder / "reviewer-requests"
        requests_dir.mkdir(parents=True)
        report_file = requests_dir / "r3-code-reviewer.md"
        (requests_dir / "round-3.json").write_text(json.dumps({
            "round": 3,
            "requests": [{"role": "code-reviewer", "agent": "code-reviewer",
                          "prompt_file": str(requests_dir / "p.md"),
                          "report_file": str(report_file)}],
        }))
        (phase_dir / "pid").write_text(str(os.getpid()))
        (phase_dir / "loop-dir").write_text(f"{loop_folder}\n")
        (phase_dir / "run.json").write_text(json.dumps({"lane": "lane-a", "phase": "1",
                                                        "loop_dir": str(loop_folder)}))

        done = subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "docs/plans/p/spec.md", "1",
                               "handoff.txt", "--base", BASE, "--detach"],
                              cwd=self.repo, capture_output=True, text=True, check=False)

        self.assertNotEqual(done.returncode, 0)
        self.assertIn("own review loop", done.stderr)
        self.assertIn("lane-a", done.stderr)
        self.assertIn("round 3 code-reviewer", done.stderr)

    def test_detach_names_the_wait_command_and_leaves_a_pid_for_it(self):
        code_review_start = self.load_module()
        output = io.StringIO()

        with mock.patch.object(code_review_start, "subprocess") as fake_subprocess, \
                contextlib.redirect_stdout(output):
            popen = fake_subprocess.Popen
            popen.return_value = mock.Mock(pid=4242)
            code_review_start.detach(self.repo, ["code_review_start.py", "lane-a", "--detach"],
                                     code_review_start.ReviewScope([], "", [], None))

        self.assertIn("python3 ~/.claude/scripts/code/code_wait.py review", output.getvalue())
        self.assertIn("Bash timeout set to 600000", output.getvalue())
        self.assertNotIn("--detach", popen.call_args.args[0])
        self.assertIs(popen.call_args.kwargs["start_new_session"], True)
        self.assertIs(popen.call_args.kwargs["stdin"], fake_subprocess.DEVNULL)
        phase_dir = self.repo / ".git/code-phase"
        self.assertEqual((phase_dir / "pid").read_text(), "4242")
        self.assertTrue((phase_dir / "review.out").exists())

    def test_the_scope_field_code_wait_reads_is_a_field_of_the_review_scope(self):
        code_review_start = self.load_module()

        self.assertIn(code_review_start.code_wait.HELD_CHANGED_FIELD, code_review_start.ReviewScope._fields)


    def write_start_record(self, holder=True, **fields):
        self.commit_empty()
        head = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
        record = {"head": head, "dirty": {}, "sessions": ["test-session"], "started_at": None,
                  "holder": {"session": "lane-b", "cwd": str(self.repo)} if holder else None, **fields}
        folder = self.repo / ".git" / "code-phase"
        folder.mkdir(exist_ok=True)
        (folder / "start.json").write_text(json.dumps(record))

    def scope_of(self, plan_text=None, handoff=None, live_row=None, session_id="test-session"):
        """(review_scope of the second plan phase under a fake config dir, the loaded module)."""
        if plan_text is not None:
            (self.repo / "docs/plans/p/spec.md").write_text(plan_text)
        if handoff is not None:
            (self.repo / "handoff.txt").write_text(handoff)
        code_review_start = self.load_module()
        environment = {"CLAUDE_CODE_SESSION_ID": session_id, "CLAUDE_CONFIG_DIR": str(self.config_dir())}
        with mock.patch.dict(os.environ, environment), \
                mock.patch.object(code_review_start.phase_start.dirty_writers, "holder_with_paths",
                                  side_effect=writer_of(live_row)), \
                contextlib.redirect_stderr(io.StringIO()):
            scope = code_review_start.review_scope(self.repo, "HEAD", (self.repo / "handoff.txt").read_text(),
                                                   "docs/plans/p/spec.md", "2")
        return scope, code_review_start

    def config_dir(self):
        if not hasattr(self, "_config_dir"):
            folder = tempfile.TemporaryDirectory()
            self.addCleanup(folder.cleanup)
            self._config_dir = pathlib.Path(folder.name)
        return self._config_dir

    def coder_transcript(self, session_id, written, agent_type="coder", age_seconds=0):
        """A subagent transcript of `session_id` whose agent wrote the file `written` (repo relative)."""
        folder = self.config_dir() / "projects" / "p" / session_id / "subagents"
        folder.mkdir(parents=True, exist_ok=True)
        call = {"type": "tool_use", "name": "Write", "input": {"file_path": str(self.repo / written)}}
        transcript = folder / f"agent-{agent_type}-{written.replace('/', '_')}.jsonl"
        transcript.write_text(json.dumps({"message": {"content": [call]}}) + "\n")
        transcript.with_suffix(".meta.json").write_text(json.dumps({"agentType": agent_type}))
        if age_seconds:
            modified = transcript.stat().st_mtime - age_seconds
            os.utime(transcript, (modified, modified))
        return transcript

    def held_paths(self, scope):
        return [row["path"] for row in scope.holders]

    def untracked_held_paths(self, scope, module):
        return [row["path"] for row in scope.holders if row["claim"].startswith(module.UNTRACKED_UNATTRIBUTED)]






















if __name__ == "__main__":
    unittest.main()

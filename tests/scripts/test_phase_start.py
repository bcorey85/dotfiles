"""Tests for phase_start.py, the record of the tree a /code phase starts from, and the held files code_review_start.py
reads from it. Set PHASE_START_SCRIPT to run against another copy."""
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import edit_transcripts
import toolkit_paths

PHASE_START = pathlib.Path(os.environ.get("PHASE_START_SCRIPT") or toolkit_paths.CODE_DIR / "phase_start.py")
REVIEW_START = PHASE_START.parent / "code_review_start.py"
ENV = {**os.environ, "CLAUDE_CODE_SESSION_ID": "test-session"}


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          capture_output=True, text=True, check=True).stdout.strip()


def held_by_rows(header_lines):
    """The parsed rows of the `held-by:` line among the prompt header's lines."""
    held_by_line = next(line for line in header_lines if line.startswith("held-by: "))
    return json.loads(held_by_line.removeprefix("held-by: "))


class PhaseStartTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        scratch = pathlib.Path(folder.name).resolve()
        self.repo = scratch / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        for name in ("mine.py", "theirs.py", "shared.py"):
            (self.repo / name).write_text(f"# {name}\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "base")
        self.home = scratch / "home"
        self.home.mkdir()
        self.config_dir = scratch / "config"
        (self.config_dir / "sessions").mkdir(parents=True)
        self.handoff = scratch / "handoff.txt"
        self.handoff.write_text("  files:\n    - path: mine.py\n      why: the phase change\n")

    def phase_start(self):
        return self.phase_start_with()

    def phase_start_with(self, *flags, session_id="test-session"):
        environment = {**ENV, "XDG_STATE_HOME": str(self.home / "state"), "HOME": str(self.home),
                       "CLAUDE_CONFIG_DIR": str(self.config_dir), "CLAUDE_CODE_SESSION_ID": session_id}
        return subprocess.run([sys.executable, str(PHASE_START), *flags], cwd=self.repo, capture_output=True,
                              text=True, check=False, env=environment)

    def write_lane(self, reports_to):
        """A lane file whose worktree is the repo, reporting to `reports_to`, under a temp XDG state folder."""
        lanes = self.home / "state" / "herdr-lanes"
        lanes.mkdir(parents=True, exist_ok=True)
        entry = {"name": "lane", "worktree": str(self.repo), "main_checkout": str(self.repo), "branch": "b",
                 "brief": "x", "session_id": "", "reports_to": reports_to,
                 "started_at": "2026-11-24T00:00:00+00:00"}
        (lanes / "lane.json").write_text(json.dumps(entry))

    def write_live_session(self, name):
        row = {"name": name, "sessionId": "s-" + name, "pid": os.getpid()}
        (self.config_dir / "sessions" / f"{os.getpid()}.json").write_text(json.dumps(row))

    def start_json(self):
        return json.loads((self.repo / ".git/code-phase/start.json").read_text())

    def load_phase_start_module(self):
        module_spec = importlib.util.spec_from_file_location("phase_start_under_test", PHASE_START)
        module = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(module)
        return module

    def recorded_dirty(self):
        return sorted(json.loads((self.repo / ".git/code-phase/start.json").read_text())["dirty"])

    def test_a_review_start_that_exits_early_leaves_no_earlier_phase_packet_for_the_wait(self):
        phase_dir = self.repo / ".git/code-phase"
        phase_dir.mkdir()
        earlier_loop = self.repo.parent / "earlier-loop"
        earlier_loop.mkdir()
        (earlier_loop / "packet.txt").write_text("status: converged\n")
        (phase_dir / "loop-dir").write_text(f"{earlier_loop}\n")
        (phase_dir / "review.out").write_text("status: converged\n")
        (phase_dir / "run.json").write_text(json.dumps({"lane": "lane-a", "phase": "1", "loop_dir": str(earlier_loop)}))
        self.phase_start()
        env = {**ENV, "CLAUDE_CONFIG_DIR": str(self.config_dir)}
        refused = subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "-", "2", str(self.handoff), "--base",
                                  "no-such-ref", "--detach"], cwd=self.repo, capture_output=True, text=True,
                                 check=False, env=env)

        waited = subprocess.run([sys.executable, str(REVIEW_START.parent / "code_wait.py"), "review"], cwd=self.repo,
                                capture_output=True, text=True, check=False, env=env)

        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("no-such-ref", refused.stderr)
        self.assertFalse((phase_dir / "loop-dir").exists())
        self.assertEqual((phase_dir / "loop-dir.prev").read_text().strip(), str(earlier_loop))
        self.assertEqual(waited.returncode, 1)
        self.assertIn("Run this phase's `code_review_start.py ... --detach` line again", waited.stdout)
        self.assertNotIn("status: converged", waited.stdout)

    def test_a_second_phase_start_at_the_same_head_keeps_the_first_record(self):
        (self.repo / "theirs.py").write_text("# another session's edit\n")
        self.phase_start()
        (self.repo / "mine.py").write_text("# the first phase's file\n")
        (self.repo / ".git/code-phase/handoff.txt").write_text(self.handoff.read_text())

        done = self.phase_start()

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual(self.recorded_dirty(), ["theirs.py"])

    def test_a_holder_first_dirty_at_a_later_phase_start_is_held_and_the_phases_own_file_is_not(self):
        self.phase_start()
        (self.repo / "mine.py").write_text("# the first phase's file\n")
        (self.repo / "theirs.py").write_text("# an edit another session made during phase one\n")
        (self.repo / ".git/code-phase/handoff.txt").write_text(self.handoff.read_text())

        done = self.phase_start()

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.recorded_dirty(), ["theirs.py"])
        (self.repo / "shared.py").write_text("# the second phase's coder\n")
        self.register_live_session("other-session", self.repo)
        review = self.review_prompt(done.stdout.strip())
        header = review.stdout.partition("\n\n")[0]
        self.assertIn("held files: theirs.py", header.splitlines())

    def test_a_new_run_whose_report_to_session_is_not_live_stops_and_lists_the_live_names(self):
        self.write_lane("ghost-orchestrator")
        self.write_live_session("real-orchestrator")
        result = self.phase_start_with("--new-run")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("ghost-orchestrator", result.stderr)
        self.assertIn("real-orchestrator", result.stderr)
        self.assertFalse((self.repo / ".git/code-phase/start.json").exists())

    def test_a_new_run_whose_report_to_session_is_live_goes_on(self):
        self.write_lane("real-orchestrator")
        self.write_live_session("real-orchestrator")
        self.assertEqual(self.phase_start_with("--new-run").returncode, 0)

    def test_a_new_run_reporting_to_a_derived_name_session_goes_on_with_a_note(self):
        self.write_lane("agent-evals-c3")
        row = {"name": "agent-evals-18", "nameSource": "derived", "sessionId": "s-derived", "pid": os.getpid(),
               "cwd": "/home/someone/agent-evals"}
        (self.config_dir / "sessions" / f"{os.getpid()}.json").write_text(json.dumps(row))
        result = self.phase_start_with("--new-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("agent-evals-c3", result.stderr)

    def test_a_derived_name_row_of_another_folder_does_not_excuse_a_missing_report_to_session(self):
        self.write_lane("agent-evals-c3")
        row = {"name": "other-18", "nameSource": "derived", "sessionId": "s-derived", "pid": os.getpid(),
               "cwd": "/home/someone/other"}
        (self.config_dir / "sessions" / f"{os.getpid()}.json").write_text(json.dumps(row))
        self.assertNotEqual(self.phase_start_with("--new-run").returncode, 0)

    def test_a_new_run_with_no_lane_file_or_no_report_to_goes_on(self):
        self.assertEqual(self.phase_start_with("--new-run").returncode, 0)
        self.write_lane("")
        self.assertEqual(self.phase_start_with("--new-run").returncode, 0)

    def test_new_run_replaces_the_record(self):
        (self.repo / "theirs.py").write_text("# another session's edit\n")
        self.phase_start()
        (self.repo / "mine.py").write_text("# a file dirty at the new run's start\n")

        done = self.phase_start_with("--new-run")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.recorded_dirty(), ["mine.py", "theirs.py"])

    def test_a_moved_head_replaces_the_record(self):
        (self.repo / "theirs.py").write_text("# another session's edit\n")
        self.phase_start()
        git(self.repo, "commit", "-q", "-am", "next")
        (self.repo / "mine.py").write_text("# dirty after the commit\n")

        done = self.phase_start()

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.recorded_dirty(), ["mine.py"])

    def test_a_record_that_does_not_parse_is_replaced_with_a_note_naming_the_file(self):
        self.phase_start()
        record_file = self.repo / ".git/code-phase/start.json"
        record_file.write_text("{}")
        (self.repo / "theirs.py").write_text("# another session's edit\n")

        done = self.phase_start()

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(str(record_file), done.stderr)
        self.assertEqual(self.recorded_dirty(), ["theirs.py"])

    def test_an_unknown_argument_stops_before_any_record_is_written(self):
        done = self.phase_start_with("--new_run")

        self.assertNotEqual(done.returncode, 0)
        self.assertIn("usage: phase_start.py [--new-run | --resume]", done.stderr)
        self.assertFalse((self.repo / ".git/code-phase/start.json").exists())

    def test_a_stale_stop_file_is_renamed_to_stop_prev_replacing_an_older_one(self):
        run_folder = self.repo / ".git/code-phase"
        run_folder.mkdir()
        (run_folder / "stop.md").write_text("the stale stop\n")
        (run_folder / "stop.prev.md").write_text("an older stop\n")
        (run_folder / "review-stop.md").write_text("a review stop\n")

        done = self.phase_start()

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((run_folder / "stop.md").exists())
        self.assertEqual((run_folder / "stop.prev.md").read_text(), "the stale stop\n")
        self.assertEqual((run_folder / "review-stop.md").read_text(), "a review stop\n")

    def test_the_last_handoff_is_moved_to_handoff_prev_replacing_an_older_one(self):
        run_folder = self.repo / ".git/code-phase"
        run_folder.mkdir()
        (run_folder / "handoff.txt").write_text("the last phase's hand-off\n")
        (run_folder / "handoff.prev.txt").write_text("an older hand-off\n")

        done = self.phase_start()

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((run_folder / "handoff.txt").exists())
        self.assertEqual((run_folder / "handoff.prev.txt").read_text(), "the last phase's hand-off\n")

    def test_a_first_phase_with_no_handoff_creates_no_handoff_prev(self):
        run_folder = self.repo / ".git/code-phase"
        run_folder.mkdir()

        done = self.phase_start()

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((run_folder / "handoff.prev.txt").exists())

    def test_a_failed_handoff_rename_names_phase_start_on_stderr_and_the_script_goes_on(self):
        run_folder = self.repo / ".git/code-phase"
        run_folder.mkdir()
        (run_folder / "handoff.txt").write_text("the last hand-off\n")
        (run_folder / "handoff.prev.txt").mkdir()

        done = self.phase_start()

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("phase_start: could not move", done.stderr)
        self.assertEqual(done.stdout.strip(), git(self.repo, "rev-parse", "HEAD"))

    def test_a_failed_stop_rename_names_phase_start_on_stderr_and_the_script_goes_on(self):
        run_folder = self.repo / ".git/code-phase"
        run_folder.mkdir()
        (run_folder / "stop.md").write_text("the stale stop\n")
        (run_folder / "stop.prev.md").mkdir()

        done = self.phase_start()

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("phase_start: could not move", done.stderr)
        self.assertEqual(done.stdout.strip(), git(self.repo, "rev-parse", "HEAD"))

    def review_prompt(self, base):
        return subprocess.run([sys.executable, str(REVIEW_START), "lane-a", "-", "1", str(self.handoff), "--base", base,
                               "--dry-run"], cwd=self.repo, capture_output=True, text=True, check=False,
                              env={**ENV, "CLAUDE_CONFIG_DIR": str(self.config_dir)})

    def register_live_session(self, session_id, cwd, name="lane-b", wrote=("theirs.py", "shared.py", "mine.py"),
                              timestamp=edit_transcripts.AFTER_HEAD):
        """A live registry row (this test process's pid) for a session working in `cwd`, and a transcript with one
        Edit call, after the HEAD commit, on each file named in `wrote` (relative to the repo)."""
        row = {"pid": os.getpid(), "sessionId": session_id, "name": name, "cwd": str(cwd)}
        (self.config_dir / "sessions" / f"{session_id}.json").write_text(json.dumps(row))
        transcript = edit_transcripts.edit_lines([self.repo / name_written for name_written in wrote], timestamp)
        projects = self.config_dir / "projects" / "p"
        projects.mkdir(parents=True, exist_ok=True)
        (projects / f"{session_id}.jsonl").write_text(transcript)

    def test_a_live_other_session_in_the_repo_that_wrote_no_dirty_file_is_no_holder(self):
        (self.repo / "theirs.py").write_text("# someone's edit\n")
        self.register_live_session("other-session", self.repo, wrote=())

        done = self.phase_start()

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIsNone(self.start_json()["holder"])

    def test_two_live_sessions_that_both_wrote_a_dirty_file_name_no_holder(self):
        (self.repo / "theirs.py").write_text("# someone's edit\n")
        self.register_live_session("other-session", self.repo)
        self.register_live_session("third-session", self.repo, name="lane-c")

        done = self.phase_start()

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIsNone(self.start_json()["holder"])

    def test_the_record_names_head_and_every_dirty_file_and_the_sha_is_printed(self):
        (self.repo / "theirs.py").write_text("# another session's edit\n")
        (self.repo / "new.txt").write_text("untracked\n")

        done = self.phase_start()

        self.assertEqual(done.returncode, 0, done.stderr)
        head = git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(done.stdout.strip(), head)
        record = json.loads((self.repo / ".git/code-phase/start.json").read_text())
        self.assertEqual(record["head"], head)
        self.assertEqual(sorted(record["dirty"]), ["new.txt", "theirs.py"])

    def test_a_file_dirty_at_the_phase_start_with_the_same_bytes_is_held_out_of_the_review(self):
        (self.repo / "theirs.py").write_text("# another session's edit\n")
        (self.repo / "shared.py").write_text("# another session's edit\n")
        base = self.phase_start().stdout.strip()
        (self.repo / "mine.py").write_text("# the phase's coder\n")
        (self.repo / "shared.py").write_text("# the phase's coder edited it too\n")
        self.register_live_session("other-session", self.repo)

        done = self.review_prompt(base)

        self.assertEqual(done.returncode, 0, done.stderr)
        header, _, handoff = done.stdout.partition("\n\n")
        self.assertIn("held files: theirs.py", header.splitlines())
        holders = held_by_rows(header.splitlines())
        self.assertEqual(holders, [{"path": "theirs.py", "session": "lane-b",
                                    "claim": f"dirty at the run start, unchanged now; session in {self.repo}"}])
        self.assertIn("- path: mine.py", handoff)
        self.assertIn("- path: shared.py", handoff)
        self.assertNotIn("theirs.py", handoff)

    def unregister_live_session(self, session_id):
        (self.config_dir / "sessions" / f"{session_id}.json").unlink()

    def test_with_a_recorded_holder_a_file_edited_after_the_start_stays_held_and_is_named_as_a_tool_fault(self):
        (self.repo / "theirs.py").write_text("# another session's edit\n")
        (self.repo / "shared.py").write_text("# another session's edit\n")
        self.register_live_session("other-session", self.repo)
        base = self.phase_start().stdout.strip()
        (self.repo / "shared.py").write_text("# edited during the phase\n")
        self.unregister_live_session("other-session")

        done = self.review_prompt(base)

        self.assertEqual(done.returncode, 0, done.stderr)
        header = done.stdout.partition("\n\n")[0].splitlines()
        self.assertIn("held files: shared.py, theirs.py", header)
        holders = held_by_rows(header)
        claims = {row["path"]: row["claim"] for row in holders}
        self.assertEqual(claims["shared.py"], f"dirty at the run start, changed since; session in {self.repo}")
        self.assertEqual(claims["theirs.py"], f"dirty at the run start, unchanged now; session in {self.repo}")
        self.assertIn("tool fault: held files changed since the run start (by the coder or by the session that holds "
                      "them); review left them out, so check them: shared.py", header)

    def test_a_fresh_start_records_the_live_other_session_as_holder_with_the_runs_session_and_time(self):
        (self.repo / "theirs.py").write_text("# another session's edit\n")
        self.register_live_session("other-session", self.repo)

        done = self.phase_start()

        self.assertEqual(done.returncode, 0, done.stderr)
        record = self.start_json()
        self.assertEqual(record["holder"], {"session": "lane-b", "cwd": str(self.repo)})
        self.assertEqual(record["sessions"], ["test-session"])
        self.assertIsInstance(record["started_at"], float)

    def test_a_second_start_from_another_session_keeps_the_record_and_adds_its_session_id(self):
        self.register_live_session("other-session", self.repo)
        self.phase_start()
        first = self.start_json()
        self.unregister_live_session("other-session")
        self.register_live_session("later-session", self.repo, name="lane-c")

        done = self.phase_start_with(session_id="second-session")

        self.assertEqual(done.returncode, 0, done.stderr)
        second = self.start_json()
        for key in ("head", "dirty", "started_at", "holder"):
            self.assertEqual(second[key], first[key], key)
        self.assertEqual(second["sessions"], ["test-session", "second-session"])

    def test_a_kept_record_with_no_holder_gets_the_session_live_at_the_next_start(self):
        (self.repo / "theirs.py").write_text("# another session's edit\n")
        self.phase_start()
        self.assertIsNone(self.start_json()["holder"])
        self.register_live_session("other-session", self.repo)

        self.phase_start_with(session_id="second-session")

        self.assertEqual(self.start_json()["holder"], {"session": "lane-b", "cwd": str(self.repo)})

    def write_own_coder_transcript(self, session_id, written):
        """A subagent transcript of `session_id` with an Edit, after the HEAD commit, on each repo file in `written`."""
        transcript = edit_transcripts.edit_lines([self.repo / name_written for name_written in written])
        subagents = self.config_dir / "projects" / "p" / session_id / "subagents"
        subagents.mkdir(parents=True, exist_ok=True)
        (subagents / "agent-coder.jsonl").write_text(transcript)

    def test_a_kept_record_holder_ignores_the_own_sessions_files_and_finds_the_other_writer(self):
        (self.repo / "earlier.py").write_text("# the first phase\n")
        (self.repo / "theirs.py").write_text("# another session's edit\n")
        self.phase_start()
        self.register_live_session("second-session", self.repo, name="lane-c", wrote=())
        self.write_own_coder_transcript("second-session", ["earlier.py"])
        self.register_live_session("other-session", self.repo, wrote=("theirs.py",))
        self.register_live_session("third-session", self.repo, name="lane-d", wrote=("earlier.py",))

        self.phase_start_with(session_id="second-session")

        self.assertEqual(self.start_json()["holder"], {"session": "lane-b", "cwd": str(self.repo)})

    def test_a_fresh_start_names_no_holder_when_the_own_session_also_wrote_the_dirty_file(self):
        (self.repo / "theirs.py").write_text("# an edit both sessions made\n")
        self.register_live_session("other-session", self.repo, wrote=("theirs.py",))
        self.register_live_session("test-session", self.repo, name="lane-own", wrote=())
        self.write_own_coder_transcript("test-session", ["theirs.py"])

        done = self.phase_start()

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIsNone(self.start_json()["holder"])

    def test_a_kept_record_holder_ignores_a_dirty_file_whose_bytes_changed_since_the_record(self):
        (self.repo / "theirs.py").write_text("# another session's edit\n")
        self.phase_start()
        (self.repo / "theirs.py").write_text("# rewritten after the record\n")
        self.register_live_session("other-session", self.repo, wrote=("theirs.py",))

        self.phase_start_with(session_id="second-session")

        self.assertIsNone(self.start_json()["holder"])

    def test_a_kept_record_holder_covers_a_file_first_dirty_at_the_second_start(self):
        (self.repo / "earlier.py").write_text("# the first phase\n")
        self.phase_start()
        self.assertIsNone(self.start_json()["holder"])
        (self.repo / "later.py").write_text("# another session's edit, first seen now\n")
        self.register_live_session("other-session", self.repo, wrote=("later.py",))

        self.phase_start_with(session_id="second-session")

        record = self.start_json()
        self.assertIn("later.py", record["dirty"])
        self.assertEqual(record["holder"], {"session": "lane-b", "cwd": str(self.repo)})

    def test_resume_looks_for_a_holder_over_the_holdable_files(self):
        self.phase_start()
        (self.repo / "later.py").write_text("# another session's edit, first seen at the resume\n")
        self.register_live_session("other-session", self.repo, wrote=("later.py",))

        done = self.phase_start_with("--resume", session_id="resumed-session")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.start_json()["holder"], {"session": "lane-b", "cwd": str(self.repo)})

    def test_resume_finds_a_write_made_before_a_commit_that_moved_head_past_the_recorded_head(self):
        self.phase_start()
        (self.repo / "later.py").write_text("# another session's edit\n")
        self.register_live_session("other-session", self.repo, wrote=("later.py",), timestamp="2028-01-01T00:00:00Z")
        later_commit = {**os.environ, "GIT_COMMITTER_DATE": "2030-01-01T00:00:00Z"}
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                        "--allow-empty", "-m", "moved head"], check=True, env=later_commit)

        done = self.phase_start_with("--resume", session_id="resumed-session")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.start_json()["holder"], {"session": "lane-b", "cwd": str(self.repo)})

    def test_resume_adds_its_session_id_to_the_kept_record(self):
        self.phase_start()

        done = self.phase_start_with("--resume", session_id="resumed-session")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.start_json()["sessions"], ["test-session", "resumed-session"])

    def test_resume_after_a_commit_folds_in_a_file_dirtied_since_the_record_like_a_same_head_start(self):
        self.phase_start()
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "the phase, committed by the user")
        (self.repo / "dirtied_since.py").write_text("# another session's edit\n")

        done = self.phase_start_with("--resume")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("dirtied_since.py", self.start_json()["dirty"])

    def test_an_unset_session_id_records_no_holder_and_no_session_and_says_so(self):
        self.register_live_session("other-session", self.repo)
        environment = {key: value for key, value in ENV.items() if key != "CLAUDE_CODE_SESSION_ID"}
        environment.update(HOME=str(self.home), CLAUDE_CONFIG_DIR=str(self.config_dir))

        done = subprocess.run([sys.executable, str(PHASE_START)], cwd=self.repo, capture_output=True, text=True,
                              check=False, env=environment)

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("phase_start: CLAUDE_CODE_SESSION_ID is not set, so no holder or session is recorded",
                      done.stderr.splitlines())
        record = self.start_json()
        self.assertIsNone(record["holder"])
        self.assertEqual(record["sessions"], [])

    def test_a_record_written_before_holder_sessions_and_started_at_reads_with_defaults(self):
        self.phase_start()
        (self.repo / ".git/code-phase/start.json").write_text(json.dumps({"head": "abc", "dirty": {}}))

        record = self.load_phase_start_module().read_start_record(self.repo)

        self.assertEqual(record, {"head": "abc", "dirty": {}, "holder": None, "sessions": [], "started_at": None,
                                  "own": []})

    def test_a_record_with_a_key_of_the_wrong_type_raises_naming_the_expected_shape(self):
        self.phase_start()
        record_file = self.repo / ".git/code-phase/start.json"
        record_file.write_text(json.dumps({"head": "abc", "dirty": {}, "sessions": "x"}))
        module = self.load_phase_start_module()

        with self.assertRaises(module.StartRecordError) as raised:
            module.read_start_record(self.repo)

        self.assertIn(str(record_file), str(raised.exception))
        self.assertIn('"sessions": [<session id>]', str(raised.exception))

    def test_a_holder_or_started_at_of_the_wrong_type_raises_naming_the_file(self):
        self.phase_start()
        record_file = self.repo / ".git/code-phase/start.json"
        module = self.load_phase_start_module()
        cases = {"holder": {"holder": "x"}, "started_at": {"started_at": "now"}}
        for key, bad_field in cases.items():
            with self.subTest(key=key):
                record_file.write_text(json.dumps({"head": "abc", "dirty": {}, **bad_field}))

                with self.assertRaises(module.StartRecordError) as raised:
                    module.read_start_record(self.repo)

                self.assertIn(str(record_file), str(raised.exception))

    def test_the_last_phases_review_scope_is_moved_aside(self):
        self.phase_start()
        scope_file = self.repo / ".git/code-phase/review-scope.json"
        scope_file.write_text('{"held_changed": ["old.py"]}')

        self.phase_start()

        self.assertFalse(scope_file.exists())
        self.assertEqual((self.repo / ".git/code-phase/review-scope.prev.json").read_text(),
                         '{"held_changed": ["old.py"]}')

    def test_a_recorded_dirty_file_deleted_after_the_start_is_held_as_changed(self):
        (self.repo / "theirs.py").write_text("# another session's edit\n")
        self.register_live_session("other-session", self.repo)
        base = self.phase_start().stdout.strip()
        (self.repo / "theirs.py").unlink()

        done = self.review_prompt(base)

        self.assertEqual(done.returncode, 0, done.stderr)
        header = done.stdout.partition("\n\n")[0].splitlines()
        holders = held_by_rows(header)
        self.assertEqual(holders[0]["claim"], f"dirty at the run start, changed since; session in {self.repo}")
        self.assertTrue(any(line.startswith("tool fault: ") and "theirs.py" in line for line in header))

    def test_a_file_recorded_as_deleted_and_still_gone_is_held_as_unchanged(self):
        (self.repo / "theirs.py").unlink()
        self.register_live_session("other-session", self.repo)
        base = self.phase_start().stdout.strip()

        done = self.review_prompt(base)

        self.assertEqual(done.returncode, 0, done.stderr)
        header = done.stdout.partition("\n\n")[0].splitlines()
        holders = held_by_rows(header)
        self.assertEqual(holders[0]["claim"], f"dirty at the run start, unchanged now; session in {self.repo}")
        self.assertFalse(any(line.startswith("tool fault: ") for line in header))

    def test_a_dirty_file_with_no_other_live_session_in_the_repo_is_the_runs_own_and_is_reviewed(self):
        (self.repo / "theirs.py").write_text("# an edit nobody else holds\n")
        base = self.phase_start().stdout.strip()
        self.register_live_session("test-session", self.repo)
        self.register_live_session("elsewhere-session", self.repo.parent)

        done = self.review_prompt(base)

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("held files:", done.stdout)
        self.assertNotIn("held-by:", done.stdout)

    def test_resume_records_the_head_and_tree_and_a_plain_start_removes_the_record(self):
        self.phase_start()
        resume_file = self.repo / ".git/code-phase/resume.json"

        done = self.phase_start_with("--resume")

        self.assertEqual(done.returncode, 0, done.stderr)
        record = json.loads(resume_file.read_text())
        self.assertEqual(record["head"], git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual(record["repo"], str(self.repo))
        self.assertTrue(record["tree"])
        self.assertFalse(record["denied"])

        self.phase_start()

        self.assertFalse(resume_file.exists())

    def test_resume_with_no_start_record_still_records_the_resume(self):
        done = self.phase_start_with("--resume")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.repo / ".git/code-phase/resume.json").is_file())

    def test_a_git_fault_while_recording_the_resume_exits_naming_what_was_written_and_the_rerun(self):
        module = self.load_phase_start_module()
        fault = module.script_utils.GitCallError("could not fingerprint the tree")
        environment = {"HOME": str(self.home), "CLAUDE_CONFIG_DIR": str(self.config_dir),
                       "CLAUDE_CODE_SESSION_ID": "test-session"}
        printed = io.StringIO()
        stale_resume = self.repo / ".git/code-phase/resume.json"
        stale_resume.parent.mkdir(exist_ok=True)
        stale_resume.write_text('{"stale": true}')

        with (mock.patch.dict(os.environ, environment), mock.patch.object(sys, "argv", ["phase_start.py", "--resume"]),
              mock.patch.object(module.resume_review_gate, "record_resume", side_effect=fault),
              mock.patch.object(pathlib.Path, "cwd", return_value=self.repo), contextlib.redirect_stdout(printed),
              self.assertRaises(SystemExit) as raised):
            module.main()

        message = str(raised.exception.code)
        self.assertIn("start record was written", message)
        self.assertIn("resume.json", message)
        self.assertIn("could not fingerprint the tree", message)
        self.assertIn("older one was removed", message)
        self.assertIn("re-run `phase_start.py --resume`", message)
        self.assertEqual(printed.getvalue(), "")
        self.assertTrue((self.repo / ".git/code-phase/start.json").is_file())
        self.assertFalse((self.repo / ".git/code-phase/resume.json").exists())

    def unrelated_commit(self):
        """A commit on an orphan branch: neither an ancestor nor a descendant of the recorded head."""
        git(self.repo, "checkout", "-q", "--orphan", "other")
        (self.repo / "other.py").write_text("# unrelated\n")
        git(self.repo, "add", "other.py")
        git(self.repo, "commit", "-q", "-m", "unrelated")
        return git(self.repo, "rev-parse", "HEAD")

    def test_a_base_unrelated_to_the_recorded_head_stops_the_review_start_naming_the_flag(self):
        recorded = self.phase_start().stdout.strip()
        unrelated = self.unrelated_commit()

        done = self.review_prompt(unrelated)

        self.assertNotEqual(done.returncode, 0)
        self.assertIn(f"--base {recorded}", done.stderr)
        self.assertIn("ancestor", done.stderr)

    def test_a_base_that_is_an_ancestor_of_the_recorded_head_is_accepted(self):
        merge_base = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "phase one")
        self.phase_start()

        done = self.review_prompt(merge_base)

        self.assertEqual(done.returncode, 0, done.stderr)

    def test_a_resume_base_the_recorded_head_is_an_ancestor_of_is_accepted(self):
        recorded = self.phase_start().stdout.strip()
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "the phase, committed by the user")

        done = self.review_prompt(git(self.repo, "rev-parse", "HEAD"))

        self.assertEqual(recorded, git(self.repo, "rev-parse", "HEAD~"))
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_a_descendant_base_that_is_not_head_is_refused(self):
        self.phase_start()
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "first commit after the start")
        descendant = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "second commit after the start")

        done = self.review_prompt(descendant)

        self.assertNotEqual(done.returncode, 0)
        self.assertIn("phase_start.py did not run", done.stderr)

    def test_resume_after_the_phase_was_committed_prints_the_head_the_run_started_from(self):
        started_from = self.phase_start().stdout.strip()
        (self.repo / "mine.py").write_text("# the phase's change\n")
        git(self.repo, "commit", "-q", "-am", "the phase, committed by the user")

        done = self.phase_start_with("--resume")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), started_from)
        self.assertEqual(json.loads((self.repo / ".git/code-phase/start.json").read_text())["head"], started_from)

    def write_plan(self, first_line, second_mark=" "):
        """Stage a plan file whose first status line is `first_line` and whose second phase is marked `second_mark`."""
        plan_file = self.repo / "docs/plans/x/plan.md"
        plan_file.parent.mkdir(parents=True, exist_ok=True)
        plan_file.write_text(f"## Phase Status\n\n{first_line}\n- [{second_mark}] Phase 2: second (risk: low)\n\n"
                             "## Phase 1: first\n")
        git(self.repo, "add", "docs")

    def commit_plan(self, first_mark, message, second_mark=" "):
        """Commit a plan file with its phases marked `first_mark` and `second_mark` ("x" ticks one)."""
        self.write_plan(f"- [{first_mark}] Phase 1: first (risk: low)", second_mark)
        git(self.repo, "commit", "-q", "-m", message)

    def test_resume_after_a_commit_that_ticked_a_phase_starts_a_new_record_at_head(self):
        self.commit_plan(" ", "the plan")
        self.phase_start()
        self.commit_plan("x", "phase 1, committed and ticked")

        done = self.phase_start_with("--resume")

        head = git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), head)
        self.assertEqual(self.start_json()["head"], head)
        self.assertIn("phase 1 of docs/plans/x/plan.md was ticked since the start record; starting a new record at "
                      "HEAD", done.stderr)

    def test_resume_after_a_commit_that_ticked_no_phase_keeps_the_recorded_head(self):
        self.commit_plan(" ", "the plan")
        started_from = self.phase_start().stdout.strip()
        (self.repo / "mine.py").write_text("# the phase's change\n")
        git(self.repo, "commit", "-q", "-am", "a commit that ticks nothing")

        done = self.phase_start_with("--resume")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), started_from)

    def test_resume_after_a_commit_that_adds_a_ticked_plan_starts_a_new_record_at_head(self):
        self.phase_start()
        self.commit_plan("x", "a plan that is already ticked")

        done = self.phase_start_with("--resume")

        head = git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(done.stdout.strip(), head)
        self.assertEqual(self.start_json()["head"], head)
        self.assertIn("phase 1 of docs/plans/x/plan.md was ticked", done.stderr)

    def test_a_phase_ticked_at_the_kept_head_is_no_new_tick_when_the_folded_base_lacks_the_tick(self):
        self.commit_plan(" ", "the plan")
        folded_base = git(self.repo, "rev-parse", "HEAD")
        self.commit_plan("x", "phase 1, ticked before the kept head")
        kept_head = git(self.repo, "rev-parse", "HEAD")
        (self.repo / "mine.py").write_text("# a later change\n")
        git(self.repo, "commit", "-q", "-am", "a commit that ticks nothing")
        module = self.load_phase_start_module()

        with mock.patch.object(module, "own_tick_base", return_value=folded_base):
            ticked = module.ticked_since(self.repo, kept_head)

        self.assertIsNone(ticked)

    def test_a_bad_status_line_only_at_the_kept_head_gives_none_and_is_named(self):
        self.commit_plan(" ", "the plan")
        folded_base = git(self.repo, "rev-parse", "HEAD")
        self.write_plan("- [x] no phase number here")
        git(self.repo, "commit", "-q", "-m", "a bad status line")
        kept_head = git(self.repo, "rev-parse", "HEAD")
        self.commit_plan("x", "the bad line is gone and phase 1 is ticked")
        module = self.load_phase_start_module()

        stderr = io.StringIO()
        with mock.patch.object(module, "own_tick_base", return_value=folded_base), \
                contextlib.redirect_stderr(stderr):
            ticked = module.ticked_since(self.repo, kept_head)

        self.assertIsNone(ticked)
        self.assertIn("docs/plans/x/plan.md:3", stderr.getvalue())

    def kept_head_before_a_merge_that_conflicts_on_the_plan(self, kept_first_line, after_kept_second_mark,
                                                            resolved_first_line):
        """Commits a plan, a side branch that edits its first status line and a main branch that edits the same
        line (the commit returned as the kept head), then a commit that sets the second phase's mark and a merge of
        the side branch whose plan conflict is resolved to `resolved_first_line` with that mark."""
        main_branch = git(self.repo, "rev-parse", "--abbrev-ref", "HEAD")
        self.write_plan("- [ ] Phase 1: first (risk: low)")
        git(self.repo, "commit", "-q", "-m", "the plan")
        git(self.repo, "checkout", "-q", "-b", "side")
        self.write_plan("- [ ] Phase 1: first renamed (risk: low)")
        git(self.repo, "commit", "-q", "-m", "the side edit")
        git(self.repo, "checkout", "-q", main_branch)
        self.write_plan(kept_first_line)
        git(self.repo, "commit", "-q", "-m", "the kept head")
        kept_head = git(self.repo, "rev-parse", "HEAD")
        self.write_plan(kept_first_line, after_kept_second_mark)
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "after the kept head")
        merged = subprocess.run(["git", "-C", str(self.repo), "merge", "--no-ff", "--no-commit", "side"],
                                capture_output=True, text=True, check=False)
        self.assertEqual(merged.returncode, 1, merged.stdout + merged.stderr)
        self.write_plan(resolved_first_line, after_kept_second_mark)
        git(self.repo, "commit", "-q", "-m", "merge side")
        return kept_head

    def test_a_tick_made_before_the_kept_head_is_no_new_tick_after_a_merge_that_conflicts_on_the_plan(self):
        kept_head = self.kept_head_before_a_merge_that_conflicts_on_the_plan(
            "- [x] Phase 1: first (risk: low)", " ", "- [x] Phase 1: first renamed (risk: low)")
        module = self.load_phase_start_module()
        folded_base = module.own_tick_base(self.repo, kept_head)

        done_in_base, _ = module.done_phase_numbers(self.repo, folded_base, "docs/plans/x/plan.md")
        ticked = module.ticked_since(self.repo, kept_head)

        self.assertEqual(done_in_base, set(), "the fold must take the merged-in parent's unticked plan")
        self.assertIsNone(ticked)

    def test_a_tick_made_after_the_kept_head_is_found_after_a_merge_that_conflicts_on_the_plan(self):
        kept_head = self.kept_head_before_a_merge_that_conflicts_on_the_plan(
            "- [ ] Phase 1: first main (risk: low)", "x", "- [ ] Phase 1: first renamed (risk: low)")
        module = self.load_phase_start_module()

        ticked = module.ticked_since(self.repo, kept_head)

        self.assertEqual(ticked, ("docs/plans/x/plan.md", "2"))

    def test_resume_after_a_commit_that_ticks_phase_2_with_phase_1_already_done_starts_a_new_record_at_head(self):
        self.commit_plan("x", "the plan, phase 1 already ticked")
        self.phase_start()
        self.commit_plan("x", "phase 2, committed and ticked", second_mark="x")

        done = self.phase_start_with("--resume")

        head = git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.start_json()["head"], head)
        self.assertIn("phase 2 of docs/plans/x/plan.md was ticked", done.stderr)

    def test_resume_after_a_markdown_edit_that_ticks_nothing_keeps_the_recorded_head(self):
        self.commit_plan("x", "the plan, phase 1 already ticked")
        started_from = self.phase_start().stdout.strip()
        (self.repo / "README.md").write_text("a readme\n")
        plan_file = self.repo / "docs/plans/x/plan.md"
        plan_file.write_text(plan_file.read_text() + "\nA note added to the plan.\n")
        git(self.repo, "add", "README.md", "docs")
        git(self.repo, "commit", "-q", "-m", "markdown edits that tick nothing")

        done = self.phase_start_with("--resume")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), started_from)
        self.assertEqual(self.start_json()["head"], started_from)
        self.assertNotIn("was ticked", done.stderr)

    def test_resume_after_a_merge_that_brings_in_a_ticked_plan_keeps_the_recorded_head(self):
        started_from = self.phase_start().stdout.strip()
        git(self.repo, "checkout", "-q", "-b", "side")
        self.commit_plan("x", "another plan, ticked, on a side branch")
        git(self.repo, "checkout", "-q", "-")
        (self.repo / "mine.py").write_text("# the phase's change\n")
        git(self.repo, "commit", "-q", "-am", "a commit that ticks nothing")
        git(self.repo, "merge", "-q", "--no-ff", "-m", "merge the side branch", "side")

        done = self.phase_start_with("--resume")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), started_from)
        self.assertEqual(self.start_json()["head"], started_from)
        self.assertNotIn("was ticked", done.stderr)

    def test_resume_keeps_the_record_and_names_a_phase_status_line_that_does_not_parse(self):
        started_from = self.phase_start().stdout.strip()
        plan_file = self.repo / "docs/plans/x/plan.md"
        plan_file.parent.mkdir(parents=True)
        plan_file.write_text("## Phase Status\n\n- [x] Phase 1: first (risk: low)\n- [x] no phase number here\n")
        git(self.repo, "add", "docs")
        git(self.repo, "commit", "-q", "-m", "a plan with a bad status line")

        done = self.phase_start_with("--resume")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), started_from)
        self.assertEqual(self.start_json()["head"], started_from)
        self.assertIn("docs/plans/x/plan.md:4", done.stderr)
        self.assertIn("Rewrite it as `- [ ] Phase <id>: <title>`", done.stderr)
        self.assertNotIn("was ticked", done.stderr)

    def test_resume_names_a_bad_phase_status_line_once_when_the_plan_is_a_changed_status_file(self):
        plan_file = self.repo / "docs/plans/x/plan.md"
        plan_file.parent.mkdir(parents=True)
        plan_file.write_text("## Phase Status\n\n- [ ] Phase 1: first (risk: low)\n- [x] no phase number here\n")
        git(self.repo, "add", "docs")
        git(self.repo, "commit", "-q", "-m", "a plan with a bad status line")
        started_from = self.phase_start().stdout.strip()
        plan_file.write_text(plan_file.read_text() + "- [x] Phase 2: second (risk: low)\n")
        git(self.repo, "commit", "-q", "-am", "a new ticked line after the bad one")

        done = self.phase_start_with("--resume")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.start_json()["head"], started_from)
        self.assertEqual(done.stderr.count("docs/plans/x/plan.md:4"), 1, done.stderr)

    def other_repo_with_recorded_stop(self):
        """A second repo whose run folder holds this session's recorded stop; the home is a temp folder."""
        other = self.repo.parent / "other"
        other.mkdir()
        git(other, "init", "-q")
        (other / ".git/code-phase").mkdir()
        (other / ".git/code-phase/stop.md").write_text("Stopped.\n\nTo go on: /code resume <your feedback>\n")
        env = {**ENV, "HOME": str(self.home)}
        subprocess.run([sys.executable, str(PHASE_START.parent / "code_relay.py")], cwd=other, capture_output=True,
                       text=True, check=True, env=env)
        return other, env

    def resume_in_repo(self, env):
        return subprocess.run([sys.executable, str(PHASE_START), "--resume"], cwd=self.repo, capture_output=True,
                              text=True, check=False, env=env)

    def test_resume_in_a_repo_with_no_stop_while_the_session_stopped_in_another_names_both(self):
        other, env = self.other_repo_with_recorded_stop()

        done = self.resume_in_repo(env)

        self.assertNotEqual(done.returncode, 0)
        self.assertIn(str(self.repo / ".git/code-phase"), done.stderr)
        self.assertIn(str(other / ".git/code-phase"), done.stderr)
        self.assertIn(f"To go on: /code resume {other} <your feedback>", done.stderr)

    def test_a_finished_stop_in_another_run_folder_is_refused_with_the_bare_resume_line(self):
        other, env = self.other_repo_with_recorded_stop()
        (other / ".git/code-phase/stop.md").write_text("Run finished.")
        (other / ".git/code-phase/relayed").unlink()
        subprocess.run([sys.executable, str(PHASE_START.parent / "code_relay.py")], cwd=other, capture_output=True,
                       text=True, check=True, env=env)

        done = self.resume_in_repo(env)

        self.assertNotEqual(done.returncode, 0)
        self.assertIn(f"/code resume {other}", done.stderr)

    def test_a_refused_resume_leaves_the_run_folder_untouched(self):
        _, env = self.other_repo_with_recorded_stop()
        run_folder = self.repo / ".git/code-phase"
        run_folder.mkdir()
        (run_folder / "handoff.txt").write_text("a handoff\n")

        done = self.resume_in_repo(env)

        self.assertNotEqual(done.returncode, 0)
        self.assertFalse((run_folder / "start.json").exists())
        self.assertFalse((run_folder / "stop.prev.md").exists())
        self.assertTrue((run_folder / "handoff.txt").is_file())
        self.assertFalse((run_folder / "handoff.prev.txt").exists())

    def test_resume_in_a_repo_whose_own_newer_stop_was_moved_aside_goes_on(self):
        _, env = self.other_repo_with_recorded_stop()
        run_folder = self.repo / ".git/code-phase"
        run_folder.mkdir()
        (run_folder / "stop.prev.md").write_text("Stopped.\n\nTo go on: /code resume <your feedback>\n")

        done = self.resume_in_repo(env)

        self.assertEqual(done.returncode, 0, done.stderr)

    def test_resume_with_a_stop_prev_older_than_the_recorded_stop_is_refused(self):
        _, env = self.other_repo_with_recorded_stop()
        run_folder = self.repo / ".git/code-phase"
        run_folder.mkdir()
        old_stop = run_folder / "stop.prev.md"
        old_stop.write_text("Stopped.\n\nTo go on: /code resume <your feedback>\n")
        os.utime(old_stop, (1.0, 1.0))

        done = self.resume_in_repo(env)

        self.assertNotEqual(done.returncode, 0)
        self.assertIn("this session's last stop is in", done.stderr)

    def test_resume_with_the_recorded_stop_in_this_run_folder_and_no_stop_files_goes_on(self):
        run_folder = self.repo / ".git/code-phase"
        run_folder.mkdir()
        spellings = {"plain": run_folder, "symlinked": self.repo.parent / "link"}
        spellings["symlinked"].symlink_to(self.repo, target_is_directory=True)
        spellings["symlinked"] = spellings["symlinked"] / ".git/code-phase"
        for name, recorded_folder in spellings.items():
            with self.subTest(name):
                record_dir = self.home / ".claude/code-stop-sessions"
                record_dir.mkdir(parents=True, exist_ok=True)
                (record_dir / "test-session.json").write_text(json.dumps(
                    {"runFolder": str(recorded_folder), "repoTop": str(self.repo), "goOn": "", "time": 1.0}))

                done = self.resume_in_repo({**ENV, "HOME": str(self.home)})

                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertNotIn("code_stop_record: ignoring", done.stderr)

    def test_resume_in_a_repo_with_its_own_stop_goes_on_whatever_the_session_recorded(self):
        _, env = self.other_repo_with_recorded_stop()
        run_folder = self.repo / ".git/code-phase"
        run_folder.mkdir()
        (run_folder / "stop.md").write_text("Stopped.\n\nTo go on: /code resume <your feedback>\n")

        done = self.resume_in_repo(env)

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((run_folder / "stop.prev.md").is_file())

    def test_resume_with_no_session_id_or_no_record_goes_on(self):
        _, env = self.other_repo_with_recorded_stop()
        no_session = {key: value for key, value in env.items() if key != "CLAUDE_CODE_SESSION_ID"}
        no_record = {**env, "CLAUDE_CODE_SESSION_ID": "never-relayed"}
        for name, case_env in {"no session id": no_session, "no record": no_record}.items():
            with self.subTest(name):
                done = self.resume_in_repo(case_env)

                self.assertEqual(done.returncode, 0, done.stderr)

    def test_resume_with_no_record_prints_head_and_says_so(self):
        done = self.phase_start_with("--resume")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), git(self.repo, "rev-parse", "HEAD"))
        self.assertIn("no start record", done.stderr)

    def test_resume_with_a_record_head_that_is_not_an_ancestor_prints_head_and_says_so(self):
        self.phase_start()
        self.unrelated_commit()

        done = self.phase_start_with("--resume")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), git(self.repo, "rev-parse", "HEAD"))
        self.assertIn("not an ancestor of HEAD", done.stderr)

    def test_no_record_holds_no_file_and_says_so(self):
        (self.repo / "theirs.py").write_text("# another session's edit\n")

        done = self.review_prompt("HEAD")

        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("held files:", done.stdout)
        self.assertIn("no phase start record", done.stderr)


if __name__ == "__main__":
    unittest.main()

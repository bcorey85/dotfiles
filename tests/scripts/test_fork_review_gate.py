"""Tests for the /code fork review check that turn_end_gate.py runs on SubagentStop: a fork that dispatched a coder
for a phase and ran no review of it is sent back once.

The hook payloads here are SYNTHETIC: no SubagentStop event has been captured, so the field names come from the
SubagentHandback event and the plan, not from a real stop."""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import fork_transcript as ft
import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import fork_review

GATE = toolkit_paths.GATES_DIR / "turn_end_gate.py"
AGENT_ID = "af3a946da2498ee41"
GIT_IDENTITY = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
}


class ForkReviewGateTests(unittest.TestCase):
    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.root = pathlib.Path(temp_directory.name)
        self.transcript = self.root / f"agent-{AGENT_ID}.jsonl"
        fork_review.HOOK_FORK_READS.clear()
        self.addCleanup(fork_review.HOOK_FORK_READS.clear)

    def write_records(self, *records, torn_tail=""):
        self.transcript.write_text(ft.jsonl_text(records, torn_tail))

    def run_gate(self, gate=GATE, **overrides):
        hook = {
            "hook_event_name": "SubagentStop",
            "agent_type": "code-fork",
            "agent_id": AGENT_ID,
            "agent_transcript_path": str(self.transcript),
            "session_id": "s1",
            "cwd": str(self.root),
            "stop_hook_active": False,
            "last_assistant_message": "Done.",
        }
        hook.update(overrides)
        hook = {name: value for name, value in hook.items() if value is not None}
        env = {name: value for name, value in os.environ.items() if name != "CLAUDE_SKIP_HOOKS"}
        return subprocess.run(
            [sys.executable, "-B", str(gate)],
            input=json.dumps(hook),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def assert_sent_back(self, done):
        self.assertEqual(0, done.returncode, done.stderr)
        decision = json.loads(done.stdout)
        self.assertEqual("block", decision["decision"])
        self.assertIn(fork_review.REASON, decision["reason"])
        for phrase in ft.REASON_PHRASES:
            self.assertIn(phrase, decision["reason"])

    def assert_passes(self, done):
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual("", done.stdout)

    def test_incident_fork_with_a_coder_and_no_review_is_sent_back(self):
        self.transcript.write_text(ft.FIXTURE.read_text())

        self.assert_sent_back(self.run_gate())

    def test_fork_that_ran_review_start_then_wait_review_passes(self):
        self.write_records(
            ft.skill_record(),
            ft.coder_record(),
            ft.bash_record(ft.REVIEW_START_COMMAND),
            ft.bash_record(ft.WAIT_REVIEW_COMMAND),
            ft.text_record(),
        )

        self.assert_passes(self.run_gate())

    def test_fork_that_started_its_review_through_the_wait_script_passes(self):
        start = "python3 ~/.claude/scripts/code/code_wait.py review /repo -- --harness claude --base abc123"
        self.write_records(ft.skill_record(), ft.coder_record(), ft.bash_record(start), ft.text_record())

        self.assert_passes(self.run_gate())

    def test_review_start_and_wait_in_one_call_passes(self):
        both = f"{ft.REVIEW_START_COMMAND} && {ft.WAIT_REVIEW_COMMAND}"
        self.write_records(ft.skill_record(), ft.coder_record(), ft.bash_record(both), ft.text_record())

        self.assert_passes(self.run_gate())

    def code_phase_records(self, after_coder_output):
        command = "python3 ~/.claude/scripts/code/code_phase.py"
        return [
            ft.bash_record(f"{command} start /repo/plan.md 1"),
            ft.coder_record(),
            *ft.bash_records(f"{command} after-coder {AGENT_ID}", after_coder_output),
        ]

    def test_an_after_coder_call_that_started_the_review_passes(self):
        output = f"The report.\n{fork_review.REVIEW_RUNS_LINE}\nTICKED: Phase 1"
        self.write_records(ft.skill_record(), *self.code_phase_records(output), ft.text_record())

        self.assert_passes(self.run_gate())

    def test_a_stored_after_coder_result_is_read_from_its_file(self):
        stored = self.root / "stored.txt"
        stored.write_text(f"The long report.\n{fork_review.REVIEW_RUNS_LINE}\nTICKED: Phase 1")
        records = self.code_phase_records("<persisted-output>\nThe long")
        records[-1]["toolUseResult"] = {"persistedOutputPath": str(stored)}
        self.write_records(ft.skill_record(), *records, ft.text_record())

        self.assert_passes(self.run_gate())

    def test_a_backgrounded_after_coder_call_is_read_from_its_notified_output(self):
        output_file = self.root / "task.output"
        output_file.write_text(f"{fork_review.REVIEW_RUNS_LINE}\nTICKED: Phase 1")
        records = self.code_phase_records("Command was moved to the background (ID: b1) after running for 180s.")
        records[-1]["toolUseResult"] = {"backgroundTaskId": "b1"}
        prompt = (
            "<task-notification>\n<task-id>b1</task-id>\n<tool-use-id>toolu_1</tool-use-id>\n"
            f"<output-file>{output_file}</output-file>\n<status>completed</status>\n</task-notification>"
        )
        notification = {"type": "attachment", "attachment": {"type": "queued_command", "prompt": prompt}}
        self.write_records(ft.skill_record(), *records, notification, ft.text_record())

        self.assert_passes(self.run_gate())

    def test_an_after_coder_call_that_failed_the_coder_gate_is_sent_back(self):
        output = "NEXT: SendMessage the coder the gate output above."
        self.write_records(ft.skill_record(), *self.code_phase_records(output), ft.text_record())

        self.assert_sent_back(self.run_gate())

    def test_a_second_phase_started_by_code_phase_with_no_review_is_sent_back(self):
        reviewed_phase = self.code_phase_records(fork_review.REVIEW_RUNS_LINE)
        second_phase = self.code_phase_records("Still working.")[:2]
        self.write_records(ft.skill_record(), *reviewed_phase, *second_phase, ft.text_record())

        self.assert_sent_back(self.run_gate())

    def test_review_before_the_coder_dispatch_is_sent_back(self):
        self.write_records(
            ft.skill_record(),
            ft.bash_record(ft.REVIEW_START_COMMAND),
            ft.bash_record(ft.WAIT_REVIEW_COMMAND),
            ft.coder_record(),
            ft.text_record(),
        )

        self.assert_sent_back(self.run_gate())

    def test_stop_md_written_after_the_coder_passes(self):
        self.write_records(ft.skill_record(), ft.coder_record(), *ft.stop_write_records(), ft.text_record())

        self.assert_passes(self.run_gate())

    def test_stale_stop_md_before_the_coder_is_sent_back(self):
        self.write_records(ft.skill_record(), *ft.stop_write_records(), ft.coder_record(), ft.text_record())

        self.assert_sent_back(self.run_gate())

    def test_stale_run_folder_with_review_out_and_stop_md_is_sent_back(self):
        run_folder = self.root / ".git" / "code-phase"
        run_folder.mkdir(parents=True)
        (run_folder / "review.out").write_text("converged")
        (run_folder / "stop.md").write_text("an earlier run stopped")
        self.write_records(ft.skill_record(), ft.coder_record(), ft.text_record())

        self.assert_sent_back(self.run_gate())

    def test_multi_phase_second_phase_coded_without_review_is_sent_back(self):
        self.write_records(
            ft.skill_record(),
            ft.bash_record(ft.PHASE_START_NEW_RUN_COMMAND),
            ft.coder_record(),
            ft.bash_record(ft.REVIEW_START_COMMAND),
            ft.bash_record(ft.WAIT_REVIEW_COMMAND),
            ft.bash_record(ft.PHASE_START_COMMAND),
            ft.coder_record(),
            ft.text_record(),
        )

        self.assert_sent_back(self.run_gate())

    def test_api_request_blob_repeating_review_calls_is_no_review(self):
        review_start = ft.bash_record(ft.REVIEW_START_COMMAND)
        review_wait = ft.bash_record(ft.WAIT_REVIEW_COMMAND)
        blob_copies = [{**record, "type": "api-request-blob"} for record in (review_start, review_wait)]
        self.write_records(
            ft.skill_record(),
            ft.bash_record(ft.PHASE_START_NEW_RUN_COMMAND),
            ft.coder_record(),
            review_start,
            review_wait,
            ft.bash_record(ft.PHASE_START_COMMAND),
            ft.coder_record(),
            *blob_copies,
            ft.text_record(),
        )

        self.assert_sent_back(self.run_gate())

    def test_multi_phase_every_phase_reviewed_passes(self):
        self.write_records(
            ft.skill_record(),
            ft.bash_record(ft.PHASE_START_NEW_RUN_COMMAND),
            ft.coder_record(),
            ft.bash_record(ft.REVIEW_START_COMMAND),
            ft.bash_record(ft.WAIT_REVIEW_COMMAND),
            ft.bash_record(ft.PHASE_START_COMMAND),
            ft.coder_record(),
            ft.bash_record(ft.REVIEW_START_COMMAND),
            ft.bash_record(ft.WAIT_REVIEW_COMMAND),
            ft.text_record(),
        )

        self.assert_passes(self.run_gate())

    def test_a_write_to_a_look_alike_stop_file_is_no_stop(self):
        for name in ("review-stop.md", "stop.md.bak"):
            file_path = f"/tmp/repo/.git/code-phase/{name}"
            with self.subTest(name=name):
                self.write_records(
                    ft.skill_record(), ft.coder_record(), ft.stop_write_record(file_path), ft.text_record()
                )

                self.assert_sent_back(self.run_gate())

    def test_mid_phase_phase_start_call_leaves_the_coded_phase_unreviewed(self):
        self.write_records(
            ft.skill_record(), ft.coder_record(), ft.bash_record(ft.PHASE_START_COMMAND), ft.text_record()
        )

        self.assert_sent_back(self.run_gate())

    def test_a_phase_start_call_that_cannot_be_read_as_bash_is_sent_back(self):
        self.write_records(
            ft.skill_record(),
            ft.coder_record(),
            ft.bash_record(ft.REVIEW_START_COMMAND),
            ft.bash_record(ft.WAIT_REVIEW_COMMAND),
            ft.bash_record(ft.PHASE_START_COMMAND + " --phase plan.md 2; ls *(.)"),
            ft.text_record(),
        )

        self.assert_sent_back(self.run_gate())

    def test_mid_phase_phase_start_call_before_the_review_passes(self):
        self.write_records(
            ft.skill_record(),
            ft.coder_record(),
            ft.bash_record(ft.PHASE_START_COMMAND),
            ft.bash_record(ft.REVIEW_START_COMMAND),
            ft.bash_record(ft.WAIT_REVIEW_COMMAND),
            ft.text_record(),
        )

        self.assert_passes(self.run_gate())

    def test_resumed_fork_with_a_tick_coder_before_its_first_phase_start_passes(self):
        self.write_records(
            ft.skill_record(),
            ft.coder_record(),
            ft.bash_record(ft.PHASE_START_COMMAND),
            ft.coder_record(),
            ft.bash_record(ft.REVIEW_START_COMMAND),
            ft.bash_record(ft.WAIT_REVIEW_COMMAND),
            ft.text_record(),
        )

        self.assert_passes(self.run_gate())

    def test_an_agent_call_with_no_subagent_type_is_no_coder(self):
        agent_call = ft.tool_record("Agent", {"prompt": "look around"})
        self.write_records(ft.skill_record(), agent_call, ft.text_record())

        done = self.run_gate()

        self.assert_passes(done)
        self.assertEqual("", done.stderr, "the gate crashed and failed open")

    def test_an_agent_call_with_a_non_string_subagent_type_is_no_coder(self):
        agent_call = ft.tool_record("Agent", {"subagent_type": 3, "prompt": "x"})
        self.write_records(ft.skill_record(), agent_call, ft.text_record())

        done = self.run_gate()

        self.assert_passes(done)
        self.assertEqual("", done.stderr, "the gate crashed and failed open")

    def test_two_coders_before_the_review_start_and_wait_pass(self):
        self.write_records(
            ft.skill_record(),
            ft.coder_record(),
            ft.coder_record(),
            ft.bash_record(ft.REVIEW_START_COMMAND),
            ft.bash_record(ft.WAIT_REVIEW_COMMAND),
            ft.text_record(),
        )

        self.assert_passes(self.run_gate())

    def test_tick_coder_after_the_review_passes(self):
        self.write_records(
            ft.skill_record(),
            ft.coder_record(),
            ft.bash_record(ft.REVIEW_START_COMMAND),
            ft.bash_record(ft.WAIT_REVIEW_COMMAND),
            ft.coder_record(),
            ft.text_record(),
        )

        self.assert_passes(self.run_gate())

    def test_an_explore_agent_dispatch_is_no_coder(self):
        self.write_records(ft.skill_record(), ft.coder_record("Explore"), ft.text_record())

        self.assert_passes(self.run_gate())

    def test_a_deep_coder_dispatch_with_no_review_is_sent_back(self):
        self.write_records(ft.skill_record(), ft.coder_record("coder-deep"), ft.text_record())

        self.assert_sent_back(self.run_gate())

    def test_fork_with_no_coder_dispatch_passes(self):
        self.write_records(ft.skill_record(), ft.bash_record("git status"), ft.text_record())

        self.assert_passes(self.run_gate())

    def test_review_and_fix_forks_pass(self):
        for skill in ("review", "fix"):
            with self.subTest(skill=skill):
                self.write_records(ft.skill_record(skill), ft.coder_record(), ft.text_record())

                self.assert_passes(self.run_gate())

    def test_other_agent_type_passes(self):
        self.transcript.write_text(ft.FIXTURE.read_text())

        self.assert_passes(self.run_gate(agent_type="coder"))

    def test_agent_type_read_from_meta_when_the_event_lacks_it(self):
        self.transcript.write_text(ft.FIXTURE.read_text())
        (self.root / f"agent-{AGENT_ID}.meta.json").write_text(json.dumps({"agentType": "code-fork"}))

        self.assert_sent_back(self.run_gate(agent_type=None))

    def test_transcript_path_derived_from_the_session_transcript_and_agent_id(self):
        session_transcript = self.root / "session.jsonl"
        derived = self.root / "session" / "subagents" / f"agent-{AGENT_ID}.jsonl"
        derived.parent.mkdir(parents=True)
        derived.write_text(ft.FIXTURE.read_text())

        done = self.run_gate(agent_transcript_path=None, transcript_path=str(session_transcript))

        self.assert_sent_back(done)

    def test_event_naming_no_transcript_passes(self):
        self.transcript.write_text(ft.FIXTURE.read_text())

        self.assert_passes(self.run_gate(agent_transcript_path=None))

    def test_second_stop_passes(self):
        self.transcript.write_text(ft.FIXTURE.read_text())

        self.assert_passes(self.run_gate(stop_hook_active=True))

    def test_main_session_stop_never_runs_the_fork_check(self):
        self.transcript.write_text(ft.FIXTURE.read_text())

        self.assert_passes(self.run_gate(hook_event_name="Stop"))

    def test_missing_transcript_passes(self):
        self.assert_passes(self.run_gate())

    @unittest.skipIf(os.geteuid() == 0, "root reads a file with no permissions")
    def test_an_unreadable_transcript_passes_with_a_stderr_line(self):
        self.transcript.write_text(ft.FIXTURE.read_text())
        self.transcript.chmod(0)

        done = self.run_gate()

        self.assert_passes(done)
        self.assertIn(f"fork-review: cannot read {self.transcript}", done.stderr)

    def test_a_fork_with_no_review_and_a_ticked_close_pass_gets_both_reasons(self):
        plan = self.root / "spec.md"
        plan.write_text(
            "# Plan\n\n## Phase Status\n\n- [x] Phase 1: Close pass (risk: high)\n\n"
            "## Phase 1: Close pass\n\n### Success Criteria\n\n- [x] done\n"
        )
        tick = ft.tool_record(
            "Edit",
            {
                "file_path": str(plan),
                "old_string": "- [ ] Phase 1: Close pass",
                "new_string": "- [x] Phase 1: Close pass",
            },
        )
        self.transcript.write_text(ft.FIXTURE.read_text())
        coder = self.root / "agent-c1.jsonl"
        coder.write_text(ft.jsonl_text([tick]))
        coder.with_suffix(".meta.json").write_text(json.dumps({"agentType": "coder", "parentAgentId": AGENT_ID}))

        done = self.run_gate()

        decision = json.loads(done.stdout)
        self.assertIn(fork_review.REASON, decision["reason"])
        self.assertIn(f"ticked the close pass of {plan}", decision["reason"])

    def test_a_crash_in_the_close_pass_check_still_sends_the_review_reason(self):
        scripts = self.root / "scripts"
        shutil.copytree(GATE.parent.parent, scripts, ignore=shutil.ignore_patterns("__pycache__"))
        copied_gate = scripts / "gates" / "turn_end_gate.py"
        (scripts / "lib" / "fork_close_pass.py").write_text(
            "def close_pass_reason(hook):\n    raise RuntimeError('boom')\n"
        )
        self.transcript.write_text(ft.FIXTURE.read_text())

        done = self.run_gate(gate=copied_gate)

        self.assertEqual(0, done.returncode, done.stderr)
        decision = json.loads(done.stdout)
        self.assertEqual("block", decision["decision"])
        self.assertIn("shows neither a finished review of it", decision["reason"])
        self.assertIn("turn-end-gate: fork_close_pass skipped", done.stderr)

    def test_torn_last_line_is_skipped(self):
        self.transcript.write_text(ft.FIXTURE.read_text() + '{"type": "assistant", "message": {"rol')

        self.assert_sent_back(self.run_gate())

    def test_a_stop_that_does_not_say_the_phase_stopped_is_sent_back(self):
        other_folder = str(self.root / "notes" / "stop.md")
        stops = {
            "phase-complete text": ft.stop_write_records(content="Phase 1 complete. Risk: low.\n\nTo go on: /code\n"),
            "no resume line": ft.stop_write_records(content="Stopped: the check failed.\n"),
            "rejected write": ft.stop_write_records(is_error=True),
            "outside a run folder": ft.stop_write_records(file_path=other_folder),
            "bash heredoc": [ft.bash_record(f"cat > {ft.STOP_FILE_PATH} <<'EOF'\n{ft.INCOMPLETE_STOP_TEXT}EOF")],
        }
        for label, records in stops.items():
            with self.subTest(label=label):
                self.write_records(ft.skill_record(), ft.coder_record(), *records, ft.text_record())

                self.assert_sent_back(self.run_gate())

    def git(self, *arguments):
        subprocess.run(
            ["git", "-C", str(self.repo), *arguments],
            check=True,
            capture_output=True,
            env={**os.environ, **GIT_IDENTITY},
        )

    def make_repo(self, phase_done):
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        mark = "x" if phase_done else " "
        self.plan = self.repo / "spec.md"
        self.plan.write_text(
            f"# Plan\n\n## Phase Status\n\n- [{mark}] Phase 1: Build (risk: low)\n\n"
            "## Phase 1: Build\n\n### Success Criteria\n\n- [ ] done\n"
        )
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        (self.repo / "app.py").write_text("print(1)\n")

    def planned_phase_records(self, tick_phase="1"):
        repo = str(self.repo)
        return [
            ft.tool_record(
                "Bash",
                {"command": f"python3 ~/.claude/scripts/code/phase_start.py --new-run --phase {self.plan} 1"},
                "toolu_start",
                repo,
            ),
            ft.coder_record(),
            ft.tool_record(
                "Bash",
                {"command": f"python3 ~/.claude/scripts/code/plan_edit.py tick {self.plan} {tick_phase}"},
                "toolu_tick",
                repo,
            ),
            ft.result_record("toolu_tick", "ticked"),
        ]

    def test_a_planned_phase_counts_as_reviewed_only_once_its_plan_marks_it_done(self):
        for phase_done, tick_phase, passes in ((True, "1", True), (False, "1", False), (True, "2", False)):
            with self.subTest(phase_done=phase_done, tick_phase=tick_phase):
                shutil.rmtree(self.root / "repo", ignore_errors=True)
                fork_review.HOOK_FORK_READS.clear()
                self.make_repo(phase_done)
                self.write_records(
                    ft.skill_record(),
                    *self.planned_phase_records(tick_phase),
                    *ft.stop_write_records(content="Phase 1 complete.\n\nTo go on: /code\n"),
                    ft.text_record(),
                )

                done = self.run_gate()

                if passes:
                    self.assert_passes(done)
                else:
                    self.assert_sent_back(done)

    def test_a_phase_that_changed_tests_needs_the_test_reviewer_report(self):
        launched = ft.result_record("toolu_review", "Async agent launched successfully. agentId: a1b2c3d4e5f6a7b8c")
        delivered = {
            "type": "attachment",
            "attachment": {
                "type": "queued_command",
                "prompt": '<agent-message from="a1b2c3d4e5f6a7b8c">\nNo findings.\n',
            },
        }
        notified = {
            "type": "attachment",
            "attachment": {
                "type": "queued_command",
                "prompt": (
                    "<task-notification><task-id>a1b2c3d4e5f6a7b8c</task-id><tool-use-id>toolu_review</tool-use-id>"
                    "<status>completed</status><result>No findings.</result></task-notification>"
                ),
            },
        }
        notice = (
            "<task-notification><task-id>{task}</task-id><tool-use-id>toolu_review</tool-use-id>"
            "<status>{status}</status>{result}</task-notification>"
        )

        def queued(text):
            return {"type": "attachment", "attachment": {"type": "queued_command", "prompt": text}}

        def waited(output):
            wait = "python3 ~/.claude/scripts/code/code_wait.py agent a1b2c3d4e5f6a7b8c"
            return [ft.tool_record("Bash", {"command": wait}, "toolu_wait"), ft.result_record("toolu_wait", output)]

        reports = {
            "no reviewer": ([], False),
            "background dispatch then a wait that printed its report": ([launched, *waited("No findings.")], True),
            "background dispatch then a wait that still works": (
                [launched, *waited("Still working. Run the same command again.")],
                False,
            ),
            "background dispatch then a notice matched by tool-use id only": (
                [
                    launched,
                    queued(notice.format(task="other", status="completed", result="<result>No findings.</result>")),
                ],
                True,
            ),
            "background dispatch then a notice of a dead agent": (
                [launched, queued(notice.format(task="a1b2c3d4e5f6a7b8c", status="killed", result=""))],
                False,
            ),
            "foreground report": ([ft.result_record("toolu_review", "No findings.")], True),
            "background dispatch with no report": ([launched], False),
            "background dispatch then its report": ([launched, delivered], True),
            "background dispatch then its task notification": ([launched, notified], True),
        }
        for label, (results, passes) in reports.items():
            with self.subTest(label=label):
                shutil.rmtree(self.root / "repo", ignore_errors=True)
                fork_review.HOOK_FORK_READS.clear()
                self.make_repo(phase_done=True)
                (self.repo / "tests").mkdir()
                (self.repo / "tests" / "test_app.py").write_text("def test_app():\n    pass\n")
                start, coder, *tick = self.planned_phase_records()
                review = []
                if label != "no reviewer":
                    review = [
                        ft.tool_record("Agent", {"subagent_type": "test-reviewer", "prompt": "review"}, "toolu_review"),
                        *results,
                    ]
                self.write_records(ft.skill_record(), start, coder, *review, *tick, ft.text_record())

                done = self.run_gate()

                if passes:
                    self.assert_passes(done)
                else:
                    self.assert_sent_back(done)

    def test_a_refused_tick_leaves_its_phase_unreviewed_when_the_next_phase_starts(self):
        self.make_repo(phase_done=False)
        repo = str(self.repo)
        start = f"python3 ~/.claude/scripts/code/phase_start.py --phase {self.plan} 2"
        refused = "Exit code 1\nPhase 1 lacks current review credit"
        self.write_records(
            ft.skill_record(),
            *self.planned_phase_records()[:-1],
            ft.result_record("toolu_tick", refused, True),
            ft.tool_record("Bash", {"command": start}, "toolu_next", repo),
            ft.text_record(),
        )

        self.assert_sent_back(self.run_gate())

    def test_a_planless_phase_needs_a_targeted_check_of_the_final_tree(self):
        self.make_repo(phase_done=False)
        repo = str(self.repo)
        check = (
            f"python3 {toolkit_paths.REVIEW_DIR / 'full_check.py'} {repo} --log {self.root / 'check.log'} "
            "--targeted --base HEAD"
        )
        change_file = "python3 ~/.claude/scripts/code/phase_change_file.py"
        records = [
            ft.tool_record(
                "Bash", {"command": "python3 ~/.claude/scripts/code/phase_start.py --new-run"}, "toolu_start", repo
            ),
            ft.coder_record(),
            ft.tool_record("Bash", {"command": check}, "toolu_check", repo),
            ft.result_record("toolu_check", "passed"),
            ft.tool_record("Bash", {"command": change_file}, "toolu_change", repo),
            ft.result_record("toolu_change", "no change-file check in this repo"),
        ]
        self.write_records(ft.skill_record(), *records, ft.text_record())

        self.assert_sent_back(self.run_gate())

        fork_review.HOOK_FORK_READS.clear()
        ran = subprocess.run(
            [sys.executable, "-B", *check.split()[1:]], capture_output=True, text=True, check=False, cwd=repo
        )
        self.assertEqual(0, ran.returncode, ran.stdout + ran.stderr)

        self.assert_passes(self.run_gate())

        fork_review.HOOK_FORK_READS.clear()
        failed = [*records]
        failed[3] = ft.result_record("toolu_check", "failed", True)
        self.write_records(ft.skill_record(), *failed, ft.text_record())

        self.assert_sent_back(self.run_gate())

    def test_a_change_note_filed_after_the_targeted_check_still_passes_a_planless_phase(self):
        self.make_repo(phase_done=False)
        repo = str(self.repo)
        check = (
            f"python3 {toolkit_paths.REVIEW_DIR / 'full_check.py'} {repo} --log {self.root / 'check.log'} "
            "--targeted --base HEAD"
        )
        subprocess.run([sys.executable, "-B", *check.split()[1:]], capture_output=True, text=True, check=True, cwd=repo)
        records = [
            ft.tool_record(
                "Bash", {"command": "python3 ~/.claude/scripts/code/phase_start.py --new-run"}, "toolu_start", repo
            ),
            ft.coder_record(),
            ft.tool_record("Bash", {"command": check}, "toolu_check", repo),
            ft.result_record("toolu_check", "passed"),
            ft.tool_record(
                "Bash", {"command": "python3 ~/.claude/scripts/code/phase_change_file.py"}, "toolu_change", repo
            ),
            ft.result_record("toolu_change", "filed a change note"),
        ]
        self.write_records(ft.skill_record(), *records, ft.text_record())
        notes = self.repo / "docs" / "changes" / "notes"
        notes.mkdir(parents=True)
        (notes / "2026-12-12-a-change.md").write_text("---\ntitle: a change\n---\n")

        self.assert_passes(self.run_gate())

        fork_review.HOOK_FORK_READS.clear()
        (self.repo / "app.py").write_text("print(2)\n")

        self.assert_sent_back(self.run_gate())

    def in_process_hook(self):
        return {"agent_type": "code-fork", "agent_id": AGENT_ID, "agent_transcript_path": str(self.transcript)}

    def test_the_fork_is_read_once_for_every_call_with_the_same_transcript(self):
        self.transcript.write_text(ft.FIXTURE.read_text())
        hook = self.in_process_hook()

        with mock.patch.object(fork_review, "read_fork_review", wraps=fork_review.read_fork_review) as reader:
            first = fork_review.read_hook_fork(hook)
            second = fork_review.read_hook_fork(hook)
            reason = fork_review.missing_review_reason(hook)

        self.assertEqual(1, reader.call_count)
        self.assertIs(first.review, second.review)
        self.assertEqual(str(self.transcript), first.transcript_path)
        self.assertTrue(reason.startswith(fork_review.REASON), reason)

    def test_a_failed_read_is_kept_and_raised_on_each_call(self):
        self.transcript.write_text(ft.FIXTURE.read_text())
        hook = self.in_process_hook()

        with mock.patch.object(fork_review, "read_fork_review", side_effect=OSError("denied")) as reader:
            for _call in range(2):
                with self.assertRaises(OSError):
                    fork_review.read_hook_fork(hook)
            self.assertIsNone(fork_review.missing_review_reason(hook))

        self.assertEqual(1, reader.call_count)


if __name__ == "__main__":
    unittest.main()

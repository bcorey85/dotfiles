"""Tests for lib/fork_close_pass.py through its two callers: gates/turn_end_gate.py (SubagentStop) and
code/coder_gate.py hook (PreToolUse SubagentHandback). A /code fork whose coder ticked a close pass is sent back when
the fork never called /close-branch, or when a counted criteria box is open.

The hook payloads are SYNTHETIC: no SubagentStop event has been captured. The transcripts copy the shapes of three
real resumes: the fork's own transcript has no Skill call, and the tick is a coder's Edit that turns a plan's
`- [ ]` close-pass status line into `- [x]`, in a transcript whose meta file names the fork in `parentAgentId`."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import fork_transcript as ft
import toolkit_paths

STOP_GATE = toolkit_paths.GATES_DIR / "turn_end_gate.py"
HANDBACK_GATE = toolkit_paths.CODE_DIR / "coder_gate.py"
FORK_ID = "a2e579eef90fbd9e9"
CODER_ID = "afd373a9dd6032df5"
OTHER_FORK_ID = "a0000000000000000"

PLAN_TEMPLATE = """# Plan

## Phase Status

- [x] Phase 1: Build (risk: low)
- [{status}] Phase 2: {title} (risk: high)

## Phase 1: Build

### Success Criteria

- [ ] a box of another phase

## Phase 2: {title}

### Success Criteria

#### Automated Verification:

{boxes}
- [ ] N/A: nothing else to run

#### Manual Verification:

- [ ] look at the result
"""
TICKED_BOXES = "- [x] `pytest` passes\n- [X] `lint` passes"
OPEN_BOXES = "- [x] `pytest` passes\n- [ ] `lint` passes\n  - [ ] a nested box"
CLOSE_PASS_TITLE = "Close pass"


def edit_record(plan_path, old_text, new_text):
    return ft.tool_record("Edit", {"file_path": str(plan_path), "old_string": old_text, "new_string": new_text})


def tick_edit(plan_path, number="2", title=CLOSE_PASS_TITLE):
    return edit_record(plan_path, f"- [ ] Phase {number}: {title}", f"- [x] Phase {number}: {title}")


def close_branch_record(skill="close-branch"):
    return ft.tool_record("Skill", {"skill": skill})


class ForkClosePassTests(unittest.TestCase):
    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.root = pathlib.Path(temp_directory.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.subagents = self.root / "subagents"
        self.subagents.mkdir()
        self.plan = self.root / "docs" / "plans" / "p" / "spec.md"
        self.plan.parent.mkdir(parents=True)
        self.stop_gate = STOP_GATE
        self.handback_gate = HANDBACK_GATE
        self.env = {
            **{name: value for name, value in os.environ.items() if name != "CLAUDE_SKIP_HOOKS"},
            "HOME": str(self.home),
            "CLAUDE_TOOLKIT_TELEMETRY": "0",
        }

    def write_plan(self, status="x", boxes=TICKED_BOXES, title=CLOSE_PASS_TITLE):
        self.plan.write_text(PLAN_TEMPLATE.format(status=status, boxes=boxes, title=title))

    def write_agent(self, agent_id, records, meta):
        (self.subagents / f"agent-{agent_id}.jsonl").write_text(ft.jsonl_text(records))
        (self.subagents / f"agent-{agent_id}.meta.json").write_text(json.dumps(meta))

    def write_fork(self, *calls, first_record=None):
        records = [first_record or ft.skill_record(), *calls, ft.text_record()]
        self.write_agent(FORK_ID, records, {"agentType": "code-fork"})

    def write_coder(self, *records, parent=FORK_ID, agent_id=CODER_ID):
        self.write_agent(agent_id, list(records), {"agentType": "coder", "parentAgentId": parent})

    @property
    def fork_transcript(self):
        return self.subagents / f"agent-{FORK_ID}.jsonl"

    def hook(self, **overrides):
        event = {
            "agent_type": "code-fork",
            "agent_id": FORK_ID,
            "agent_transcript_path": str(self.fork_transcript),
            "session_id": "s1",
            "cwd": str(self.root),
        }
        event.update(overrides)
        return event

    def run_gate(self, script, args, event):
        return subprocess.run(
            [sys.executable, "-B", str(script), *args],
            input=json.dumps(event),
            env=self.env,
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )

    def at_stop(self, **overrides):
        event = {
            "hook_event_name": "SubagentStop",
            "stop_hook_active": False,
            "last_assistant_message": "Done.",
            **self.hook(**overrides),
        }
        done = self.run_gate(self.stop_gate, [], event)
        self.assertEqual(0, done.returncode, done.stderr)
        if not done.stdout:
            return None, done.stderr
        decision = json.loads(done.stdout)
        self.assertEqual("block", decision["decision"])
        return decision["reason"], done.stderr

    def at_handback(self, **overrides):
        event = {
            "hook_event_name": "PreToolUse",
            "tool_name": "SubagentHandback",
            "tool_input": {"message": "done"},
            **self.hook(**overrides),
        }
        done = self.run_gate(self.handback_gate, ["hook"], event)
        self.assertEqual(0, done.returncode, done.stderr)
        if not done.stdout:
            return None, done.stderr
        output = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual("deny", output["permissionDecision"])
        return output["permissionDecisionReason"], done.stderr

    def assert_both_block(self, *phrases):
        for name, run in (("SubagentStop", self.at_stop), ("SubagentHandback", self.at_handback)):
            reason, _stderr = run()
            self.assertIsNotNone(reason, f"{name} passed")
            for phrase in phrases:
                self.assertIn(phrase, reason, name)

    def assert_both_pass(self):
        for name, run in (("SubagentStop", self.at_stop), ("SubagentHandback", self.at_handback)):
            reason, stderr = run()
            self.assertIsNone(reason, f"{name}: {reason}")
            self.assertEqual("", stderr, name)

    def assert_both_pass_naming_the_check(self):
        for name, run in (("SubagentStop", self.at_stop), ("SubagentHandback", self.at_handback)):
            reason, stderr = run()
            self.assertIsNone(reason, f"{name}: {reason}")
            self.assertIn("fork-close-pass", stderr, name)

    def test_a_ticked_close_pass_with_no_close_branch_call_is_sent_back_however_the_run_ends(self):
        self.write_plan()
        self.write_coder(tick_edit(self.plan))
        stop_by_bash = ft.bash_record(f"cat > {ft.STOP_FILE_PATH} <<'EOF'\nstopped\nEOF")
        endings = {"stop.md by Write": [ft.stop_write_record()], "stop.md by Bash": [stop_by_bash], "no stop.md": []}
        for label, calls in endings.items():
            with self.subTest(label):
                self.write_fork(*calls)
                self.assert_both_block(
                    str(self.plan),
                    "Phase 2",
                    "/close-branch to its end with the Skill tool",
                    "dispatch a coder to set `- [ ] Phase 2` back",
                )

    def test_a_close_pass_the_fork_ticked_itself_with_no_close_branch_call_is_sent_back(self):
        self.write_plan()
        tick = ft.tool_record(
            "Bash", {"command": f"python3 ~/.claude/scripts/code/plan_edit.py tick {self.plan} 2"}, cwd=str(self.root)
        )
        self.write_fork(tick, ft.result_record("toolu_1", "ticked Phase 2"))
        self.assert_both_block(str(self.plan), "Phase 2", "/close-branch to its end with the Skill tool")

    def test_a_close_pass_the_fork_ticked_by_its_task_folder_with_no_close_branch_call_is_sent_back(self):
        self.write_plan()
        command = f"python3 ~/.claude/scripts/code/plan_edit.py tick {self.plan.parent} 2"
        tick = ft.tool_record("Bash", {"command": command}, cwd=str(self.root))
        self.write_fork(tick, ft.result_record("toolu_1", "ticked Phase 2"))
        self.assert_both_block(str(self.plan.parent), "Phase 2", "/close-branch to its end with the Skill tool")

    def test_an_event_with_no_agent_id_reads_the_fork_id_from_the_transcript_name(self):
        self.write_plan()
        self.write_coder(tick_edit(self.plan))
        self.write_fork()
        for name, run in (("SubagentStop", self.at_stop), ("SubagentHandback", self.at_handback)):
            reason, _stderr = run(agent_id=None)
            self.assertIsNotNone(reason, f"{name} passed")
            self.assertIn("/close-branch", reason, name)

    def test_a_close_branch_skill_call_and_ticked_boxes_pass(self):
        self.write_plan()
        self.write_coder(tick_edit(self.plan))
        for skill in ("close-branch", "claude:close-branch"):
            with self.subTest(skill):
                self.write_fork(close_branch_record(skill))
                self.assert_both_pass()

    def test_a_phase_that_is_open_again_passes(self):
        self.write_plan(status=" ")
        self.write_coder(tick_edit(self.plan))
        self.write_fork()

        self.assert_both_pass()

    def test_a_tick_an_earlier_run_made_passes(self):
        self.write_plan()
        self.write_coder(tick_edit(self.plan), parent=OTHER_FORK_ID)
        self.write_fork()

        self.assert_both_pass()

    def test_an_edit_that_is_not_an_open_to_ticked_swap_of_one_phase_is_no_tick(self):
        self.write_plan()
        edits = {
            "phase was ticked already": ("- [x] Phase 2: Close pass", "- [x] Phase 2: Close pass (risk: low)"),
            "another phase opened, this one ticked": ("- [ ] Phase 1: Build", "- [x] Phase 2: Close pass"),
        }
        for label, (old_text, new_text) in edits.items():
            with self.subTest(label):
                self.write_coder(edit_record(self.plan, old_text, new_text))
                self.write_fork()
                self.assert_both_pass()

    def test_a_close_branch_call_of_a_coder_or_in_an_api_request_blob_is_not_the_forks_call(self):
        self.write_plan()
        self.write_coder(tick_edit(self.plan), close_branch_record())
        with self.subTest("in the coder transcript"):
            self.write_fork()
            self.assert_both_block("never ran /close-branch")

        with self.subTest("in an api-request-blob record of the fork"):
            blob_record = {**close_branch_record(), "type": "api-request-blob"}
            self.write_fork(blob_record)
            self.assert_both_block("never ran /close-branch")

    def test_a_stop_hook_that_is_already_active_is_not_sent_back_again(self):
        self.write_plan()
        self.write_coder(tick_edit(self.plan))
        self.write_fork()

        reason, _stderr = self.at_stop(stop_hook_active=True)

        self.assertIsNone(reason)

    def test_a_plan_with_no_close_pass_passes(self):
        self.write_plan(title="Build more")
        self.write_coder(tick_edit(self.plan, title="Build more"))
        self.write_fork()

        self.assert_both_pass()

    def test_a_tick_by_another_agent_type_or_in_a_bash_call_is_no_tick(self):
        self.write_plan()
        self.write_agent(CODER_ID, [tick_edit(self.plan)], {"agentType": "code-reviewer", "parentAgentId": FORK_ID})
        sed_tick = ft.bash_record(f"sed -i 's/- \\[ \\] Phase 2/- [x] Phase 2/' {self.plan}")
        self.write_coder(sed_tick, agent_id="a1111111111111111")
        self.write_fork()

        self.assert_both_pass()

    def test_a_ticked_phase_with_a_counted_box_open_is_sent_back_after_close_branch_ran(self):
        self.write_plan(boxes=OPEN_BOXES)
        self.write_coder(tick_edit(self.plan))
        self.write_fork(close_branch_record())
        open_box_line = next(
            number for number, line in enumerate(self.plan.read_text().splitlines(), 1) if line == "- [ ] `lint` passes"
        )

        self.assert_both_block(
            f"{self.plan}:{open_box_line} `lint` passes",
            "writes that evidence under the box",
            "allowed in the coder call that answers",
            "sets `- [ ] Phase 2` back",
            "ticks a box only when its command or record passed on this tree",
            "With no such evidence for a box",
            "Never tick a box in order to pass",
        )
        for run in (self.at_stop, self.at_handback):
            reason, _stderr = run()
            self.assertNotIn("N/A", reason)
            self.assertNotIn("look at the result", reason)
            self.assertNotIn("nested box", reason)
            self.assertNotIn("another phase", reason)

    def test_open_boxes_are_read_through_the_shared_reader(self):
        sys.path.insert(0, str(toolkit_paths.LIB_DIR))
        import close_pass_boxes

        self.write_plan(boxes=OPEN_BOXES)
        plan_lines = self.plan.read_text().splitlines()
        entry = close_pass_boxes.close_pass_phases(plan_lines)[0]
        shared_boxes = close_pass_boxes.open_criteria_boxes(plan_lines, entry)
        self.write_coder(tick_edit(self.plan))
        self.write_fork(close_branch_record())

        reason, _stderr = self.at_stop()

        listed = [line.strip() for line in reason.splitlines() if line.startswith(f"  {self.plan}:")]
        self.assertEqual([f"{self.plan}:{number} {text}" for number, text in shared_boxes], listed)

    def test_both_fork_checks_share_one_read_of_the_fork(self):
        sys.path.insert(0, str(toolkit_paths.LIB_DIR))
        import fork_close_pass
        import fork_review
        import loop_transcript

        fork_review.HOOK_FORK_READS.clear()
        self.addCleanup(fork_review.HOOK_FORK_READS.clear)
        self.write_plan()
        self.write_coder(tick_edit(self.plan))
        self.write_fork()
        hook = self.hook()

        with (
            mock.patch.object(fork_review, "read_fork_review", wraps=fork_review.read_fork_review) as reader,
            mock.patch.object(loop_transcript, "own_tool_calls", wraps=loop_transcript.own_tool_calls) as calls,
        ):
            fork_review.missing_review_reason(hook)
            reason = fork_close_pass.close_pass_reason(hook)

        self.assertEqual(1, reader.call_count)
        self.assertNotIn(str(self.fork_transcript), [str(call.args[0]) for call in calls.call_args_list])
        self.assertIn("never ran /close-branch", reason)

    def test_an_unreadable_input_passes_with_a_line_naming_the_check(self):
        self.write_plan()
        self.write_coder(tick_edit(self.plan))
        self.write_fork()
        self.plan.unlink()
        with self.subTest("plan is gone"):
            self.assert_both_pass_naming_the_check()

        self.write_plan()
        self.plan.write_text(self.plan.read_text().replace("## Phase 2: Close pass", "## Phase 7: Stray"))
        with self.subTest("plan does not parse"):
            self.assert_both_pass_naming_the_check()

        self.write_plan()
        (self.subagents / f"agent-{CODER_ID}.jsonl").unlink()
        with self.subTest("coder transcript is missing"):
            self.assert_both_pass_naming_the_check()

        self.write_coder(tick_edit(self.plan))
        self.fork_transcript.unlink()
        with self.subTest("fork transcript is missing"):
            self.assert_both_pass_naming_the_check()

    @unittest.skipIf(os.geteuid() == 0, "root reads a file with no permissions")
    def test_a_file_with_no_permissions_passes_with_a_line_naming_the_check_and_the_file(self):
        coder_transcript = self.subagents / f"agent-{CODER_ID}.jsonl"
        unreadable = {"fork transcript": self.fork_transcript, "coder transcript": coder_transcript, "plan": self.plan}
        for label, unreadable_file in unreadable.items():
            with self.subTest(label):
                self.write_plan()
                self.write_coder(tick_edit(self.plan))
                self.write_fork()
                unreadable_file.chmod(0)
                for name, run in (("SubagentStop", self.at_stop), ("SubagentHandback", self.at_handback)):
                    reason, stderr = run()
                    self.assertIsNone(reason, name)
                    self.assertIn("fork-close-pass: skipped", stderr, name)
                    self.assertIn(str(unreadable_file), stderr, name)
                unreadable_file.chmod(0o644)

    @unittest.skipIf(os.geteuid() == 0, "root reads a file with no permissions")
    def test_a_bad_meta_file_passes_with_a_line_naming_the_check_and_the_file(self):
        meta_file = self.subagents / f"agent-{CODER_ID}.meta.json"

        def tear_meta_and_drop_transcript():
            (self.subagents / f"agent-{CODER_ID}.jsonl").unlink()
            meta_file.write_text('{"agentType": "coder", "paren')

        breakers = {
            "torn": lambda: meta_file.write_text('{"agentType": "coder", "paren'),
            "torn, no transcript": tear_meta_and_drop_transcript,
            "missing": meta_file.unlink,
            "unreadable": lambda: meta_file.chmod(0),
            "not an object": lambda: meta_file.write_text("[1]"),
        }
        for label, break_meta in breakers.items():
            with self.subTest(label):
                if meta_file.exists():
                    meta_file.chmod(0o644)
                self.write_plan()
                self.write_coder(tick_edit(self.plan))
                self.write_fork()
                break_meta()
                for name, run in (("SubagentStop", self.at_stop), ("SubagentHandback", self.at_handback)):
                    reason, stderr = run()
                    self.assertIsNone(reason, name)
                    self.assertIn(f"fork-close-pass: skipped {meta_file}", stderr, name)
                    self.assertEqual(1, stderr.count(f"skipped {meta_file}"), f"{name}: {stderr}")
                    self.assertNotIn("read_json_object", stderr, name)

    def test_one_coder_without_a_transcript_does_not_hide_the_tick_of_another(self):
        self.write_plan()
        self.write_coder(tick_edit(self.plan))
        self.write_coder(agent_id="a1111111111111111")
        (self.subagents / "agent-a1111111111111111.jsonl").unlink()
        self.write_fork()

        for name, run in (("SubagentStop", self.at_stop), ("SubagentHandback", self.at_handback)):
            reason, stderr = run()
            self.assertIsNotNone(reason, name)
            self.assertIn("/close-branch", reason, name)
            self.assertIn("fork-close-pass: skipped, cannot read", stderr, name)
            self.assertIn("agent-a1111111111111111.jsonl", stderr, name)

    def test_only_the_ticked_phase_with_open_boxes_is_named_when_two_close_passes_are_ticked(self):
        plan_text = """# Plan

## Phase Status

- [x] Phase 1: Close pass (risk: high)
- [x] Phase 2: Close pass again (risk: high)

## Phase 1: Close pass

### Success Criteria

- [ ] `lint` passes

## Phase 2: Close pass again

### Success Criteria

- [x] `pytest` passes
"""
        self.plan.write_text(plan_text)
        self.write_coder(tick_edit(self.plan, "1", "Close pass"), tick_edit(self.plan, "2", "Close pass again"))
        self.write_fork(close_branch_record())

        for name, run in (("SubagentStop", self.at_stop), ("SubagentHandback", self.at_handback)):
            reason, _stderr = run()
            self.assertIn("(Phase 1)", reason, name)
            self.assertNotIn("(Phase 2)", reason, name)

    def test_a_coder_handback_and_a_fork_of_another_skill_are_not_judged(self):
        self.write_plan()
        self.write_coder(tick_edit(self.plan))
        self.write_fork()
        coder_event = self.hook(
            agent_type="coder", agent_id=CODER_ID, agent_transcript_path=str(self.subagents / f"agent-{CODER_ID}.jsonl")
        )
        with self.subTest("coder"):
            self.assertIsNone(self.at_handback(**coder_event)[0])
            self.assertIsNone(self.at_stop(**coder_event)[0])

        for skill in ("review", "fix"):
            with self.subTest(f"{skill} fork"):
                self.write_fork(first_record=ft.skill_record(skill))
                self.assert_both_pass()

    def test_a_counted_box_the_shared_reader_returns_is_named_by_both_gates(self):
        scripts = self.root / "scripts"
        toolkit_paths.scripts_copy_with_sentinel_boxes(toolkit_paths.GATES_DIR.parent, scripts)
        self.stop_gate = scripts / "gates" / "turn_end_gate.py"
        self.handback_gate = scripts / "code" / "coder_gate.py"
        self.write_plan()
        self.write_coder(tick_edit(self.plan))
        self.write_fork(close_branch_record())

        for name, run in (("SubagentStop", self.at_stop), ("SubagentHandback", self.at_handback)):
            reason, _stderr = run()
            self.assertIn(f"{self.plan}:99 sentinel box", reason, name)


if __name__ == "__main__":
    unittest.main()

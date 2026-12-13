"""code_launch_gate.py, the PreToolUse hook on Skill that denies a second `code` launch on a plan a fork runs.

Set CODE_LAUNCH_GATE_SCRIPT to run against another copy. The hook runs by subprocess on the captured event."""

import copy
import datetime
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("CODE_LAUNCH_GATE_SCRIPT") or toolkit_paths.GATES_DIR / "code_launch_gate.py")
EVENT = json.loads((pathlib.Path(__file__).parent / "fixtures" / "hook_event_skill_code_launch.json").read_text())
SESSION_ID = "6184322c-7ca4-4ae5-bc36-c26524def76e"
FORK_ID = "a61e2c667f222252d"
SECOND_FORK_ID = "b72f3d778a0333363"
TAG = "[code-launch-gate] "


def stamp(seconds_ago):
    moment = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=seconds_ago)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def launch_record(call_id, args, cwd, skill="code"):
    block = {"type": "tool_use", "id": call_id, "name": "Skill", "input": {"skill": skill, "args": args}}
    return {
        "type": "assistant",
        "cwd": cwd,
        "timestamp": stamp(3000),
        "message": {"role": "assistant", "content": [block]},
    }


def result_record(call_id, agent_id, background=True):
    block = {"type": "tool_result", "tool_use_id": call_id, "content": "forked"}
    outcome = {"status": "forked", "agentId": agent_id}
    if background:
        outcome["background"] = True
    return {
        "type": "user",
        "timestamp": stamp(3000),
        "toolUseResult": outcome,
        "message": {"role": "user", "content": [block]},
    }


def fork_tool_use(seconds_ago=60):
    block = {"type": "tool_use", "id": "w1", "name": "Bash", "input": {}}
    return {
        "type": "assistant",
        "timestamp": stamp(seconds_ago),
        "message": {"role": "assistant", "content": [block], "stop_reason": "tool_use"},
    }


def fork_end_turn():
    block = {"type": "text", "text": "done"}
    return {
        "type": "assistant",
        "timestamp": stamp(30),
        "message": {"role": "assistant", "content": [block], "stop_reason": "end_turn"},
    }


class CodeLaunchGateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name)
        self.config = self.root / "config"
        (self.config / "sessions").mkdir(parents=True)
        self.project = self.config / "projects" / "-repo"
        self.project.mkdir(parents=True)
        self.plan = self.root / "plans" / "spec.md"
        self.plan.parent.mkdir()
        self.plan.write_text("plan")
        self.plan = self.plan.resolve()
        self.plan_text = str(self.plan)
        self.transcript = self.project / f"{SESSION_ID}.jsonl"
        now_ms = int(datetime.datetime.now(datetime.timezone.utc).timestamp() * 1000)
        self.register(started_at=now_ms - 3_600_000)
        self.write_main([launch_record("c1", self.plan_text, "/repo"), result_record("c1", FORK_ID)])
        self.write_fork(FORK_ID, [fork_tool_use()])

    def register(self, started_at):
        row = {"pid": os.getpid(), "sessionId": SESSION_ID, "name": "n"}
        if started_at is not None:
            row["startedAt"] = started_at
        (self.config / "sessions" / "1.json").write_text(json.dumps(row))

    def write_main(self, records, tail=""):
        self.transcript.write_text("".join(json.dumps(record) + "\n" for record in records) + tail)

    def fork_path(self, agent_id, session_id=SESSION_ID):
        folder = self.project / session_id / "subagents"
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"agent-{agent_id}.jsonl"

    def write_fork(self, agent_id, records, session_id=SESSION_ID):
        lines = "".join(json.dumps(record) + "\n" for record in records)
        self.fork_path(agent_id, session_id).write_text(lines)

    def run_hook(self, args=None, stdin=None, skip_hooks=False, **event_changes):
        event = copy.deepcopy(EVENT)
        event.update(session_id=SESSION_ID, transcript_path=str(self.transcript), cwd="/repo")
        event["tool_input"]["args"] = str(self.plan) if args is None else args
        event.update(event_changes)
        env = {key: value for key, value in os.environ.items() if key != "CLAUDE_SKIP_HOOKS"}
        env["CLAUDE_CONFIG_DIR"] = str(self.config)
        if skip_hooks:
            env["CLAUDE_SKIP_HOOKS"] = "1"
        text = json.dumps(event) if stdin is None else stdin
        return subprocess.run([sys.executable, str(SCRIPT)], input=text, capture_output=True, text=True, env=env)

    def assert_denies(self, finished, *words):
        self.assertEqual(finished.returncode, 0, finished.stderr)
        decision = json.loads(finished.stdout)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        reason = decision["permissionDecisionReason"]
        self.assertTrue(reason.startswith(TAG), reason)
        for word in words:
            self.assertIn(word, reason)
        return reason

    def assert_passes(self, finished):
        self.assertEqual(finished.stdout, "")
        self.assertEqual(finished.stderr, "")
        self.assertEqual(finished.returncode, 0)

    def assert_one_gate_line(self, finished):
        self.assertEqual(len(finished.stderr.splitlines()), 1, finished.stderr)
        self.assertTrue(finished.stderr.startswith("code_launch_gate: "), finished.stderr)

    def test_a_second_launch_on_the_plan_of_a_running_fork_is_denied(self):
        for label, args in (("fresh", str(self.plan)), ("resume", f"resume {self.plan} go on")):
            with self.subTest(label):
                reason = self.assert_denies(self.run_hook(args), FORK_ID, str(self.plan), "SendMessage", "TaskStop")
                if label == "fresh":
                    self.assertEqual(
                        reason,
                        TAG + f"code-fork {FORK_ID} from this session still runs on "
                        f"{self.plan}. Send it the ruling or feedback with SendMessage to that agent "
                        "id; do not start a second run. To replace it, SendMessage it `stop` and wait "
                        "for its stop, run python3 ~/.claude/scripts/code/fork_children.py "
                        "<its id> (it names live agents and stops its /code review loop), TaskStop "
                        "each agent it names (for a dispatch with no agent id yet, rerun it once it "
                        "names one), then TaskStop the code-fork, then start the run.",
                    )

    def test_a_relative_second_launch_is_read_from_the_events_cwd(self):
        relative = os.path.relpath(self.plan, self.root)
        root_text = str(self.root)
        finished = self.run_hook(relative, cwd=root_text)
        self.assert_denies(finished, FORK_ID)

    def test_a_second_launch_as_the_namespaced_skill_is_denied(self):
        finished = self.run_hook(tool_input={"skill": "claude:code", "args": self.plan_text})
        self.assert_denies(finished, FORK_ID)

    def test_a_fork_the_namespaced_skill_started_is_found(self):
        self.write_main(
            [launch_record("c1", self.plan_text, "/repo", skill="claude:code"), result_record("c1", FORK_ID)]
        )
        self.assert_denies(self.run_hook(), FORK_ID)

    def test_only_the_running_fork_is_named_after_a_relaunch(self):
        self.write_main(
            [
                launch_record("c1", self.plan_text, "/repo"),
                result_record("c1", FORK_ID),
                launch_record("c2", self.plan_text, "/repo"),
                result_record("c2", SECOND_FORK_ID),
            ]
        )
        self.write_fork(FORK_ID, [fork_tool_use(), fork_end_turn()])
        self.write_fork(SECOND_FORK_ID, [fork_tool_use()])
        reason = self.assert_denies(self.run_hook(), SECOND_FORK_ID)
        self.assertNotIn(FORK_ID, reason)

    def test_a_launch_after_the_fork_ends_passes(self):
        self.assert_denies(self.run_hook(), FORK_ID)
        self.write_fork(FORK_ID, [fork_tool_use(), fork_end_turn()])
        self.assert_passes(self.run_hook())

    def test_a_denied_launch_is_denied_again(self):
        self.assert_denies(self.run_hook(), FORK_ID)
        self.assert_denies(self.run_hook(), FORK_ID)

    def test_a_finished_fork_that_sendmessage_resumed_is_denied(self):
        woken = {
            "type": "user",
            "isMeta": True,
            "origin": {"kind": "coordinator"},
            "timestamp": stamp(40),
            "message": {"role": "user", "content": [{"type": "text", "text": "go on"}]},
        }
        self.write_fork(FORK_ID, [fork_end_turn(), woken, fork_tool_use(20)])
        notice_text = f"<task-notification><task-id>{FORK_ID}</task-id><status>completed</status></task-notification>"
        notice = {"type": "user", "timestamp": stamp(50), "message": {"role": "user", "content": notice_text}}
        self.write_main([launch_record("c1", self.plan_text, "/repo"), result_record("c1", FORK_ID), notice])
        (self.fork_path(FORK_ID).with_suffix(".meta.json")).write_text(json.dumps({"finished": True}))
        self.assert_denies(self.run_hook(), FORK_ID)

    def test_relative_and_absolute_spellings_of_one_plan_match(self):
        link = self.root / "link.md"
        link.symlink_to(self.plan)
        relative = os.path.relpath(self.plan, self.root)
        root_text = str(self.root)
        self.write_main([launch_record("c1", relative, root_text), result_record("c1", FORK_ID)])
        for label, args in (("absolute", str(self.plan)), ("symlink", str(link))):
            with self.subTest(label):
                reason = self.assert_denies(self.run_hook(args), FORK_ID, str(self.plan))
                self.assertNotIn(str(link), reason)

    def test_two_running_forks_of_the_plan_are_both_named(self):
        self.write_main(
            [
                launch_record("c1", self.plan_text, "/repo"),
                result_record("c1", FORK_ID),
                launch_record("c2", self.plan_text, "/repo"),
                result_record("c2", SECOND_FORK_ID),
            ]
        )
        self.write_fork(SECOND_FORK_ID, [fork_tool_use()])
        reason = self.assert_denies(self.run_hook(), f"{FORK_ID}, {SECOND_FORK_ID}")
        self.assertNotIn(f"fork_children.py {FORK_ID}", reason)
        self.assertIn("fork_children.py <its id>", reason)

    def test_a_launch_of_another_plan_passes(self):
        other_plan = str(self.root / "plans" / "other.md")
        self.assert_passes(self.run_hook(other_plan))

    def test_a_fork_of_another_session_is_no_match(self):
        other = "0000aaaa-0000-0000-0000-000000000000"
        self.fork_path(FORK_ID).unlink()
        self.write_fork(FORK_ID, [fork_tool_use()], session_id=other)
        self.assert_passes(self.run_hook())

    def test_free_text_that_names_the_plan_file_passes(self):
        with self.subTest("first launch"):
            self.write_main([launch_record("c1", f"fix {self.plan}", "/repo"), result_record("c1", FORK_ID)])
            self.assert_passes(self.run_hook())
        with self.subTest("second launch"):
            self.write_main([launch_record("c1", self.plan_text, "/repo"), result_record("c1", FORK_ID)])
            self.assert_passes(self.run_hook(f"please read {self.plan} first"))

    def test_a_non_string_skill_passes(self):
        finished = self.run_hook(tool_input={"skill": ["code"], "args": self.plan_text})
        self.assert_passes(finished)

    def test_a_launch_with_no_plan_path_passes(self):
        for label, args in (("no args", ""), ("pathless resume", "resume go on")):
            with self.subTest(label):
                self.assert_passes(self.run_hook(args))

    def test_a_pathless_resume_cannot_overlap_a_running_fork_in_its_checkout(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.plan.parent.rename(self.root / "renamed-plans")
        self.assert_denies(self.run_hook("resume go on", cwd=str(self.root)), FORK_ID)
        other = self.root / "other"
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        self.assert_passes(self.run_hook("resume go on", cwd=str(other)))
        self.write_fork(FORK_ID, [fork_tool_use(), fork_end_turn()])
        self.assert_passes(self.run_hook("resume go on", cwd=str(self.root)))

    def test_pathless_resume_respects_a_live_fork_on_a_legacy_linked_worktree_plan(self):
        main = self.root / "main"
        linked = self.root / "linked"
        subprocess.run(["git", "init", "-q", str(main)], check=True)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.com",
                "commit",
                "-qm",
                "base",
                "--allow-empty",
            ],
            cwd=main,
            check=True,
        )
        subprocess.run(["git", "worktree", "add", "-q", "--detach", str(linked)], cwd=main, check=True)
        git_dir = subprocess.check_output(["git", "rev-parse", "--absolute-git-dir"], cwd=linked, text=True)
        plan = pathlib.Path(git_dir.strip()) / "claude-plans" / "spec.md"
        plan.parent.mkdir()
        plan.write_text("plan")
        self.write_main([launch_record("c1", str(plan), str(linked)), result_record("c1", FORK_ID)])
        self.assert_denies(self.run_hook("resume go on", cwd=str(linked)), FORK_ID)

    def test_another_skill_or_a_subagents_call_passes(self):
        with self.subTest("review"):
            event_input = {"skill": "review", "args": str(self.plan)}
            self.assert_passes(self.run_hook(tool_input=event_input))
        with self.subTest("subagent"):
            self.assert_passes(self.run_hook(agent_id="abc"))

    def test_a_fork_another_skill_started_is_no_match(self):
        self.write_main([launch_record("c1", self.plan_text, "/repo", skill="review"), result_record("c1", FORK_ID)])
        self.assert_passes(self.run_hook())

    def test_a_launch_with_no_result_record_is_no_match(self):
        self.write_main([launch_record("c1", self.plan_text, "/repo"), launch_record("c2", self.plan_text, "/repo")])
        self.assert_passes(self.run_hook())

    def test_a_non_string_agent_id_is_no_match(self):
        self.write_main([launch_record("c1", self.plan_text, "/repo"), result_record("c1", 7)])
        self.write_fork(7, [fork_tool_use()])
        self.assert_passes(self.run_hook())

    def test_a_tool_other_than_skill_gives_no_decision(self):
        self.assert_passes(self.run_hook(tool_name="Bash"))

    def test_cheap_checks_run_before_the_transcript_is_read(self):
        self.transcript.unlink()
        cases = (
            ("another skill", {"tool_input": {"skill": "review", "args": str(self.plan)}}),
            ("another tool", {"tool_name": "Bash"}),
            ("a subagent call", {"agent_id": "abc"}),
            ("no plan path", {"tool_input": {"skill": "code", "args": "resume go on"}}),
        )
        for label, changes in cases:
            with self.subTest(label):
                self.assert_passes(self.run_hook(**changes))

    def test_a_crashed_fork_does_not_block(self):
        now_ms = int(datetime.datetime.now(datetime.timezone.utc).timestamp() * 1000)
        self.register(started_at=now_ms)
        self.write_fork(FORK_ID, [fork_tool_use(60)])
        self.assert_passes(self.run_hook())

    def test_a_foreground_code_run_is_no_match(self):
        self.write_main([launch_record("c1", self.plan_text, "/repo"), result_record("c1", FORK_ID, background=False)])
        self.assert_passes(self.run_hook())

    def test_a_session_with_no_readable_start_passes(self):
        (self.config / "sessions" / "1.json").unlink()
        with self.subTest("no row"):
            self.assert_passes(self.run_hook())
        self.register(started_at=None)
        with self.subTest("no startedAt"):
            self.assert_passes(self.run_hook())

    def test_a_torn_line_in_the_main_transcript_does_not_hide_the_fork(self):
        records = [launch_record("c1", str(self.plan), "/repo"), result_record("c1", FORK_ID)]
        self.write_main(records, tail='{"type": "assistant", "message": {"cont')
        self.assert_denies(self.run_hook(), FORK_ID)

    def test_repeat_lines_are_no_launches(self):
        records = [launch_record("c1", str(self.plan), "/repo"), result_record("c1", FORK_ID)]
        for record in records:
            record["type"] = "api-request-blob"
        self.write_main(records)
        self.assert_passes(self.run_hook())

    def test_skip_hooks_turns_the_gate_off(self):
        self.assert_passes(self.run_hook(skip_hooks=True))

    def test_an_unreadable_transcript_fails_open_and_names_the_gate(self):
        with self.subTest("main transcript missing"):
            self.transcript.unlink()
            finished = self.run_hook()
            self.assertEqual((finished.stdout, finished.returncode), ("", 0))
            self.assert_one_gate_line(finished)
        with self.subTest("directory at the fork transcript"):
            self.write_main([launch_record("c1", self.plan_text, "/repo"), result_record("c1", FORK_ID)])
            fork_file = self.fork_path(FORK_ID)
            fork_file.unlink()
            fork_file.mkdir()
            finished = self.run_hook()
            self.assertEqual((finished.stdout, finished.returncode), ("", 0))
            self.assert_one_gate_line(finished)

    def test_a_broken_event_fails_open_and_names_the_gate(self):
        finished = self.run_hook(stdin="not json")
        self.assertEqual((finished.stdout, finished.returncode), ("", 0))
        self.assert_one_gate_line(finished)


if __name__ == "__main__":
    unittest.main()

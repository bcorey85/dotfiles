"""Checks for the announced-step reason of turn_end_gate.py: a main-session turn that ends saying it will do, or is
doing, a step it has not started is sent back once."""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

SCRIPT = toolkit_paths.GATES_DIR / "turn_end_gate.py"
REASON_START = "Your message says you will do, or are doing, a step"


class AnnouncedStepTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def write_turn(self, *, launches=True, plain_agent_only=False):
        """A transcript: a turn start, then a background Bash and Agent launch with their results and no report yet."""

        def record(content):
            return {
                "type": "assistant",
                "message": {
                    "role": "assistant",
                    "content": [
                        {"type": "tool_use", "id": f"tu-{content[0]}", "name": content[0], "input": content[1]}
                    ],
                },
            }

        def result(name, text, **tool_use_result):
            return {
                "type": "user",
                "message": {
                    "role": "user",
                    "content": [{"type": "tool_result", "tool_use_id": f"tu-{name}", "content": text}],
                },
                "toolUseResult": tool_use_result,
            }

        agent_result = result("Agent", "Async agent launched successfully.\nagentId: a-label")
        records = [{"type": "user", "message": {"role": "user", "content": "<bash-input>ls</bash-input>"}}]
        if plain_agent_only:
            records += [record(("Agent", {"prompt": "label"})), agent_result]
        elif launches:
            records += [
                record(("Bash", {"command": "make test", "run_in_background": True})),
                result("Bash", "started", backgroundTaskId="bg-1"),
                record(("Agent", {"prompt": "label", "run_in_background": "true"})),
                agent_result,
            ]
        transcript = self.tmp / "turn.jsonl"
        transcript.write_text("".join(json.dumps(entry) + "\n" for entry in records))
        return transcript

    def run_gate(self, message, event="Stop", stop_hook_active=False, transcript_path=""):
        payload = {
            "hook_event_name": event,
            "cwd": str(self.tmp),
            "last_assistant_message": message,
            "stop_hook_active": stop_hook_active,
            "transcript_path": str(transcript_path),
        }
        environment = {key: value for key, value in os.environ.items() if key != "CLAUDE_SKIP_HOOKS"}
        finished = subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            cwd=str(self.tmp),
            env=environment,
        )
        self.assertEqual((finished.returncode, finished.stderr), (0, ""))
        return finished.stdout

    def assert_blocks(self, message, **options):
        output = self.run_gate(message, **options)
        self.assertTrue(output, f"expected a block for: {message}")
        decision = json.loads(output)
        self.assertEqual(decision["decision"], "block")
        self.assertIn(REASON_START, decision["reason"])

    def assert_passes(self, message, **options):
        self.assertEqual(self.run_gate(message, **options), "", f"expected a pass for: {message}")

    def test_future_step_with_nothing_started_blocks(self):
        self.assert_blocks("The scout scores 9/10. Next I'll look at the reviewer nits.")

    def test_present_claim_of_work_in_progress_blocks(self):
        self.assert_blocks("Next: I claimed the CLAUDE.md shrink item and I'm starting it now.")

    def test_starting_it_now_without_a_subject_blocks(self):
        self.assert_blocks("The queue item is claimed. Starting it now.")

    def test_step_that_waits_on_the_user_passes(self):
        self.assert_passes("Turn the gate off and I'll write the check and its test.")

    def test_conditional_step_passes(self):
        self.assert_passes("Once the pull is clean, I'll push the three commits.")

    def test_step_that_names_running_work_passes(self):
        self.assert_passes("The labeling agent is running in the background; I'll read its report when it lands.")

    def test_question_passes(self):
        self.assert_passes("I'll rename the module to scout_feeds?")

    def test_question_closed_by_markdown_or_punctuation_passes(self):
        self.assert_passes("**I'll rename the module to scout_feeds?**")
        self.assert_passes("I'll rename the module (is that fine?)")
        self.assert_passes('I\'ll rename the module, "scout_feeds?"')

    def test_past_tense_report_passes(self):
        self.assert_passes("I moved three sections out of CLAUDE.md and committed them as 8b97cc31.")

    def test_quoted_announcement_passes(self):
        self.assert_passes('The session ended on "Next I\'ll look at the reviewer nits." with nothing running.')

    def test_second_stop_in_a_row_passes(self):
        self.assert_passes("Next I'll look at the reviewer nits.", stop_hook_active=True)

    def test_a_promise_passes_while_background_work_is_open(self):
        for message in ("I'll fix the parser.", "On it now.", "Next queue item: a new agent is working on it."):
            with self.subTest(message=message):
                self.assert_passes(message, transcript_path=self.write_turn())

    def test_a_promise_passes_while_an_agent_call_with_no_background_key_is_open(self):
        transcript = self.write_turn(plain_agent_only=True)
        self.assert_passes("Next queue item: a new agent is working on it.", transcript_path=transcript)

    def test_on_it_now_in_a_turn_with_no_launch_blocks(self):
        self.assert_blocks("On it now.", transcript_path=self.write_turn(launches=False))

    def test_progress_line_in_a_turn_with_no_launch_blocks(self):
        self.assert_blocks("Starting it now.", transcript_path=self.write_turn(launches=False))

    def test_draft_blocks_with_first_person_promises_pass(self):
        messages = (
            "Here is the reply to send:\n```\nI am fixing the parser.\n```\nSend it as is.",
            "Here is the reply to send:\n~~~text\nI'll fix the parser.\n~~~\nSend it as is.",
            "Here is the reply to send:\n> I am fixing the parser.\n> I'll look at it today.\nSend it as is.",
            "Draft:\n````\nI am fixing the parser.\n```\nstill inside\n````\nDone.",
        )
        for message in messages:
            with self.subTest(message=message):
                self.assert_passes(message)

    def test_a_stray_opening_fence_does_not_hide_a_later_announcement(self):
        self.assert_blocks("Draft:\n```\nI am fixing the parser.\nThe fence never closes.")

    def test_fence_line_with_an_info_string_does_not_close_a_draft_block(self):
        self.assert_passes("Draft:\n```\nI'll x\n```python\nI am fixing the parser.\n```\nDone.")

    def test_promise_outside_a_draft_block_still_blocks(self):
        self.assert_blocks("Draft:\n```\nI am fixing the parser.\n```\nNext I'll look at the reviewer nits.")
        self.assert_blocks("Draft:\n> I am fixing the parser.\nNext I'll look at the reviewer nits.")

    def test_steps_gated_by_a_condition_or_running_work_pass_with_their_chained_steps(self):
        messages = (
            "Once agent-evals-74 confirms the merge, I'll repoint it. Then I'll push the branch.",
            "I'll repoint it once agent-evals-74 confirms.",
            "I'll run it after Nov 29.",
            "I'll merge when the lane reports.",
            "The suite is running in the background. Next I'll read its log.",
            "1. Once the lane merges, I will repoint it.\n2. Then I will push the branch.",
            "+ Once the lane merges, I will repoint it.\n+ Then I will push the branch.",
            "1) Once the lane merges, I will repoint it.\n2) Then I will push the branch.",
            "Once the lane merges, I'll repoint it. Then I'll push the branch. Next I'll tag it.",
            "- Once the lane merges, I will repoint it.\n- Then I will push the branch.",
            "Once the lane merges, I'll repoint it. After that I'll push the branch.",
            "Once the lane merges, I'll repoint it. Next step: I'll push the branch.",
        )
        for message in messages:
            with self.subTest(message=message):
                self.assert_passes(message)

    def test_ungated_and_own_step_ordering_promises_still_block(self):
        messages = (
            "I'll run the suite next.",
            "I'll work on it.",
            "I'll look at the diff.",
            "I'll fix that later.",
            "I'll check who holds them before starting any of them.",
            "- One merge line, which I'll write up at the end.",
            "The tree is clean. Then I'll push the branch.",
            "The tree is clean. Next I'll push the branch.",
            "I'll list the open items in my final report.",
            "I'll look at it later this week.",
            "I'll do it later as tests.",
            "I'll fix that later perhaps.",
            "If it fails we stop.\n\nNext steps: I'll run the suite.",
            "Once the lane merges, I'll repoint it. The tree is clean. Then I'll push the branch.",
            "I'll fix that later is fine.",
            "I'll redo it later its way.",
            "I'll fix it later afterwards.",
            "I'll fix it later towards the end.",
            "I'll fix it later yes.",
            "I'll fix it later thus.",
            "I'll fix that later across the board.",
            "I'll fix that later plus the docs.",
            "I'll fix that later access.",
            "I'll fix that later nonetheless.",
        )
        for message in messages:
            with self.subTest(message=message):
                self.assert_blocks(message)

    def test_a_negated_announcement_passes(self):
        for message in (
            "I'm starting no lane for it.",
            "I'll start nothing for it.",
            "I will do none of them.",
            "I'll not touch the branch.",
            "I'm going to do nothing.",
            "I will not act on any timer prompt.",
            "I'll not start the lane.",
            "I'll do nothing else today.",
            "I'll send nothing.",
            "I'll launch no lane.",
            "I'll open none of them.",
            "I'll begin nothing.",
            "I'll run no lane.",
            "I'll make no change.",
            "I'll not run it.",
            "I'll not begin it.",
            "I'll not launch it.",
            "I'll not open it.",
            "I'll not send it.",
            "I'll not make it.",
        ):
            with self.subTest(message=message):
                self.assert_passes(message)

    def test_an_announcement_beside_a_negated_one_still_blocks(self):
        for message in (
            "I'll start the lane.",
            "I'll remove no-op calls.",
            "I'll confirm nothing regressed.",
            "I'll check no other caller reads it.",
            "I'll fix none other than the gate.",
            "I'll not only fix the gate but also rerun the suite.",
            "I'll do nothing but rerun the suite.",
            "I'll not forget to run the suite.",
            "I'll waste no time on the fix.",
            "I'll no doubt rerun the suite.",
            "I'll not hesitate to rerun the suite.",
            "I'll not neglect the tests.",
            "I'll no longer skip it.",
            "I'll do nothing except rerun the suite.",
            "I'll do nothing besides rerun the suite.",
            "I'll do nothing beyond a rerun of the suite.",
            "I'll touch nothing apart from the gate.",
            "I'll not skip the suite this time.",
            "I'll not ignore the failing test.",
            "I'll not omit the docs update.",
            "I'll not leave the suite red.",
            "I'll not delay the rerun.",
            "I'll not wait to rerun the suite.",
            "I'll not merely rerun the suite.",
            "I'll not simply rerun the suite.",
            "I'll do no more than rerun the suite.",
            "I'll do nothing more than rerun the suite.",
            "I'll do no less than rerun the suite.",
            "I'll do nothing less than rerun the suite.",
            "I'll not stop rerunning the suite.",
            "I'll not cease rerunning the suite.",
            "I'll not refrain from rerunning the suite.",
            "I'll not postpone the rerun.",
            "I'll not defer the rerun.",
            "I'll not put off the rerun.",
            "I'll not hold off on the rerun.",
            "I'll not avoid the suite.",
            "I'll not abandon the fix.",
            "I'll not let the suite stay red.",
            "I'll do nothing short of a full rerun.",
            "I'll do nothing aside from the gate.",
            "I'll do nothing save rerun the suite.",
            "I'll not do anything except rerun the suite.",
            "I'll not do anything other than rerun the suite.",
            "I'll not do anything besides push the branch.",
            "I'll not run anything apart from the suite.",
            "I'll not make any change beyond rerunning the suite.",
            "I'll not take long to rerun the suite.",
            "I'll do no fewer than three runs.",
            "I'll do nothing working on it now.",
            "I'll not run the suite yet.",
            "I'll not start it till later.",
            "I'll start nothing for now.",
            "I'm starting no lane yet.",
            "I'll not do that yet.",
            "I'll not run the suite for the moment.",
            "I'll not run the suite at the moment.",
            "I'll not run the suite for the time being.",
            "I'll start nothing right now.",
            "I'll not run the suite soon.",
            "I'll not run the suite shortly.",
            "I'll not run the suite eventually.",
            "I'll not run the suite afterwards.",
            "I'll not run it first.",
            "I'll start no-op passes.",
            "I'll do nothingness again.",
            "I'm starting no lane for it. Then I'll merge the branch.",
            "I'm starting no lane for it, and I'll run the suite.",
            "I'll start no lane and run the suite.",
            "I'll take no shortcuts and fix the bug.",
            "I'll touch nothing else and push the branch.",
            "I'll make no changes to the gate and run the suite.",
            "I'll start no lane and run tests.",
            "I'll start no lane and will run the suite.",
            "I'll start no lane and also run the suite.",
            "I'll make no changes and push.",
            "I'll start no lane, then run the suite.",
            "I'll start no lane but run the suite.",
            "I'll start no lane; run the suite.",
            "I'll start no lane, instead run the suite.",
            "I'll start no lane \N{EM DASH} run the suite.",
            "I'll start no lane, just run the suite.",
            "I'll start no lane, only run the suite.",
            "I'll start no lane or run the suite.",
            "I'll start no lane so run the suite.",
            "I'll start no lane while I run the suite.",
            "I'll start no lane before I run the suite.",
            "I'll start no lane, run the suite.",
            "I'll start no lane, rerun CI.",
            "I'll start no lane: run the suite.",
            "I'll start no lane \N{EN DASH} run the suite.",
            "I'll start no lane -- run the suite.",
        ):
            with self.subTest(message=message):
                self.assert_blocks(message)

    def test_subagent_stop_passes(self):
        self.assert_passes("Next I'll look at the reviewer nits.", event="SubagentStop")

    def test_a_promise_passes_while_a_forked_skill_is_open(self):
        records = [
            {"type": "user", "message": {"role": "user", "content": "run /code"}},
            {
                "type": "assistant",
                "message": {
                    "role": "assistant",
                    "content": [{"type": "tool_use", "id": "tu-skill-1", "name": "Skill", "input": {"skill": "code"}}],
                },
            },
            {
                "type": "user",
                "message": {
                    "role": "user",
                    "content": [{"type": "tool_result", "tool_use_id": "tu-skill-1", "content": "forked"}],
                },
                "toolUseResult": {"status": "forked", "background": True, "agentId": "fork-1"},
            },
        ]
        transcript = self.tmp / "forked_skill.jsonl"
        transcript.write_text("".join(json.dumps(entry) + "\n" for entry in records))
        message = "I'll report the results once the run hands back."
        self.assert_passes(message, transcript_path=transcript)
        self.assert_passes("I'll report the results.", transcript_path=transcript)
        self.assert_blocks("I'll report the results.", transcript_path=self.write_turn(launches=False))

    def test_only_a_hand_off_in_the_current_turn_excuses_a_promise(self):
        def turn_start(text):
            return {"type": "user", "message": {"role": "user", "content": f"<bash-input>{text}</bash-input>"}}

        def tool_call(name, tool_input):
            return {
                "type": "assistant",
                "message": {
                    "role": "assistant",
                    "content": [{"type": "tool_use", "id": f"tu-{name}", "name": name, "input": tool_input}],
                },
            }

        def bash(command):
            return tool_call("Bash", {"command": command})

        send_message = tool_call("SendMessage", {"to": "lane", "message": "go"})
        passing_rows = {
            "SendMessage": [turn_start("ls"), send_message],
            "herdr-worktree": [turn_start("ls"), bash("herdr-worktree --prompt-file b.md lane")],
            "herdr-phase-change": [turn_start("ls"), bash('herdr-phase-change lane "go"')],
            "herdr agent prompt": [turn_start("ls"), bash('herdr agent prompt p1 "go"')],
            "herdr-lane-resume": [turn_start("ls"), bash("herdr-lane-resume lane")],
        }
        blocking_rows = {
            "herdr-lane-resume --close": [turn_start("ls"), bash("herdr-lane-resume --close lane")],
            "herdr-lane-resume --reown": [turn_start("ls"), bash("herdr-lane-resume --reown lane session")],
            "herdr-worktree-prune": [turn_start("ls"), bash("herdr-worktree-prune --apply")],
            "herdr-worktree-watch": [turn_start("ls"), bash("herdr-worktree-watch")],
            "SendMessage in an earlier turn": [turn_start("ls"), send_message, turn_start("pwd")],
            "rg for a lane script": [turn_start("ls"), bash("rg herdr-worktree docs/")],
            "cat of a lane script": [turn_start("ls"), bash("cat ~/.local/bin/herdr-phase-change")],
            "echo of a lane prompt": [turn_start("ls"), bash('echo "run herdr agent prompt later"')],
            "close after the lane name": [turn_start("ls"), bash("herdr-lane-resume lane --close")],
            "lane script help": [turn_start("ls"), bash("herdr-worktree --help")],
        }
        message = "I'll fix the parser."
        for expect_pass, rows in ((True, passing_rows), (False, blocking_rows)):
            for label, records in rows.items():
                with self.subTest(label=label):
                    transcript = self.tmp / "hand_off.jsonl"
                    transcript.write_text("".join(json.dumps(entry) + "\n" for entry in records))
                    if expect_pass:
                        self.assert_passes(message, transcript_path=transcript)
                    else:
                        self.assert_blocks(message, transcript_path=transcript)

    def test_a_launch_from_an_earlier_turn_excuses_a_promise_only_until_it_reports(self):
        launch_then_new_turn = [
            {"type": "user", "message": {"role": "user", "content": "run the tests"}},
            {
                "type": "assistant",
                "message": {
                    "role": "assistant",
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "tu-bg",
                            "name": "Bash",
                            "input": {"command": "make test", "run_in_background": True},
                        }
                    ],
                },
            },
            {
                "type": "user",
                "message": {
                    "role": "user",
                    "content": [{"type": "tool_result", "tool_use_id": "tu-bg", "content": "started"}],
                },
                "toolUseResult": {"backgroundTaskId": "bg-1"},
            },
            {"type": "user", "message": {"role": "user", "content": "and the parser?"}},
        ]
        notification = {
            "type": "user",
            "origin": {"kind": "task-notification"},
            "message": {
                "role": "user",
                "content": "<task-notification>\n<task-id>bg-1</task-id>\n"
                "<tool-use-id>tu-bg</tool-use-id>\n</task-notification>",
            },
        }
        transcript = self.tmp / "earlier_launch.jsonl"
        transcript.write_text("".join(json.dumps(entry) + "\n" for entry in launch_then_new_turn))
        self.assert_passes("I'll fix the parser.", transcript_path=transcript)
        reported = [*launch_then_new_turn, notification]
        transcript.write_text("".join(json.dumps(entry) + "\n" for entry in reported))
        self.assert_blocks("I'll fix the parser.", transcript_path=transcript)

    def test_proposed_plan_asking_for_go_ahead_passes_and_without_ask_blocks(self):
        plan = "1. I'll add the parser.\n2. I'll wire the hook.\n3. I'll run the tests.\n\nSay go and I'll start."
        self.assert_passes(plan)
        self.assert_passes("1. I'll add the parser.\n2. I'll wire the hook.\n\nReply yes to proceed.")
        self.assert_passes("1. I'll add the parser.\n2. I'll wire the hook.\n\nApprove this plan?")
        self.assert_blocks("1. I'll add the parser.\n2. I'll wire the hook.\n3. I'll run the tests.")


if __name__ == "__main__":
    unittest.main()

"""Checks for the overload-retry reason of turn_end_gate.py: a main session whose /code run died on a server
error is sent back, once per stop chain, to launch a timed wait that names the run. The real gate runs by subprocess
over transcripts built from real notice records (fixtures/overload_retry_notices.jsonl)."""

import copy
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import stop_block

SCRIPT = pathlib.Path(os.environ.get("TURN_END_GATE_SCRIPT") or toolkit_paths.GATES_DIR / "turn_end_gate.py")
FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "overload_retry_notices.jsonl"
FIRST_ID = "af1cd5adefb0ee435"
SECOND_ID = "af510fee3910ad97d"
BLOCKER_SENTENCE = "If that fails too, report it as a blocker."
DETAIL_529 = "error type server_error, HTTP 529"
FILLER_LINE = json.dumps(
    {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "x" * 100000}]}}
)


FIRST_NOTICE, SECOND_NOTICE, FINISHED_ATTACHMENT = [json.loads(line) for line in FIXTURE.read_text().splitlines()]


# Only the 529 summary was captured; the other HTTP and error-type shapes are built from it by text replacement.
def failure_summary(detail=DETAIL_529, run="/code resume /home/user/project-1…"):
    return (
        f'Agent "{run}" failed: Agent terminated early due to an API error: API Error: 529 Overloaded. '
        f"This is a server-side issue, usually temporary. ({detail}, request id req_0, model sent to the API: "
        "claude-sonnet-5-5)"
    )


def notice_text(task_id, status, summary):
    """The text of the real turn-start notice with its id, status and summary replaced."""
    text = FIRST_NOTICE["message"]["content"]
    text = re.sub(r"<task-id>.*?</task-id>", f"<task-id>{task_id}</task-id>", text)
    text = re.sub(r"<status>.*?</status>", f"<status>{status}</status>", text)
    return re.sub(r"<summary>.*?</summary>", lambda _: f"<summary>{summary}</summary>", text, flags=re.S)


def notice(task_id=FIRST_ID, status="failed", summary=None, mid_turn=False, entrypoint="cli"):
    """A notice record, turn-start or mid-turn, from the real records."""
    text = notice_text(task_id, status, summary or failure_summary())
    if mid_turn:
        record = copy.deepcopy(FINISHED_ATTACHMENT)
        record["attachment"]["prompt"] = text
    else:
        record = copy.deepcopy(FIRST_NOTICE)
        record["message"]["content"] = text
    record["entrypoint"] = entrypoint
    return record


def finished_notice(mid_turn=False, entrypoint="cli"):
    return notice(
        status="completed",
        summary='Agent "/code docs/plans/example-plan/spec.md" finished',
        mid_turn=mid_turn,
        entrypoint=entrypoint,
    )


def call(name, tool_input, call_id="toolu_call", sidechain=False, record_type="assistant"):
    return {
        "type": record_type,
        "isSidechain": sidechain,
        "message": {
            "role": "assistant",
            "content": [{"type": "tool_use", "id": call_id, "name": name, "input": tool_input}],
        },
    }


def tool_error(call_id):
    return {
        "type": "user",
        "message": {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": call_id, "is_error": True, "content": "denied"}],
        },
    }


def tool_success(call_id, tool_use_result):
    """The result of a call that worked: no `is_error`, and a normal `toolUseResult` (a dict with no `success` key
    or with `success: True`)."""
    return {
        "type": "user",
        "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": call_id, "content": "ok"}]},
        "toolUseResult": tool_use_result,
    }


def waiting_notice():
    return notice(status="completed", summary='Agent "/code x" is waiting on its own background work')


def killed_notice():
    return notice(status="killed", summary='Agent "/code x" was stopped')


def undelivered_message(call_id):
    """The result of a SendMessage the harness could not deliver: no `is_error`, `success` false."""
    text = f'Agent "{FIRST_ID}" was resumed but failed while running: Agent terminated early due to an API error'
    return {
        "type": "user",
        "message": {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": call_id,
                    "content": json.dumps({"success": False, "message": text}),
                }
            ],
        },
        "toolUseResult": {"success": False, "message": text},
    }


def wait_call(task_id=FIRST_ID, **options):
    command = f'sleep 300; echo "Send {task_id} a message to go on"'
    return call("Bash", {"command": command, "run_in_background": True}, **options)


def typed(text="go on", mid_turn=False):
    if mid_turn:
        return {
            "type": "attachment",
            "attachment": {
                "type": "queued_command",
                "prompt": text,
                "commandMode": "prompt",
                "origin": {"kind": "human"},
            },
        }
    return {"type": "user", "message": {"role": "user", "content": text}}


def peer(text="status?", mid_turn=False):
    if mid_turn:
        return {
            "type": "attachment",
            "attachment": {
                "type": "queued_command",
                "prompt": text,
                "commandMode": "prompt",
                "origin": {"kind": "peer"},
            },
        }
    return {"type": "user", "origin": {"kind": "peer"}, "message": {"role": "user", "content": text}}


def stop_hook_feedback():
    return {"type": "user", "isMeta": True, "message": {"role": "user", "content": "Stop hook feedback:\nRetry."}}


class OverloadRetryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def write_transcript(self, records, before="", after=""):
        transcript = self.tmp / "transcript.jsonl"
        body = "".join(json.dumps(record) + "\n" for record in records)
        transcript.write_text(before + body + after)
        return transcript

    def run_gate(self, transcript_path, event="Stop", stop_hook_active=False, message="Done."):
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
        self.assertEqual(finished.returncode, 0, finished.stderr)
        return finished.stdout, finished.stderr

    def blocked_reason(self, records, **options):
        stdout, stderr = self.run_gate(self.write_transcript(records, **options))
        self.assertEqual(stderr, "")
        self.assertTrue(stdout, "expected a block")
        decision = json.loads(stdout)
        self.assertEqual(decision["decision"], "block")
        return decision["reason"]

    def assert_blocks(self, records, ids=(FIRST_ID,), **options):
        reason = self.blocked_reason(records, **options)
        joined = ", ".join(ids)
        expected = (
            f"/code run {joined} died on an API server error. Before you stop, run this with Bash "
            f'run_in_background: `sleep 300; echo "Send {joined} a message to go on"`\n'
            f"When it ends, SendMessage {joined}. {BLOCKER_SENTENCE}"
        )
        self.assertEqual(reason, f"{expected} {stop_block.HIDDEN_REPLY_NOTE}")
        return reason

    def assert_passes(self, records, **options):
        stdout, stderr = self.run_gate(self.write_transcript(records, **options))
        self.assertEqual((stdout, stderr), ("", ""))

    def check_each(self, cases, check, **options):
        for label, records in cases.items():
            with self.subTest(label):
                check(records, **options)

    def test_incident_notice_blocks_with_the_whole_wait_command(self):
        self.assert_blocks([FIRST_NOTICE])

    def test_retry_reason_is_sent_together_with_a_staged_claim_reason(self):
        subprocess.run(["git", "-C", str(self.tmp), "init", "-q"], check=True, capture_output=True)
        (self.tmp / "a.txt").write_text("x\n")
        stdout, stderr = self.run_gate(self.write_transcript([FIRST_NOTICE]), message="The files are staged.")
        self.assertEqual(stderr, "")
        decision = json.loads(stdout)
        self.assertEqual(decision["decision"], "block")
        self.assertIn("git diff --cached --name-only", decision["reason"])
        self.assertIn(f'`sleep 300; echo "Send {FIRST_ID} a message to go on"`', decision["reason"])

    def test_mid_turn_notice_blocks(self):
        self.assert_blocks([notice(mid_turn=True)])

    def test_other_server_failure_forms_block(self):
        cases = {
            "server_error without HTTP": [notice(summary=failure_summary("error type server_error"))],
            "503 under another type": [notice(summary=failure_summary("error type api_error, HTTP 503"))],
            "claude:code form": [notice(summary=failure_summary(run="/claude:code resume x"))],
        }
        self.check_each(cases, self.assert_blocks)

    def test_the_last_error_detail_decides(self):
        rate_limit_last = failure_summary(DETAIL_529) + " " + failure_summary("error type rate_limit_error, HTTP 429")
        overload_last = failure_summary("error type rate_limit_error, HTTP 429") + " " + failure_summary(DETAIL_529)
        self.assert_passes([notice(summary=rate_limit_last)])
        self.assert_blocks([notice(summary=overload_last)])

    def test_a_wait_clears_every_pending_id(self):
        self.assert_passes([FIRST_NOTICE, SECOND_NOTICE, wait_call(SECOND_ID)])

    def test_two_failed_ids_give_one_block_and_one_command(self):
        reason = self.assert_blocks([FIRST_NOTICE, SECOND_NOTICE], ids=(FIRST_ID, SECOND_ID))
        self.assertEqual(reason.count("sleep 300"), 1)

    def test_failure_after_a_relaunch_blocks_with_the_new_id(self):
        relaunches = {
            "Skill": call("Skill", {"skill": "code"}),
            "SendMessage": call("SendMessage", {"to": FIRST_ID, "message": "go on"}),
        }
        cases = {label: [FIRST_NOTICE, relaunch, SECOND_NOTICE] for label, relaunch in relaunches.items()}
        self.check_each(cases, self.assert_blocks, ids=(SECOND_ID,))

    def test_notice_in_the_tail_of_a_large_transcript_blocks(self):
        self.assert_blocks([FIRST_NOTICE], before=(FILLER_LINE + "\n") * 90)
        self.assert_blocks([FIRST_NOTICE], before=(FILLER_LINE + "\n") * 90, after=(FILLER_LINE + "\n") * 75)

    def test_failure_before_a_peer_message_or_hook_feedback_still_blocks(self):
        others = {"peer": peer(), "peer mid-turn": peer(mid_turn=True), "hook": stop_hook_feedback()}
        self.check_each({label: [FIRST_NOTICE, other] for label, other in others.items()}, self.assert_blocks)

    def test_wait_or_relaunch_that_errored_does_not_count(self):
        relaunch = call("SendMessage", {"to": FIRST_ID, "message": "go on"}, call_id="toolu_relaunch")
        string_error = {**tool_error("toolu_relaunch"), "toolUseResult": "Error: denied"}
        list_error = {**tool_error("toolu_relaunch"), "toolUseResult": ["Error: denied"]}
        cases = {
            "wait": [FIRST_NOTICE, wait_call(call_id="toolu_wait"), tool_error("toolu_wait")],
            "relaunch": [FIRST_NOTICE, relaunch, tool_error("toolu_relaunch")],
            "relaunch with string result": [FIRST_NOTICE, relaunch, string_error],
            "relaunch with list result": [FIRST_NOTICE, relaunch, list_error],
            "undelivered relaunch": [FIRST_NOTICE, relaunch, undelivered_message("toolu_relaunch")],
        }
        self.check_each(cases, self.assert_blocks)

    def test_calls_that_are_no_wait_do_not_clear(self):
        foreground = call("Bash", {"command": f"sleep 300; echo {FIRST_ID}"})
        no_sleep = call("Bash", {"command": f"echo {FIRST_ID}", "run_in_background": True})
        no_id = call("Bash", {"command": "sleep 300", "run_in_background": True})
        cases = {
            "foreground sleep": [FIRST_NOTICE, foreground],
            "background without sleep": [FIRST_NOTICE, no_sleep],
            "wait with no id": [FIRST_NOTICE, no_id],
            "message to another id": [FIRST_NOTICE, call("SendMessage", {"to": "someone_else", "message": "hi"})],
            "other skill": [FIRST_NOTICE, call("Skill", {"skill": "review"})],
            "repeated notice": [FIRST_NOTICE, FIRST_NOTICE],
            "headless child finished": [FIRST_NOTICE, finished_notice(entrypoint="sdk-cli")],
            "wait before the failure": [wait_call(), FIRST_NOTICE],
            "sidechain wait": [FIRST_NOTICE, wait_call(sidechain=True)],
            "api-request-blob copy": [FIRST_NOTICE, wait_call(record_type="api-request-blob")],
            "waiting notice": [FIRST_NOTICE, waiting_notice()],
            "killed notice": [FIRST_NOTICE, killed_notice()],
        }
        self.check_each(cases, self.assert_blocks)

    def test_finished_notice_or_typed_message_resets_the_wait(self):
        resets = {
            "finished": finished_notice(),
            "finished mid-turn": finished_notice(mid_turn=True),
            "typed": typed(),
            "typed mid-turn": typed(mid_turn=True),
        }
        cases = {label: [FIRST_NOTICE, wait_call(), reset, SECOND_NOTICE] for label, reset in resets.items()}
        self.check_each(cases, self.assert_blocks, ids=(SECOND_ID,))

    def test_each_wait_kind_with_the_id_passes(self):
        waits = {
            "bash True": wait_call(),
            "bash string": call("Bash", {"command": f"sleep 9 # {FIRST_ID}", "run_in_background": "true"}),
            "monitor": call("Monitor", {"command": f"until done {FIRST_ID}; do sleep 5; done"}),
            "cron": call("CronCreate", {"cron": "*/5 * * * *", "prompt": f"SendMessage {FIRST_ID}"}),
        }
        cases = {label: [FIRST_NOTICE, wait] for label, wait in waits.items()}
        results = {"dict with no success key": {"stdout": ""}, "success true": {"success": True}}
        for label, result in results.items():
            cases[f"wait with result: {label}"] = [
                FIRST_NOTICE,
                wait_call(call_id="toolu_wait"),
                tool_success("toolu_wait", result),
            ]
        self.check_each(cases, self.assert_passes)

    def test_notice_further_back_than_the_tail_passes(self):
        self.assert_passes([FIRST_NOTICE], after=(FILLER_LINE + "\n") * 90)

    def test_send_message_to_one_of_two_ids_clears_both(self):
        self.assert_passes([FIRST_NOTICE, SECOND_NOTICE, call("SendMessage", {"to": SECOND_ID, "message": "go"})])

    def test_second_failure_after_a_wait_passes(self):
        other = notice("a0000000000000001")
        relaunched = [FIRST_NOTICE, wait_call(), call("Skill", {"skill": "code"}), other]
        cases = {
            "same id": [FIRST_NOTICE, wait_call(), notice()],
            "other id": [FIRST_NOTICE, wait_call(), other],
            "after a wait and a relaunch": relaunched,
        }
        self.check_each(cases, self.assert_passes)

    def test_relaunch_passes(self):
        relaunches = {
            "code": call("Skill", {"skill": "code"}),
            "claude:code": call("Skill", {"skill": "claude:code"}),
            "SendMessage": call("SendMessage", {"to": FIRST_ID, "message": "go on"}),
        }
        cases = {label: [FIRST_NOTICE, relaunch] for label, relaunch in relaunches.items()}
        sent = call("SendMessage", {"to": FIRST_ID, "message": "go on"}, call_id="toolu_relaunch")
        results = {"dict with no success key": {"result": "queued"}, "success true": {"success": True}}
        for label, result in results.items():
            cases[f"SendMessage with result: {label}"] = [FIRST_NOTICE, sent, tool_success("toolu_relaunch", result)]
        self.check_each(cases, self.assert_passes)

    def test_failure_followed_by_finish_or_typing_passes(self):
        resets = {
            "finished": finished_notice(),
            "finished mid-turn": finished_notice(mid_turn=True),
            "typed": typed(),
            "typed mid-turn": typed(mid_turn=True),
        }
        self.check_each({label: [FIRST_NOTICE, reset] for label, reset in resets.items()}, self.assert_passes)

    def test_other_errors_and_events_pass(self):
        rate_limit = notice(summary=failure_summary("error type rate_limit_error, HTTP 429"))
        authentication = notice(summary=failure_summary("error type authentication_failed"))
        cases = {
            "429": [rate_limit],
            "authentication_failed": [authentication],
            "sdk-cli": [notice(entrypoint="sdk-cli")],
            "sdk-py": [notice(entrypoint="sdk-py")],
        }
        self.check_each(cases, self.assert_passes)
        transcript = self.write_transcript([FIRST_NOTICE])
        self.assertEqual(self.run_gate(transcript, event="SubagentStop"), ("", ""))
        self.assertEqual(self.run_gate(transcript, stop_hook_active=True), ("", ""))

    def test_notice_text_that_is_no_delivered_notice_passes(self):
        text = notice_text(FIRST_ID, "failed", failure_summary())
        result = {
            "type": "user",
            "message": {
                "role": "user",
                "content": [{"type": "tool_result", "tool_use_id": "toolu_x", "content": text}],
            },
        }
        assistant = {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}
        queue_row = {"type": "queue-operation", "operation": "enqueue", "content": text}
        cases = {
            "tool result": [result],
            "user paste": [typed(f"see this: {text}")],
            "user paste starting with the notice": [typed(text)],
            "human origin paste": [{**typed(text), "origin": {"kind": "human"}}],
            "user paste mid-turn": [typed(text, mid_turn=True)],
            "peer": [peer(text)],
            "peer mid-turn": [peer(text, mid_turn=True)],
            "assistant": [assistant],
            "queue row": [queue_row],
        }
        self.check_each(cases, self.assert_passes)

    def test_other_runs_failing_with_529_pass(self):
        runs = ("/code-steps run", "/review a", "/fix b", "researcher")
        cases = {run: [notice(summary=failure_summary(run=run))] for run in runs}
        self.check_each(cases, self.assert_passes)

    def test_notices_that_are_no_failure_pass(self):
        failed_test = notice(summary=f'Background command "make test" failed: ({DETAIL_529})')
        started = [FIRST_NOTICE, call("Skill", {"skill": "code"})]
        cases = {
            "success": [*started, finished_notice()],
            "waiting": [*started, waiting_notice()],
            "killed": [*started, killed_notice()],
            "failed test run": [*started, failed_test],
        }
        self.check_each(cases, self.assert_passes)

    def test_the_sighting_whole(self):
        """A failure, an instant relaunch, a second failure: one block with the wait. Then the wait is launched, the
        run is resumed by SendMessage, and a third failure passes."""
        first_relaunch = call("Skill", {"skill": "code"}, call_id="toolu_relaunch")
        resume = call("SendMessage", {"to": SECOND_ID, "message": "go on"}, call_id="toolu_resume")
        third = notice("a0000000000000002")
        before_wait = [FIRST_NOTICE, first_relaunch, SECOND_NOTICE]
        self.assert_blocks(before_wait, ids=(SECOND_ID,))
        after_wait = [*before_wait, wait_call(SECOND_ID, call_id="toolu_wait"), resume, third]
        self.assert_passes(after_wait)

    def test_unreadable_transcript_fails_open_with_one_line(self):
        stdout, stderr = self.run_gate(self.tmp / "missing.jsonl")
        self.assertEqual(stdout, "")
        self.assertEqual(len(stderr.splitlines()), 1)
        self.assertIn("overload_retry", stderr)
        self.assertEqual(self.run_gate(""), ("", ""))


if __name__ == "__main__":
    unittest.main()

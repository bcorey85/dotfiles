"""lib/code_fork_runs.py: plan paths of code launches, and whether a fork runs."""

import json
import os
import pathlib
import sys
import tempfile
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import code_fork_runs
from test_loop_transcript import INTERRUPT_SHAPES

START = 1_700_000_000.0
LATER = "2023-11-14T22:13:30.000Z"  # START + 10 seconds


def conversation(kind, blocks, **message_fields):
    message = {"role": kind, "content": blocks, **message_fields}
    return {"type": kind, "message": message, "timestamp": LATER}


def tool_use(call_id="t1", name="Bash"):
    return conversation(
        "assistant", [{"type": "tool_use", "id": call_id, "name": name, "input": {}}], stop_reason="tool_use"
    )


def tool_result(call_id="t1", text="ok", is_error=False):
    block = {"type": "tool_result", "tool_use_id": call_id, "content": text}
    if is_error:
        block["is_error"] = True
    return conversation("user", [block])


def user_text(text):
    return conversation("user", [{"type": "text", "text": text}])


def assistant_text(stop_reason):
    return conversation("assistant", [{"type": "text", "text": "words"}], stop_reason=stop_reason)


class PlanPathTest(unittest.TestCase):
    def test_plan_path_reads_the_first_word_after_resume_and_plus_words(self):
        home = os.path.expanduser("~")
        cases = (
            ("absolute", "/p/a.md", "/p/a.md"),
            ("relative", "p.md", "/work/p.md"),
            ("tilde", "~/p.md", os.path.realpath(home + "/p.md")),
            ("resume", "resume p.md go on", "/work/p.md"),
            ("plus word", "+fast p.md", "/work/p.md"),
            ("resume then plus", "resume +fast p.md", "/work/p.md"),
            ("trailing words", "p.md 2 notes", "/work/p.md"),
            ("trailing period", "p.md. Notes", "/work/p.md"),
        )
        for label, args, expected in cases:
            with self.subTest(label):
                self.assertEqual(code_fork_runs.plan_path(args, "/work"), expected)

    def test_plan_path_is_none_for_anything_else(self):
        cases = (
            ("None", None, "/work"),
            ("a list", ["p.md"], "/work"),
            ("empty", "", "/work"),
            ("resume only", "resume", "/work"),
            ("resume twice", "resume resume p.md", "/work"),
            ("free text", "fix docs/x.md", "/work"),
            ("a directory", "docs/", "/work"),
            ("relative with no cwd", "p.md", None),
            ("relative with empty cwd", "p.md", ""),
        )
        for label, args, cwd in cases:
            with self.subTest(label):
                self.assertIsNone(code_fork_runs.plan_path(args, cwd))


class ForkIsRunningTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.transcript = pathlib.Path(temp.name) / "agent-a1.jsonl"

    def write(self, records, tail=""):
        lines = "".join(json.dumps(record) + "\n" for record in records)
        self.transcript.write_text(lines + tail)

    def running(self, process_start=START):
        return code_fork_runs.fork_is_running(str(self.transcript), process_start)

    def test_an_open_tail_is_running(self):
        coordinator = {**user_text("go on"), "isMeta": True, "origin": {"kind": "coordinator"}}
        cases = (
            ("tool_use", [tool_use()]),
            ("tool_result", [tool_use(), tool_result()]),
            ("exit code 137", [tool_use(), tool_result(text="Exit code 137", is_error=True)]),
            ("coordinator text", [assistant_text("end_turn"), coordinator]),
            ("coordinator text after an interrupt", [tool_use(), user_text(INTERRUPT_SHAPES[0]), coordinator]),
            (
                "tool_use block with no stop reason",
                [
                    conversation(
                        "assistant", [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}], stop_reason=None
                    )
                ],
            ),
            ("task notification", [assistant_text("end_turn"), user_text("<task-notification>x</task-notification>")]),
            ("peer text", [assistant_text("end_turn"), user_text('<agent-message from="peer">hi</agent-message>')]),
        )
        for label, records in cases:
            with self.subTest(label):
                self.write(records)
                self.assertTrue(self.running())

    def test_a_text_or_thinking_record_before_its_tool_call_is_running(self):
        thinking = conversation("assistant", [{"type": "thinking", "thinking": "x"}], stop_reason="tool_use")
        for label, record in (("text", assistant_text("tool_use")), ("thinking", thinking)):
            with self.subTest(label):
                self.write([record])
                self.assertTrue(self.running())

    def test_an_ended_fork_is_not_running(self):
        api_error = {**assistant_text("stop_sequence"), "isApiErrorMessage": True}
        cases = [
            ("end_turn", [assistant_text("end_turn")]),
            ("api error", [tool_use(), api_error]),
            ("delivered handback", [tool_use("h1", "SubagentHandback"), tool_result("h1")]),
        ]
        cases += [(f"interrupt {text}", [tool_use(), user_text(text)]) for text in INTERRUPT_SHAPES]
        for label, records in cases:
            with self.subTest(label):
                self.write(records)
                self.assertFalse(self.running())

    def test_the_handback_is_found_by_its_tool_use_id_not_by_position(self):
        handback_first = [tool_use("h1", "SubagentHandback"), tool_use("t1"), tool_result("t1"), tool_result("h1")]
        other_answered = [tool_use("t1"), tool_use("h1", "SubagentHandback"), tool_result("t1")]
        for label, records, expected in (
            ("handback answered", handback_first, False),
            ("other call answered", other_answered, True),
        ):
            with self.subTest(label):
                self.write(records)
                self.assertEqual(self.running(), expected)

    def test_a_denied_handback_is_running(self):
        self.write([tool_use("h1", "SubagentHandback"), tool_result("h1", text="denied", is_error=True)])
        self.assertTrue(self.running())

    def test_records_of_other_types_after_the_last_conversation_record_are_skipped(self):
        extras = [
            {"type": "attachment", "timestamp": LATER, "message": {}},
            {"type": "api-request-blob", "timestamp": LATER, "message": {"content": []}},
        ]
        cases = (("interrupt", [tool_use(), user_text(INTERRUPT_SHAPES[0])], False), ("tool_use", [tool_use()], True))
        for label, records, expected in cases:
            with self.subTest(label):
                self.write(records + extras)
                self.assertEqual(self.running(), expected)

    def test_a_torn_last_line_leaves_the_last_whole_record(self):
        self.write([tool_use()], tail='{"type": "assistant", "message": {"cont')
        self.assertTrue(self.running())
        self.write([assistant_text("end_turn")], tail='{"type": "user", "message": {"cont')
        self.assertFalse(self.running())

    def test_a_fork_older_than_the_process_is_not_running(self):
        self.write([tool_use()])
        self.assertFalse(self.running(process_start=START + 11))
        self.assertTrue(self.running(process_start=START + 9))
        self.assertTrue(self.running(process_start=START + 10))

    def test_what_cannot_be_told_is_not_running(self):
        no_stamp = [tool_use()]
        no_stamp[0].pop("timestamp", None)
        bad_stamp = [{**tool_use(), "timestamp": "not a time"}]
        cases = (
            ("no transcript", None),
            ("empty transcript", []),
            ("no conversation record", [{"type": "attachment", "message": {}}]),
            ("no timestamp", no_stamp),
            ("bad timestamp", bad_stamp),
        )
        for label, records in cases:
            with self.subTest(label):
                if records is not None:
                    self.write(records)
                self.assertFalse(self.running())
                self.transcript.unlink(missing_ok=True)

    def test_a_handback_call_behind_a_large_result_is_found(self):
        self.write([tool_use("h1", "SubagentHandback"), tool_result("h1", text="x" * 100_000)])
        self.assertFalse(self.running())


if __name__ == "__main__":
    unittest.main()

"""lib/cut_off_turn.py: what the last turn of a transcript was, over synthetic transcripts."""

import itertools
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import cut_off_turn
from cut_off_turn import CUT_OFF, FINISHED, INTERRUPTED, NOT_JUDGED, QUESTION_PENDING

API_ERROR = cut_off_turn.API_ERROR
QUESTION = "AskUserQuestion"
TOOL_USE = "tool_use"
_ids = itertools.count(1)


def record(kind, content, extra=None, **message_fields):
    number = next(_ids)
    message = {"role": kind, "content": content, **message_fields}
    return {"type": kind, "uuid": f"u{number}", "message": message, **(extra or {})}


def typed(text="go on"):
    return record("user", text)


def assistant(text=None, stop="end_turn", calls=(), extra=None, **message_fields):
    blocks = [{"type": "text", "text": text}] if text is not None else []
    blocks += [{"type": "tool_use", "id": call_id, "name": name, "input": {}} for call_id, name in calls]
    return record("assistant", blocks, extra, stop_reason=stop, **message_fields)


def result(*call_ids):
    blocks = [{"type": "tool_result", "tool_use_id": call_id, "content": "ok"} for call_id in call_ids]
    return record("user", blocks)


def notification(status="completed"):
    return record(
        "user",
        f"<task-notification><status>{status}</status></task-notification>",
        {"origin": {"kind": "task-notification"}},
    )


def meta(text="reminder"):
    return record("user", text, {"isMeta": True})


def synthetic(text="No response requested.", stop="stop_sequence"):
    return assistant(text, stop=stop, model=cut_off_turn.SYNTHETIC_MODEL)


def api_error():
    return assistant(
        "API Error: overloaded", stop=None, extra={"isApiErrorMessage": True}, model=cut_off_turn.SYNTHETIC_MODEL
    )


def interrupt():
    return record("user", [{"type": "text", "text": "[Request interrupted by user]"}])


def compact_summary():
    return record("user", "This session is being continued", {"isCompactSummary": True})


class CutOffTurnTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name)

    def judge(self, *lines):
        """The LastTurn of a transcript of these records; a string is written as it is (a torn line)."""
        transcript = self.root / "t.jsonl"
        text = "\n".join(line if isinstance(line, str) else json.dumps(line) for line in lines)
        transcript.write_text(text + "\n")
        return cut_off_turn.judge_last_turn(transcript)

    def kinds(self, cases):
        return {label: self.judge(*lines).kind for label, lines in cases.items()}

    def check(self, expected, cases):
        for label, kind in self.kinds(cases).items():
            with self.subTest(label):
                self.assertEqual(expected, kind)

    def test_a_notification_of_any_status_after_end_turn_is_cut_off(self):
        by_text = record("user", "<task-notification>x</task-notification>")
        self.check(
            CUT_OFF,
            {
                status: [typed(), assistant("Done."), notification(status)]
                for status in ("completed", "failed", "killed", "stopped")
            }
            | {"by text": [typed(), assistant("Done."), by_text]},
        )

    def test_a_meta_record_after_end_turn_is_cut_off(self):
        self.check(CUT_OFF, {"meta": [typed(), assistant("Done."), meta()]})

    def test_a_mid_turn_crash_with_a_synthetic_reply_is_cut_off(self):
        self.check(
            CUT_OFF, {"crash": [typed(), assistant(calls=[("b1", "Bash")], stop=TOOL_USE), result("b1"), synthetic()]}
        )

    def test_a_synthetic_reply_then_a_notification_after_a_tool_result_is_cut_off(self):
        call = assistant(calls=[("b1", "Bash")], stop=TOOL_USE)
        self.check(CUT_OFF, {"stopped": [typed(), call, result("b1"), synthetic(), notification("stopped")]})

    def test_a_synthetic_reply_holding_a_question_tool_is_no_pending_question(self):
        call = assistant(calls=[("b1", "Bash")], stop=TOOL_USE)
        question_reply = assistant(
            "No response requested.", stop="stop_sequence", calls=[("q1", QUESTION)], model=cut_off_turn.SYNTHETIC_MODEL
        )
        self.check(CUT_OFF, {"synthetic question tool": [typed(), call, result("b1"), question_reply]})

    def test_a_synthetic_end_turn_reply_does_not_stop_the_scan_for_open_calls(self):
        ask = assistant(calls=[("q1", QUESTION)], stop=TOOL_USE)
        closing = synthetic(stop="end_turn")
        self.check(
            QUESTION_PENDING,
            {"synthetic end_turn between the ask and a typed prompt": [typed(), ask, closing, typed("x")]},
        )

    def test_a_trailing_tool_result_or_tool_use_is_cut_off(self):
        call = assistant(calls=[("b1", "Bash")], stop="tool_use")
        self.check(CUT_OFF, {"result": [typed(), call, result("b1")], "use": [typed(), call]})

    def test_an_assistant_record_with_no_stop_reason_is_cut_off(self):
        self.check(CUT_OFF, {"none": [typed(), assistant("Working", stop=None)]})

    def test_another_stop_reason_is_not_judged(self):
        self.check(NOT_JUDGED, {"max tokens": [typed(), assistant("Working", stop="max_tokens")]})

    def test_an_unanswered_typed_prompt_or_peer_message_is_cut_off(self):
        peer = record("user", "hello from a peer", {"isMeta": True, "origin": {"kind": "peer"}})
        self.check(
            CUT_OFF,
            {
                "typed": [assistant("Done."), typed()],
                "peer": [assistant("Done."), peer],
                "peer after a question": [assistant("Which one?"), peer],
            },
        )

    def test_a_meta_record_from_a_peer_or_person_is_no_passed_record(self):
        asked = assistant("Which one?")
        self.check(
            CUT_OFF,
            {
                kind: [typed(), asked, record("user", "hi", {"isMeta": True, "origin": {"kind": kind}})]
                for kind in ("peer", "human")
            },
        )
        self.check(
            QUESTION_PENDING,
            {"other origin": [typed(), asked, record("user", "hi", {"isMeta": True, "origin": {"kind": "other"}})]},
        )

    def test_a_typed_prompt_or_peer_message_never_answers_a_question_tool(self):
        ask = assistant(calls=[("q1", QUESTION)], stop=TOOL_USE)
        peer = record("user", "hello from a peer", {"isMeta": True, "origin": {"kind": "peer"}})
        self.check(QUESTION_PENDING, {"typed": [typed(), ask, typed("x")], "peer": [typed(), ask, peer]})

    def test_a_meta_tool_result_is_no_passed_record(self):
        meta_result = record(
            "user", [{"type": "tool_result", "tool_use_id": "gone", "content": "ok"}], {"isMeta": True}
        )
        self.check(NOT_JUDGED, {"meta result": [typed(), assistant("Done."), meta_result]})

    def test_a_tail_of_only_passed_records_is_not_judged_with_the_last_uuid(self):
        for label, records in {
            "notification": [notification()],
            "meta then notification": [meta(), notification()],
        }.items():
            with self.subTest(label):
                self.assertEqual(cut_off_turn.LastTurn(NOT_JUDGED, records[-1]["uuid"]), self.judge(*records))

    def test_a_content_that_is_no_string_or_list_is_not_judged(self):
        for label, content in {"int": 5, "bool": True}.items():
            with self.subTest(label):
                self.assertEqual(NOT_JUDGED, self.judge(typed(), record("user", content)).kind)
                bad_reply = record("assistant", content, stop_reason="end_turn")
                self.assertEqual(NOT_JUDGED, self.judge(typed(), bad_reply).kind)

    def test_a_decided_record_inside_the_tail_of_a_larger_transcript_is_judged(self):
        done = assistant("Done.")
        old = [typed(), assistant("Working", stop="tool_use")] * 5
        window = len(json.dumps(done)) + 1 + 40
        with mock.patch.object(cut_off_turn, "TAIL_BYTES", window):
            self.assertEqual(FINISHED, self.judge(*old, done).kind)

    def test_a_decided_record_outside_the_tail_of_a_larger_transcript_is_not_judged(self):
        first, second = notification(), notification()
        old = [typed(), assistant("Working", stop="tool_use")] * 5
        window = len(json.dumps(first)) + len(json.dumps(second)) + 2 + 40
        with mock.patch.object(cut_off_turn, "TAIL_BYTES", window):
            self.assertEqual(NOT_JUDGED, self.judge(*old, assistant("Done."), first, second).kind)

    def test_end_turn_with_only_other_records_after_is_finished(self):
        self.check(FINISHED, {"other": [typed(), assistant("Done."), {"type": "system", "uuid": "s1"}]})

    def test_a_pending_question_tool_is_question_pending(self):
        ask = assistant(calls=[("q1", QUESTION)], stop="tool_use")
        plan_approval = assistant(calls=[("p1", "ExitPlanMode")], stop="tool_use")
        both = assistant(calls=[("q1", QUESTION), ("b1", "Bash")], stop="tool_use")
        self.check(
            QUESTION_PENDING,
            {
                "plan approval": [typed(), plan_approval],
                "tool_use": [typed(), ask],
                "tool_result": [typed(), ask, result("q1")],
                "beside another call": [typed(), both, result("b1")],
                "two results in a row": [typed(), both, result("b1"), result("q1")],
                "under a notification": [typed(), ask, result("q1"), notification()],
            },
        )

    def test_a_question_tool_before_the_last_end_turn_is_ignored(self):
        ask = assistant(calls=[("q1", QUESTION)], stop="tool_use")
        self.check(FINISHED, {"finished": [typed(), ask, result("q1"), assistant("Done.")]})
        self.check(CUT_OFF, {"typed after": [ask, result("q1"), assistant("Done."), typed()]})

    def test_an_end_turn_that_closes_on_a_question_is_question_pending(self):
        asked = assistant("Which one?")
        self.check(
            QUESTION_PENDING,
            {
                "alone": [typed(), asked],
                "under a notification": [typed(), asked, notification()],
                "under a meta record": [typed(), asked, meta()],
            },
        )

    def test_a_question_mark_in_the_last_line_or_followed_by_blank_lines_is_a_question(self):
        self.check(
            QUESTION_PENDING,
            {
                "inside the line": [typed(), assistant("Which one? (a or b)")],
                "blank lines after": [typed(), assistant("Which one?\n\n")],
            },
        )

    def test_a_task_notification_origin_alone_passes_a_question(self):
        by_origin = record("user", "x", {"origin": {"kind": "task-notification"}})
        self.check(QUESTION_PENDING, {"origin only": [typed(), assistant("Which one?"), by_origin]})

    def test_a_question_mark_above_the_last_line_is_no_question(self):
        self.check(FINISHED, {"above": [typed(), assistant("Why?\nBecause.")]})

    def test_a_prose_question_answered_by_a_typed_prompt_is_cut_off(self):
        self.check(CUT_OFF, {"answered": [assistant("Which one?"), typed("the first")]})

    def test_the_commands_own_prompt_as_the_last_record_is_not_judged(self):
        own = typed(f"{cut_off_turn.PROMPT_MARKER} go on")
        self.check(NOT_JUDGED, {"own": [assistant("Done."), own]})
        self.assertEqual(own["uuid"], self.judge(assistant("Done."), own).uuid)

    def test_the_commands_own_prompt_after_a_reminder_block_is_not_judged(self):
        text = f"<system-reminder>note</system-reminder>\n{cut_off_turn.PROMPT_MARKER} go on"
        own = typed(text)
        self.check(NOT_JUDGED, {"reminder first": [assistant("Done."), own]})
        self.assertTrue(cut_off_turn.is_own_prompt_text(text))
        self.assertFalse(cut_off_turn.is_own_prompt_text("go on"))

    def test_the_commands_own_prompt_under_a_notification_is_cut_off(self):
        own = typed(f"{cut_off_turn.PROMPT_MARKER} go on")
        self.check(CUT_OFF, {"own": [assistant("Done."), own, notification()]})

    def test_a_result_of_a_call_outside_the_tail_is_not_judged(self):
        call = assistant(calls=[("b1", "Bash")], stop="tool_use")
        self.check(
            NOT_JUDGED,
            {
                "decided result": [typed(), result("gone")],
                "earlier result of its run": [typed(), call, result("gone"), result("b1")],
            },
        )

    def test_the_result_run_stops_at_the_first_record_that_is_no_result(self):
        call = assistant(calls=[("b1", "Bash")], stop="tool_use")
        self.check(CUT_OFF, {"older result of a gone call": [result("gone"), typed(), call, result("b1")]})

    def test_a_result_run_under_a_notification_is_still_read(self):
        self.check(NOT_JUDGED, {"under a notification": [typed(), result("gone"), notification()]})

    def test_a_torn_line_inside_the_result_run_is_crossed(self):
        call = assistant(calls=[("b1", "Bash")], stop="tool_use")
        self.check(NOT_JUDGED, {"torn between results": [typed(), call, result("gone"), '{"type": "us', result("b1")]})

    def test_a_result_of_a_call_outside_the_tail_beside_a_question_tool_is_question_pending(self):
        ask = assistant(calls=[("q1", QUESTION)], stop="tool_use")
        self.check(QUESTION_PENDING, {"beside a question tool": [typed(), ask, result("gone")]})

    def test_an_interrupt_is_interrupted(self):
        call = assistant(calls=[("b1", "Bash")], stop="tool_use")
        self.check(
            INTERRUPTED,
            {
                "last": [typed(), call, interrupt()],
                "under a notification": [typed(), call, interrupt(), notification()],
            },
        )

    def test_a_meta_marked_interrupt_is_interrupted(self):
        call = assistant(calls=[("b1", "Bash")], stop=TOOL_USE)
        meta_interrupt = record("user", [{"type": "text", "text": "[Request interrupted by user]"}], {"isMeta": True})
        self.check(INTERRUPTED, {"meta interrupt": [typed(), call, meta_interrupt]})

    def test_an_api_error_last_or_under_a_notification_is_api_error(self):
        self.check(
            API_ERROR, {"last": [typed(), api_error()], "under a notification": [typed(), api_error(), notification()]}
        )

    def test_an_answer_after_the_notification_is_finished(self):
        self.check(FINISHED, {"answered": [typed(), assistant("Done."), notification(), assistant("Noted.")]})

    def test_a_meta_marked_compaction_summary_under_a_notification_is_not_judged(self):
        summary = record("user", "This session is being continued", {"isCompactSummary": True, "isMeta": True})
        self.check(NOT_JUDGED, {"meta summary": [typed(), assistant("Done."), summary, notification()]})

    def test_a_compaction_summary_is_not_judged(self):
        self.check(
            NOT_JUDGED,
            {
                "last": [typed(), compact_summary()],
                "under a notification": [typed(), compact_summary(), notification()],
            },
        )

    def test_a_command_local_command_or_shell_echo_record_is_not_judged(self):
        self.check(
            NOT_JUDGED,
            {
                tag: [typed(), assistant("Done."), record("user", f"{tag}x")]
                for tag in (
                    "<command-name>",
                    "<command-message>",
                    "<local-command-stdout>",
                    "<bash-input>",
                    "<bash-stdout>",
                    "<bash-stderr>",
                )
            },
        )

    def test_a_tagged_record_marked_meta_is_not_judged(self):
        self.check(NOT_JUDGED, {"meta": [assistant("Done."), record("user", "<command-name>x", {"isMeta": True})]})

    def test_tagged_and_passed_records_after_end_turn_follow_the_first_untagged_user_record(self):
        done = assistant("Done.")
        tagged = record("user", "<command-name>x")
        self.check(NOT_JUDGED, {"tagged then synthetic": [typed(), done, tagged, synthetic()]})
        self.check(
            CUT_OFF,
            {
                "tagged then notification": [typed(), done, tagged, notification()],
                "notification then synthetic": [typed(), done, notification(), synthetic()],
            },
        )

    def test_a_user_record_with_empty_content_is_not_judged(self):
        self.check(
            NOT_JUDGED,
            {
                label: [typed(), assistant("Done."), record("user", content)]
                for label, content in {"empty string": "", "empty list": []}.items()
            },
        )

    def test_a_synthetic_reply_after_end_turn_is_not_judged(self):
        self.check(NOT_JUDGED, {"synthetic": [typed(), assistant("Done."), synthetic()]})

    def test_an_end_turn_with_no_text_is_not_judged(self):
        self.check(NOT_JUDGED, {"empty": [typed(), assistant("  ")], "no blocks": [typed(), assistant()]})

    def test_a_torn_line_after_the_decided_record_is_not_judged(self):
        done = assistant("Done.")
        self.check(NOT_JUDGED, {"torn": [typed(), done, '{"type": "assi']})
        self.assertEqual(done["uuid"], self.judge(typed(), done, '{"type": "assi').uuid)

    def test_a_torn_line_before_the_decided_record_is_ignored(self):
        self.check(FINISHED, {"torn": ['{"type": "assi', typed(), assistant("Done.")]})

    def test_a_missing_or_empty_transcript_is_not_judged(self):
        (self.root / "empty.jsonl").write_text("")
        for label, path in {
            "missing": self.root / "gone.jsonl",
            "empty": self.root / "empty.jsonl",
            "no path": None,
        }.items():
            with self.subTest(label):
                self.assertEqual(cut_off_turn.NOT_JUDGED_TURN, cut_off_turn.judge_last_turn(path))

    def test_a_record_with_no_uuid_is_not_judged(self):
        last = assistant("Done.")
        del last["uuid"]
        self.assertEqual(cut_off_turn.NOT_JUDGED_TURN, self.judge(typed(), last))

    def test_sidechain_records_are_left_out(self):
        side = assistant(calls=[("b1", "Bash")], stop="tool_use", extra={"isSidechain": True})
        self.check(FINISHED, {"sidechain": [typed(), assistant("Done."), side]})
        prompt = typed()
        kept = cut_off_turn.read_tail([json.dumps(side), json.dumps(prompt), ""])
        self.assertEqual([prompt["uuid"]], [kept_record["uuid"] for kept_record in kept])
        side_end = assistant("Side done.", extra={"isSidechain": True})
        self.check(
            CUT_OFF,
            {"sidechain end_turn after": [typed(), assistant(calls=[("b1", "Bash")], stop="tool_use"), side_end]},
        )

    def test_the_uuid_is_the_last_conversation_records(self):
        last = notification()
        turn = self.judge(typed(), assistant("Done."), last, {"type": "system", "uuid": "s9"})
        self.assertEqual(cut_off_turn.LastTurn(CUT_OFF, last["uuid"]), turn)


if __name__ == "__main__":
    unittest.main()

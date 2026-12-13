"""Tests for lib/transcript_waste.py: the mechanical waste moments of a transcript."""

import json
import pathlib
import sys
import tempfile
import unittest

from toolkit_paths import LIB_DIR

sys.path.insert(0, str(LIB_DIR))
import transcript_pages
import transcript_time
import transcript_waste as waste

SYNTHETIC_USAGE = {"input_tokens": 10, "cache_read_input_tokens": 100}
STORED = "<persisted-output>\nOutput too large. Full output saved to: /h/tool-results/x.txt\n"


def stamp(second):
    return f"2026-11-29T10:{second // 60:02d}:{second % 60:02d}.000Z"


def call(call_id, command, second, name="Bash", request=None, cwd=None, usage=None, **tool_input):
    tool_input = {"command": command, **tool_input} if name == "Bash" else tool_input
    message = {"role": "assistant", "content": [{"type": "tool_use", "id": call_id, "name": name, "input": tool_input}]}
    if usage:
        message["usage"] = usage
    row = {
        "type": "assistant",
        "timestamp": stamp(second),
        "requestId": request or f"req-{call_id}",
        "message": message,
    }
    if cwd:
        row["cwd"] = cwd
    return row


def result(call_id, text, second, error=False):
    block = {"type": "tool_result", "tool_use_id": call_id, "content": text, "is_error": error}
    return {"type": "user", "timestamp": stamp(second), "message": {"role": "user", "content": [block]}}


def pair(call_id, command, text, second, error=False, **extra):
    return [call(call_id, command, second, **extra), result(call_id, text, second + 1, error)]


def user_text(text, second):
    return {"type": "user", "timestamp": stamp(second), "message": {"role": "user", "content": text}}


def report(agent, text):
    return f'<agent-message from="{agent}">{text}</agent-message>'


def notification(agent):
    return f"<task-notification><task-id>{agent}</task-id><status>completed</status></task-notification>"


def queue_copy(content, second):
    return {"type": "queue-operation", "operation": "enqueue", "timestamp": stamp(second), "content": content}


class WasteCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.count = 0

    def scan(self, rows, window=transcript_pages.OPEN_WINDOW):
        self.count += 1
        file = pathlib.Path(self.tmp.name) / f"t{self.count}.jsonl"
        file.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        return waste.transcript_moments(file, window)

    def moments(self, rows, kind=None, **kwargs):
        found = self.scan(rows, **kwargs).moments
        return [moment for moment in found if kind is None or moment.kind == kind]


class RepeatTests(WasteCase):
    def test_identical_triple_is_one_moment(self):
        rows = [*pair("a", "ls", "same", 0), *pair("b", "ls", "same", 2), *pair("c", "ls", "same", 4)]
        found = self.moments(rows, waste.REPEAT)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].rows, (1, 2, 3, 4, 5, 6))

    def test_changed_result_and_x_y_x_are_none(self):
        changed = [*pair("a", "ls", "one", 0), *pair("b", "ls", "two", 2)]
        self.assertEqual(self.moments(changed, waste.REPEAT), [])
        x_y_x = [*pair("a", "ls", "same", 0), *pair("b", "pwd", "other", 2), *pair("c", "ls", "same", 4)]
        self.assertEqual(self.moments(x_y_x, waste.REPEAT), [])

    def test_an_edit_between_is_said_in_the_detail(self):
        edit = pair("e", "", "ok", 2, name="Edit", file_path="/f")
        rows = [*pair("a", "ls", "same", 0), *edit, *pair("b", "ls", "same", 4)]
        found = self.moments(rows, waste.REPEAT)
        self.assertEqual(len(found), 1)
        self.assertIn("an edit stands between", found[0].detail)

    def test_a_repeat_with_no_edit_between_ends_without_a_semicolon(self):
        rows = [*pair("a", "ls", "same", 0), *pair("b", "ls", "same", 2)]
        found = self.moments(rows, waste.REPEAT)
        self.assertEqual(found[0].detail, "2 calls, one result")

    def test_equal_consecutive_writes_are_a_repeat(self):
        rows = [
            row
            for number in range(3)
            for row in pair(f"w{number}", "", "ok", number * 2, name="Write", file_path="/f", content="x")
        ]
        found = self.moments(rows, waste.REPEAT)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].rows, (1, 2, 3, 4, 5, 6))

    def test_a_blob_copy_of_a_call_makes_no_repeat(self):
        rows = [*pair("a", "ls", "same", 0), {**call("a", "ls", 3), "type": "api-request-blob"}]
        self.assertEqual(self.moments(rows, waste.REPEAT), [])

    def test_one_error_text_and_one_success_line_are_no_repeat(self):
        errors = [row for number in range(4) for row in pair(f"e{number}", f"cmd{number}", "boom", number * 2, True)]
        self.assertEqual(self.moments(errors, waste.REPEAT), [])
        edits = [
            row
            for number in range(3)
            for row in pair(f"w{number}", "", "File updated", number * 2, name="Edit", file_path=f"/f{number}")
        ]
        self.assertEqual(self.moments(edits, waste.REPEAT), [])


class FailedPollTests(WasteCase):
    def test_a_failed_call_with_and_without_a_retry(self):
        retried = [*pair("a", "make", "Exit code 2\nbad", 0, True), *pair("b", "make", "fine", 2)]
        found = self.moments(retried, waste.FAILED)
        self.assertEqual(len(found), 1)
        self.assertIn("exit 2", found[0].detail)
        self.assertIn("retry at #3 succeeded", found[0].detail)
        alone = self.moments(pair("a", "make", "Exit code 2\nbad", 0, True), waste.FAILED)
        self.assertIn("no retry", alone[0].detail)

    def test_a_poll_and_an_edit_that_breaks_it(self):
        rows = [*pair("a", "free -m", "1", 0), *pair("b", "free -m", "2", 30), *pair("c", "free -m", "3", 60)]
        found = self.moments(rows, waste.POLL)
        self.assertEqual(len(found), 1)
        edit = pair("e", "", "ok", 40, name="Edit", file_path="/f")
        broken = [*rows[:4], *edit, *rows[4:]]
        self.assertEqual(self.moments(broken, waste.POLL), [])

    def test_a_poll_of_failing_calls_with_changing_output_is_a_poll(self):
        rows = [
            row
            for number, name in enumerate("abc")
            for row in pair(name, "test -f x", f"Exit code 1\n{name}", number * 30, True)
        ]
        found = self.moments(rows, waste.POLL)
        self.assertEqual(len(found), 1)

    def test_a_gap_of_120_seconds_is_a_poll_and_121_is_not(self):
        for gap, expected in ((120, 1), (121, 0)):
            with self.subTest(gap=gap):
                rows = [
                    *pair("a", "free -m", "1", 0),
                    *pair("b", "free -m", "2", gap),
                    *pair("c", "free -m", "3", 2 * gap),
                ]
                self.assertEqual(len(self.moments(rows, waste.POLL)), expected)

    def test_changing_image_results_are_no_repeat(self):
        def image_result(call_id, data, second):
            image = {"type": "image", "source": {"type": "base64", "data": data}}
            block = {"type": "tool_result", "tool_use_id": call_id, "content": [image], "is_error": False}
            return {"type": "user", "timestamp": stamp(second), "message": {"role": "user", "content": [block]}}

        rows = [call("a", "shot", 0), image_result("a", "AAA", 1), call("b", "shot", 2), image_result("b", "BBB", 3)]
        self.assertEqual(self.moments(rows, waste.REPEAT), [])

    def test_a_sleep_inside_a_compound_command_is_a_poll(self):
        found = self.moments(pair("a", "sleep 5 && ls", "x", 0), waste.POLL)
        self.assertEqual(len(found), 1)

    def test_a_sleep_is_found_by_the_command_not_the_text(self):
        cases = {"/bin/sleep 3": 1, "cat > f <<'EOF'\nsleep 5\nEOF": 0}
        for command, expected in cases.items():
            with self.subTest(command=command):
                found = self.moments(pair("a", command, "x", 0), waste.POLL)
                self.assertEqual(len(found), expected)

    def test_a_sleep_that_never_ran_is_no_poll(self):
        denied = pair("a", "sleep 300", "PreToolUse:Bash hook error: too long", 0, True)
        not_started = pair("b", "sleep 300", "The command was not started: x", 4, True)
        self.assertEqual(self.moments(denied, waste.POLL), [])
        self.assertEqual(self.moments(not_started, waste.POLL), [])

    def test_an_interrupted_sleep_is_one_harness_moment_and_no_poll(self):
        interrupted = pair("a", "sleep 300", "[Tool call interrupted: sleep 300]", 0, True)
        self.assertEqual(self.moments(interrupted, waste.POLL), [])
        self.assertEqual(len(self.moments(interrupted, waste.INTERRUPTED)), 1)

    def test_calls_that_never_ran_are_no_poll_run(self):
        texts = [
            "PreToolUse:Bash hook error: one",
            "PreToolUse:Bash hook error: two",
            "PreToolUse:Bash hook error: three",
        ]
        rows = [
            row for number, text in enumerate(texts) for row in pair(f"c{number}", "free -m", text, number * 30, True)
        ]
        self.assertEqual(self.moments(rows, waste.POLL), [])
        self.assertEqual(len(self.moments(rows, waste.FAILED)), 1)

    def test_a_chain_of_same_key_failures_is_one_moment_with_the_retry_named(self):
        failures = [
            row for number in range(3) for row in pair(f"f{number}", "make", "Exit code 2\nbad", number * 2, True)
        ]
        retried = self.moments([*failures, *pair("ok", "make", "fine", 10)], waste.FAILED)
        self.assertEqual(len(retried), 1)
        self.assertEqual(retried[0].rows, (1, 2, 3, 4, 5, 6))
        self.assertIn("3 failures", retried[0].detail)
        self.assertIn("retry at #7 succeeded", retried[0].detail)
        ended = self.moments(failures, waste.FAILED)
        self.assertEqual(len(ended), 1)
        self.assertIn("3 failures", ended[0].detail)
        self.assertIn("no retry", ended[0].detail)


class OversizedRereadTests(WasteCase):
    def test_the_oversized_threshold_and_a_stored_result(self):
        rows = [
            *pair("a", "one", "x" * 20000, 0),
            *pair("b", "two", "x" * 19999, 2),
            *pair("c", "three", STORED + "x" * 20000, 4),
        ]
        found = self.moments(rows, waste.OVERSIZED)
        self.assertEqual([moment.rows for moment in found], [(1, 2)])

    def test_a_result_named_by_persisted_output_path_is_no_oversized_moment(self):
        stored = result("a", "x" * 20000, 1)
        stored["toolUseResult"] = {"persistedOutputPath": "/h/x.txt"}
        self.assertEqual(self.moments([call("a", "one", 0), stored], waste.OVERSIZED), [])

    def test_a_re_read_after_a_compaction_by_read_and_by_sed(self):
        quoted = "sed -n 1,5p 'app/[id]/page.tsx'"
        boundary = {"type": "system", "subtype": "compact_boundary", "timestamp": stamp(10)}
        rows = [
            *pair("a", "", "text", 0, name="Read", file_path="/a.py"),
            *pair("b", quoted, "t", 2, cwd="/w"),
            boundary,
            *pair("c", "", "text", 12, name="Read", file_path="/a.py"),
            *pair("d", quoted, "t", 14, cwd="/w"),
        ]
        found = self.moments(rows, waste.REREAD)
        self.assertEqual([moment.target for moment in found], ["/a.py", quoted])
        self.assertEqual([moment.rows for moment in found], [(6, 7), (8, 9)])

    def test_one_call_opening_two_files_is_one_moment_naming_both(self):
        boundary = {"type": "system", "subtype": "compact_boundary", "timestamp": stamp(10)}
        rows = [*pair("a", "cat /a /b", "t", 0), boundary, *pair("b", "cat /a /b", "t", 12)]
        found = self.moments(rows, waste.REREAD)
        self.assertEqual(len(found), 1)
        self.assertIn("/a, /b", found[0].detail)

    def test_the_re_read_bound_is_twenty_requests(self):
        boundary = {"type": "system", "subtype": "compact_boundary", "timestamp": stamp(10)}
        for texts, expected in ((19, 1), (20, 0)):
            fillers = [
                {
                    "type": "assistant",
                    "timestamp": stamp(11),
                    "requestId": f"t{number}",
                    "message": {"role": "assistant", "content": [{"type": "text", "text": "hi"}]},
                }
                for number in range(texts)
            ]
            rows = [
                *pair("a", "", "text", 0, name="Read", file_path="/a.py"),
                boundary,
                *fillers,
                *pair("b", "", "text", 30, name="Read", file_path="/a.py"),
            ]
            found = self.moments(rows, waste.REREAD)
            self.assertEqual(len(found), expected, texts)

    def test_a_denied_read_opens_no_file_so_the_real_re_read_after_it_is_the_one(self):
        boundary = {"type": "system", "subtype": "compact_boundary", "timestamp": stamp(10)}
        rows = [
            *pair("a", "", "text", 0, name="Read", file_path="/a.py"),
            boundary,
            *pair("b", "", "PreToolUse:Read hook error: blocked", 12, True, name="Read", file_path="/a.py"),
            *pair("c", "", "text", 14, name="Read", file_path="/a.py"),
        ]
        found = self.moments(rows, waste.REREAD)
        self.assertEqual([moment.rows for moment in found], [(6, 7)])

    def test_a_read_refused_as_too_large_opens_no_file(self):
        boundary = {"type": "system", "subtype": "compact_boundary", "timestamp": stamp(10)}
        rows = [
            *pair("a", "", "text", 0, name="Read", file_path="/f"),
            boundary,
            *pair("b", "", "File content (30000 tokens) exceeds the maximum", 12, True, name="Read", file_path="/f"),
            *pair("c", "", "text", 14, name="Read", file_path="/f", offset=5),
        ]
        found = self.moments(rows, waste.REREAD)
        self.assertEqual([moment.rows for moment in found], [(6, 7)])

    def test_a_read_with_an_exit_code_error_still_opens_the_file(self):
        boundary = {"type": "system", "subtype": "compact_boundary", "timestamp": stamp(10)}
        rows = [*pair("a", "cat /a.py", "t", 0), boundary, *pair("b", "cat /a.py", "Exit code 1\nno", 12, True)]
        found = self.moments(rows, waste.REREAD)
        self.assertEqual(len(found), 1)

    def test_the_scan_counts_the_lines_not_read_and_leaves_a_torn_last_line_out(self):
        file = pathlib.Path(self.tmp.name) / "torn.jsonl"
        good = json.dumps(call("a", "ls", 0)) + "\n"
        file.write_text(good + "not json\n" + "[1]\n" + good + '{"type": "user"', encoding="utf-8")
        scan = waste.transcript_moments(file, transcript_pages.OPEN_WINDOW)
        self.assertEqual(scan.unread_lines, 2)


class DeliveryTests(WasteCase):
    def test_a_report_with_a_notification_and_queue_copies_is_one_harness_moment(self):
        text = report("a1", "done")
        rows = [user_text(text, 0), queue_copy(text, 1), queue_copy(text, 2), user_text(notification("a1"), 3)]
        found = self.moments(rows, waste.DELIVERY)
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].harness)
        self.assertEqual(found[0].rows, (1, 4))
        self.assertIn("#2, #3", found[0].detail)

    def test_queue_copies_that_stand_before_the_report_are_named_too(self):
        text = report("a1", "done")
        dequeue = {"type": "queue-operation", "operation": "dequeue", "timestamp": stamp(1)}
        queued_note = {
            "type": "attachment",
            "timestamp": stamp(6),
            "attachment": {"type": "queued_command", "prompt": notification("a1")},
        }
        rows = [
            queue_copy(text, 0),
            dequeue,
            queue_copy(notification("a1"), 2),
            user_text(text, 3),
            {**queue_copy(notification("a1"), 5), "operation": "remove"},
            queued_note,
        ]
        found = self.moments(rows, waste.DELIVERY)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].rows, (4, 6))
        self.assertIn("#1, #3, #5", found[0].detail)

    def test_a_queue_copy_of_the_report_before_stays_with_that_report(self):
        first = report("a1", "one")
        second = report("a1", "two")
        rows = [
            user_text(first, 0),
            user_text(notification("a1"), 1),
            queue_copy(second, 2),
            user_text(second, 3),
            user_text(notification("a1"), 4),
        ]
        found = self.moments(rows, waste.DELIVERY)
        self.assertEqual([moment.rows for moment in found], [(1, 2), (4, 5)])
        self.assertNotIn("queue copies", found[0].detail)
        self.assertIn("#3", found[1].detail)

    def test_two_equal_reports_are_one_toolkit_moment(self):
        text = report("a1", "done")
        found = self.moments([user_text(text, 0), user_text(text, 1)], waste.DELIVERY)
        self.assertEqual(len(found), 1)
        self.assertFalse(found[0].harness)

    def test_a_notification_after_two_equal_reports_is_named_in_the_one_moment(self):
        text = report("a1", "done")
        rows = [user_text(text, 0), user_text(text, 1), user_text(notification("a1"), 2)]
        found = self.moments(rows, waste.DELIVERY)
        self.assertEqual(len(found), 1)
        self.assertFalse(found[0].harness)
        self.assertIn("notification at #3", found[0].detail)

    def test_one_report_with_queue_copies_only_is_none(self):
        text = report("a1", "done")
        self.assertEqual(self.moments([user_text(text, 0), queue_copy(text, 1)], waste.DELIVERY), [])


class CostWindowHarnessTests(WasteCase):
    def test_a_request_over_several_rows_counts_its_usage_once(self):
        rows = [
            call("a", "ls", 0, request="R", usage=SYNTHETIC_USAGE),
            result("a", "same", 1),
            call("b", "ls", 2, request="R", usage=SYNTHETIC_USAGE),
            result("b", "same", 3),
        ]
        found = self.moments(rows, waste.REPEAT)
        self.assertEqual(found[0].request_usage["input_tokens"], 10)
        self.assertEqual(found[0].request_usage["cache_read_input_tokens"], 100)

    def test_a_row_outside_the_window_makes_no_moment(self):
        rows = [*pair("a", "ls", "same", 0), *pair("b", "ls", "same", 2)]
        since = transcript_time.epoch_of_timestamp(stamp(30))
        window = transcript_pages.Window(since, None)
        scan = self.scan(rows, window)
        self.assertTrue(scan.opened)
        self.assertEqual(scan.moments, [])

    def test_the_harness_kinds_are_marked_and_a_hook_denial_is_not(self):
        reference = {
            "type": "attachment",
            "timestamp": stamp(20),
            "attachment": {"type": "compact_file_reference", "filename": "/a", "displayPath": "a"},
        }
        rows = [
            *pair("a", "c1", "The command was not started: x", 0, True),
            *pair("b", "c2", "Blocked, so auto mode cannot determine the safety of x", 2, True),
            *pair("c", "c3", "[Request interrupted by user for tool use]", 4, True),
            *pair("d", "c4", "PreToolUse:Bash hook error: so the command was not started.", 6, True),
            *pair("e", "c5", "Exit code 1\nso auto mode cannot determine the safety of x", 8, True),
            *pair("f", "c6", "[Tool call interrupted: c6]", 10, True),
            *pair("g", "c7", "The server-side auto mode classifier gave no verdict for c7", 12, True),
            reference,
            {**reference, "timestamp": stamp(21)},
        ]
        found = self.moments(rows)
        harness = sorted(moment.kind for moment in found if moment.harness)
        toolkit = sorted(moment.detail for moment in found if not moment.harness)
        self.assertEqual(
            harness,
            sorted(
                [
                    waste.NOT_STARTED,
                    waste.NO_VERDICT,
                    waste.INTERRUPTED,
                    waste.NO_VERDICT,
                    waste.INTERRUPTED,
                    waste.COMPACT_FILE_REFERENCE,
                ]
            ),
        )
        self.assertEqual(len(toolkit), 2)
        self.assertTrue(toolkit[0].startswith("exit 1") and toolkit[1].startswith("hook denial"))

    def test_file_references_between_requests_of_one_compaction_are_one_moment(self):
        reference = {
            "type": "attachment",
            "timestamp": stamp(20),
            "attachment": {"type": "compact_file_reference", "filename": "/a", "displayPath": "a"},
        }
        boundary = {"type": "system", "subtype": "compact_boundary", "timestamp": stamp(10)}
        rows = [boundary, reference, *pair("a", "ls", "x", 22), {**reference, "timestamp": stamp(30)}]
        found = self.moments(rows, waste.COMPACT_FILE_REFERENCE)
        self.assertEqual(len(found), 1)

    def test_an_interrupt_text_row_next_to_its_result_is_one_moment(self):
        rows = [
            *pair("c", "c3", "[Request interrupted by user for tool use]", 4, True),
            user_text("[Request interrupted by user for tool use]", 6),
        ]
        found = self.moments(rows, waste.INTERRUPTED)
        self.assertEqual(len(found), 1)

    def test_a_lone_interrupt_text_row_is_a_moment_that_costs_its_text(self):
        text = "[Request interrupted by user for tool use]"
        found = self.moments([user_text(text, 0)], waste.INTERRUPTED)
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].harness)
        self.assertEqual(found[0].item_chars, len(text))
        self.assertIn("no call result", found[0].detail)


if __name__ == "__main__":
    unittest.main()

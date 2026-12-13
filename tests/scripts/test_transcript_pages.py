"""Tests for lib/transcript_pages.py: the uncut text pages of a transcript."""

import hashlib
import json
import re
import sys
import unittest

from toolkit_paths import LIB_DIR

sys.path.insert(0, str(LIB_DIR))
import transcript_pages as pages
import transcript_time

STAMP = "2026-11-29T10:00:00.000Z"
PERSISTED = (
    "<persisted-output>\n<artifact-content-authored-by-others/>\nOutput too large (12.3KB). Full output "
    "saved to: /home/u/.claude/projects/-p/S/tool-results/{name}\n\nPreview (first 2KB):\nsome words"
)


def rows_bytes(*rows):
    return "".join(json.dumps(row) + "\n" for row in rows).encode("utf-8")


def line_of(row):
    return json.dumps(row).encode("utf-8")


def user(text, stamp=STAMP, **extra):
    row = {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": text}}
    row.update(extra)
    return row


def assistant(*blocks, stamp=STAMP, **message):
    return {
        "type": "assistant",
        "timestamp": stamp,
        "message": {"role": "assistant", "content": list(blocks), **message},
    }


def result_row(content, **extra):
    row = {
        "type": "user",
        "timestamp": STAMP,
        "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": content}]},
    }
    row.update(extra)
    return row


def stored_files(files):
    return lambda name: files.get(name)


def stamp_at(second):
    return f"2026-11-29T10:00:{second:02d}.000Z"


class PageTests(unittest.TestCase):
    def test_pages_join_to_the_text_and_obey_both_limits(self):
        text = ("\U0001f600" * 10 + "\n") * 3000 + "z" * 70000
        bodies = pages.plain_rendering(text).bodies()
        self.assertEqual("".join(bodies), text)
        for body in bodies:
            self.assertLessEqual(len(body), pages.PAGE_CHARS)
            body_bytes = body.encode("utf-8")
            self.assertLessEqual(len(body_bytes), pages.PAGE_BYTES)

    def test_empty_text_has_no_page(self):
        self.assertEqual(pages.plain_rendering("").bodies(), [])

    def test_cut_after_last_newline(self):
        text = ("a" * 100 + "\n") * 400
        first = pages.plain_rendering(text).bodies()[0]
        self.assertEqual(len(first), 101 * 237)
        self.assertGreater(len(first) + 101, pages.PAGE_CHARS, "the cut is at the last newline that fits")

    def test_cut_at_the_limit_when_there_is_no_newline(self):
        first = pages.plain_rendering("z" * 30000).bodies()[0]
        self.assertEqual(len(first), pages.PAGE_CHARS)

    def test_quote_rules(self):
        body = "x" * 10 + "the exact quoted words are right here, ok" + "y" * 10
        self.assertIsNone(pages.check_quote(body, "the exact quoted words are right here, ok"))
        self.assertIn("at least", pages.check_quote(body, "short"))
        self.assertIn("not an exact substring", pages.check_quote(body, "q" * 40))
        self.assertIsNotNone(pages.check_quote(body, ""))
        self.assertIsNone(pages.check_quote("tiny\n", "tiny"))
        self.assertIn("whole body", pages.check_quote("tiny\n", "tin"))
        self.assertIsNone(pages.check_quote("\n", ""), "a body of one newline is quoted by the stripped empty text")
        self.assertEqual(pages.check_quote(body, None), "no quote given")
        self.assertEqual(pages.check_quote("tiny\n", None), "no quote given")

    def test_quote_of_a_long_body_must_come_from_its_last_part(self):
        first_part = "the first part of the page, a quote taken from here"
        last_part = "the last part of the page, a quote taken from here"
        body = first_part + "m" * 5000 + last_part
        self.assertIsNotNone(pages.check_quote(body, first_part))
        self.assertIsNone(pages.check_quote(body, last_part))

    def test_page_bodies_join_to_the_rendered_text(self):
        raw = rows_bytes(*[user(f"line {number} " + "w" * 5000) for number in range(20)])
        rendering = pages.render_transcript(raw)
        bodies = rendering.bodies()
        joined_bodies = "".join(bodies)
        self.assertEqual(joined_bodies, rendering.text)


class EscapeTests(unittest.TestCase):
    def test_escape_rules(self):
        cases = {
            "bell": ("a\x07b", False, "a\\x07b"),
            "newline stays": ("a\nb", False, "a\nb"),
            "tab stays": ("a\tb", False, "a\tb"),
            "carriage return": ("a\rb", False, "a\\x0db"),
            "lone surrogate": ("a\ud800b", False, "a\\ud800b"),
            "low surrogate without undecodable": ("\udc80", False, "\\udc80"),
            "low surrogate as an undecodable byte": ("\udc80", True, "\\x80"),
            "high surrogate with undecodable": ("\ud800", True, "\\ud800"),
        }
        for label, (text, undecodable, expected) in cases.items():
            with self.subTest(label):
                self.assertEqual(pages.escape_text(text, undecodable), expected)

    def test_control_and_surrogate_characters_in_names_are_escaped_and_nothing_raises(self):
        call = {"type": "tool_use", "name": "ba\x1bd", "input": {"k\ud800": "v"}}
        rows = [assistant(call, model="m\x1b[31m"), {"type": "ty\x07pe", "timestamp": STAMP, "x": 1}]
        text = pages.render_transcript(rows_bytes(*rows)).text
        self.assertIn("[tool_use ba\\x1bd]\n", text)
        self.assertIn("k\\ud800: v\n", text)
        self.assertIn("model=m\\x1b[31m", text)
        self.assertIn(f"#2 {STAMP} ty\\x07pe\n", text)
        self.assertNotIn("\x1b", text)


class ConversationTests(unittest.TestCase):
    def test_user_text_and_result_print_whole(self):
        big = "r" * 50000
        result_stamp = stamp_at(1)
        raw = rows_bytes(user("hello there"), result_row(big, timestamp=result_stamp))
        rendering = pages.render_transcript(raw)
        self.assertIn("hello there", rendering.text)
        self.assertIn(big, rendering.text)
        self.assertEqual(len(rendering.spans), 4)
        bodies = rendering.bodies()
        joined_bodies = "".join(bodies)
        self.assertEqual(joined_bodies, rendering.text)

    def test_thinking_signature_dropped(self):
        thought = {"type": "thinking", "thinking": "pondering hard", "signature": "SIGSIGSIG" * 20}
        row = assistant(thought)
        raw = rows_bytes(row)
        rendering = pages.render_transcript(raw)
        self.assertIn("pondering hard", rendering.text)
        self.assertNotIn("SIGSIG", rendering.text)
        self.assertEqual(rendering.left_out["signature"], [1, 180])

    def test_left_out_counts_rows_and_bytes_per_kind(self):
        thought = {"type": "thinking", "thinking": "t", "signature": "S" * 100}
        row = assistant(thought, thought)
        raw = rows_bytes(row)
        rendering = pages.render_transcript(raw)
        self.assertEqual(rendering.left_out["signature"], [1, 200], "two signatures in one row count one row")

    def test_signature_bytes_are_utf8_bytes_not_characters(self):
        thought = {"type": "thinking", "thinking": "t", "signature": "é" * 10}
        row = assistant(thought)
        raw = rows_bytes(row)
        rendering = pages.render_transcript(raw)
        self.assertEqual(rendering.left_out["signature"], [1, 20])

    def test_usage_is_counted(self):
        row = assistant({"type": "text", "text": "hi"}, usage={"input_tokens": 5})
        raw = rows_bytes(row)
        rendering = pages.render_transcript(raw)
        self.assertEqual(rendering.left_out["usage"], [1, 19])

    def test_tool_use_input_prints_one_line_per_key(self):
        call = {"type": "tool_use", "name": "Bash", "input": {"command": "ls -la", "description": "list"}}
        row = assistant(call)
        raw = rows_bytes(row)
        text = pages.render_transcript(raw).text
        self.assertIn("[tool_use Bash]\ncommand: ls -la\ndescription: list\n", text)

    def test_tool_use_input_keeps_a_base64_key_that_is_model_text(self):
        call = {"type": "tool_use", "name": "T", "input": {"opts": {"base64": "this is model text not an image"}}}
        row = assistant(call)
        raw = rows_bytes(row)
        text = pages.render_transcript(raw).text
        self.assertIn("this is model text not an image", text)

    def test_error_result_is_marked(self):
        row = result_row("boom")
        row["message"]["content"][0]["is_error"] = True
        text = pages.render_transcript(rows_bytes(row)).text
        self.assertIn("[tool_result is_error]\nboom\n", text)

    def test_header_flags(self):
        row = assistant({"type": "text", "text": "x"}, model="m1")
        row.update({"isMeta": True, "isCompactSummary": True, "isSidechain": True})
        text = pages.render_transcript(rows_bytes(row)).text
        self.assertTrue(text.startswith(f"#1 {STAMP} assistant [meta] [compact-summary] [sidechain] model=m1\n"))

    def test_malformed_line_is_kind_malformed_and_prints_raw(self):
        text = pages.render_transcript(b"{broken\n").text
        self.assertEqual(text, "#1 - malformed\n{broken\n")

    def test_last_line_without_newline_is_unfinished_even_when_it_parses(self):
        raw = rows_bytes(user("a")) + json.dumps(user("b")).encode("utf-8")
        text = pages.render_transcript(raw).text
        self.assertIn(f"#2 {STAMP} unfinished\n", text)
        self.assertIn('"content": "b"', text)

    def test_unknown_row_kind_prints_as_json(self):
        text = pages.render_transcript(rows_bytes({"type": "strange-kind", "timestamp": STAMP, "x": 1})).text
        self.assertIn(f"#1 {STAMP} strange-kind\n", text)
        self.assertIn('"x": 1', text)

    def test_empty_body_row_has_no_ref(self):
        row = assistant()
        raw = rows_bytes(row)
        rendering = pages.render_transcript(raw)
        self.assertEqual(rendering.blocks, {})
        self.assertEqual(rendering.text, f"#1 {STAMP} assistant\n")


class ImageTests(unittest.TestCase):
    def test_image_is_named_with_its_size(self):
        row = user([{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAAA" * 100}}])
        text = pages.render_transcript(rows_bytes(row)).text
        self.assertIn("[image image/png, 300 bytes, not printed]", text)
        self.assertNotIn("AAAA" * 100, text)

    def test_url_image_keeps_its_url(self):
        row = user([{"type": "image", "source": {"type": "url", "url": "http://x.test/y.png"}}])
        raw = rows_bytes(row)
        text = pages.render_transcript(raw).text
        self.assertIn("http://x.test/y.png", text)

    def test_image_in_a_tool_result_is_named(self):
        image = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAAA" * 100}}
        row = result_row([image])
        raw = rows_bytes(row)
        text = pages.render_transcript(raw).text
        self.assertIn("[image image/png, 300 bytes, not printed]", text)
        self.assertNotIn("AAAA" * 100, text)

    def test_image_in_a_tool_use_result_prints_no_base64(self):
        row = result_row("", toolUseResult={"type": "image", "file": {"base64": "AAAA" * 100}})
        text = pages.render_transcript(rows_bytes(row)).text
        self.assertIn("[unknown media type, 300 bytes, not printed]", text)
        self.assertNotIn("AAAA" * 100, text)


class HarnessCopyTests(unittest.TestCase):
    def test_tool_use_result_with_text_nowhere_else_prints(self):
        row = result_row("", toolUseResult={"stdout": "only here"})
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertIn('[toolUseResult]\n{"stdout": "only here"}\n', rendering.text)
        self.assertNotIn("toolUseResult copy", rendering.left_out)

    def test_tool_use_result_beside_a_printed_result_is_counted_as_a_copy(self):
        row = result_row("same text", toolUseResult="same text")
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertNotIn("[toolUseResult]", rendering.text)
        self.assertEqual(rendering.left_out["toolUseResult copy"], [1, len('"same text"')])

    def test_persisted_result_prints_its_stored_file_and_counts_the_copy(self):
        row = result_row(PERSISTED.format(name="abc.txt"), toolUseResult={"stdout": "x"})
        rendering = pages.render_transcript(rows_bytes(row), stored_text=stored_files({"abc.txt": "STORED BODY"}))
        self.assertIn("[stored result abc.txt]\nSTORED BODY\n", rendering.text)
        self.assertNotIn("[toolUseResult]", rendering.text)
        self.assertEqual(rendering.left_out["toolUseResult copy"], [1, len('{"stdout": "x"}')])
        self.assertEqual(rendering.named_stored, {"abc.txt"})

    def test_persisted_result_with_a_missing_file_is_named_and_the_tool_use_result_prints(self):
        row = result_row(PERSISTED.format(name="abc.txt"), toolUseResult={"stdout": "x"})
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertIn("[stored result abc.txt is not in the tool-results folders of this session]\n", rendering.text)
        self.assertIn('[toolUseResult]\n{"stdout": "x"}\n', rendering.text)
        self.assertNotIn("toolUseResult copy", rendering.left_out)

    def test_persisted_result_without_a_tool_use_result_still_prints_its_file(self):
        row = result_row(PERSISTED.format(name="abc.txt"))
        rendering = pages.render_transcript(rows_bytes(row), stored_text=stored_files({"abc.txt": "STORED BODY"}))
        self.assertIn("[stored result abc.txt]\nSTORED BODY\n", rendering.text)

    def test_two_persisted_paths_in_one_text_name_the_first_only(self):
        content = PERSISTED.format(name="found.txt") + "\n" + PERSISTED.format(name="gone.txt")
        row = result_row(content, toolUseResult={"stdout": "x"})
        rendering = pages.render_transcript(rows_bytes(row), stored_text=stored_files({"found.txt": "FOUND BODY"}))
        self.assertIn("[stored result found.txt]\nFOUND BODY\n", rendering.text)
        self.assertNotIn("[stored result gone.txt", rendering.text)
        self.assertEqual(rendering.named_stored, {"found.txt"})

    def test_stored_file_named_by_the_tool_use_result_path(self):
        row = result_row("", toolUseResult={"persistedOutputPath": "/x/tool-results/viaresult.txt"})
        rendering = pages.render_transcript(rows_bytes(row), stored_text=stored_files({"viaresult.txt": "VIA BODY"}))
        self.assertIn("[stored result viaresult.txt]\nVIA BODY\n", rendering.text)
        self.assertEqual(rendering.named_stored, {"viaresult.txt"})

    def test_stored_name_that_leaves_the_tool_results_folder_is_never_looked_up(self):
        unsafe = ["../escape.txt", "/etc/passwd", "a/../../up.txt", "."]
        for name in unsafe:
            shapes = {
                "persisted result": result_row(PERSISTED.format(name=name), toolUseResult={"stdout": "x"}),
                "result path": result_row("", toolUseResult={"persistedOutputPath": f"/x/tool-results/{name}"}),
            }
            for shape, row in shapes.items():
                with self.subTest(name=name, shape=shape):
                    looked_up = []
                    reader = self.recording_reader(looked_up)
                    rendering = pages.render_transcript(rows_bytes(row), stored_text=reader)
                    self.assertEqual(looked_up, [])
                    self.assertEqual(rendering.named_stored, set())
                    self.assertNotIn("STORED TEXT", rendering.text)
                    self.assertIn(
                        '[toolUseResult]\n{"stdout": "x"}\n' if shape == "persisted result" else "[toolUseResult]\n",
                        rendering.text,
                    )

    @staticmethod
    def recording_reader(looked_up):
        def reader(stored_name):
            looked_up.append(stored_name)
            return "STORED TEXT"

        return reader

    def test_nested_stored_file_is_named_by_its_path_below_tool_results(self):
        row = result_row(PERSISTED.format(name="sub/name.txt"))
        rendering = pages.render_transcript(rows_bytes(row), stored_text=stored_files({"sub/name.txt": "NESTED"}))
        self.assertIn("[stored result sub/name.txt]\nNESTED\n", rendering.text)
        self.assertEqual(rendering.named_stored, {"sub/name.txt"})


class ImageAndPartExtrasTests(unittest.TestCase):
    LONG = "extra field words " * 6

    def test_image_item_and_tool_result_parts_print_their_other_fields(self):
        image = {"type": "image", "source": {"type": "url", "url": "http://x.test/y.png"}, "note": self.LONG}
        text_part = {"type": "text", "text": "part words", "note": self.LONG}
        cases = {
            "image item": user([image]),
            "image part": result_row([image]),
            "text part": result_row([text_part]),
        }
        for label, row in cases.items():
            with self.subTest(label):
                rendering = pages.render_transcript(rows_bytes(row))
                self.assertIn(f"note: {self.LONG}", rendering.text, label)


class AttachmentTests(unittest.TestCase):
    def test_rendered_text_prints_whole_under_both_keys(self):
        cases = {
            "rendered": ({"rendered": [{"content": "rendered words"}]}, "rendered words\n"),
            "renderedInHumanTurn": ({"renderedInHumanTurn": ["human turn words"]}, "human turn words\n"),
        }
        for key, (fields, expected) in cases.items():
            with self.subTest(key):
                row = {"type": "attachment", "timestamp": STAMP, "attachment": {"type": "hook"}, **fields}
                text = pages.render_transcript(rows_bytes(row)).text
                self.assertIn(expected, text)

    def test_attachment_string_equal_to_a_printed_text_is_counted_as_a_copy(self):
        copy = "the copy of rendered text"
        row = {
            "type": "attachment",
            "timestamp": STAMP,
            "rendered": [{"content": copy}],
            "attachment": {"type": "hook_success", "content": copy, "toolUseID": "abc123"},
        }
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertEqual(rendering.text.count(copy), 1)
        self.assertEqual(rendering.left_out["attachment copy"], [1, len(copy)])
        self.assertEqual(rendering.left_out["ids"], [1, len("abc123")])

    def test_attachment_string_that_rendered_and_no_row_hold_prints(self):
        row = {
            "type": "attachment",
            "timestamp": STAMP,
            "rendered": [{"content": "rendered words"}],
            "attachment": {"type": "hook", "note": "a string that no printed text holds"},
        }
        text = pages.render_transcript(rows_bytes(row)).text
        self.assertIn("rendered words\n", text)
        self.assertIn("note: a string that no printed text holds\n", text)

    def test_raw_copies_of_a_rendered_block_are_left_out(self):
        block = "shared instruction line\n" * 40
        row = {
            "type": "attachment",
            "timestamp": STAMP,
            "rendered": [{"content": block}],
            "attachment": {"type": "instructions", "files": [block[:300], block[100:500]]},
        }
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertEqual(rendering.text.count("shared instruction line"), 40, rendering.text)
        self.assertNotIn("files[0]", rendering.text)
        self.assertEqual(rendering.left_out["attachment copy"], [1, 300 + 400])

    def test_attachment_without_rendered_prints_as_json_and_counts_the_other_fields(self):
        row = {
            "type": "attachment",
            "timestamp": STAMP,
            "attachment": {"type": "x", "text": "hello"},
            "uuid": "U1",
            "note": "n" * 90,
            "count": 3,
        }
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertIn('{"type": "x", "text": "hello"}\n', rendering.text)
        self.assertIn("note: " + "n" * 90 + "\n", rendering.text)
        self.assertEqual(rendering.left_out["ids"], [1, 2])
        self.assertEqual(rendering.left_out["non-text fields"], [1, 1])

    def test_attachment_row_without_attachment_or_rendered_prints_the_whole_record(self):
        row = {"type": "attachment", "timestamp": STAMP, "other": "value"}
        raw = rows_bytes(row)
        text = pages.render_transcript(raw).text
        self.assertIn('"other": "value"', text)


class SilentHookTests(unittest.TestCase):
    def render_hook(self, fields):
        attachment = {"type": "hook_success", "exitCode": 0, **fields}
        row = {"type": "attachment", "timestamp": STAMP, "attachment": attachment}
        return pages.render_transcript(rows_bytes(row))

    def test_a_hook_that_told_the_model_nothing_is_left_out(self):
        for label, fields in {"empty stdout": {"stdout": ""}, "empty object": {"stdout": "{}\n"}}.items():
            with self.subTest(label):
                rendering = self.render_hook({**fields, "command": "quiet-command"})
                self.assertNotIn("quiet-command", rendering.text)
                self.assertIn("silent hook_success", rendering.left_out)

    def test_a_hook_that_said_something_prints(self):
        cases = {
            "nonzero exit": {"exitCode": 1},
            "content": {"content": "said words"},
            "stderr": {"stderr": "said words"},
            "stdout": {"stdout": "said words"},
        }
        for label, fields in cases.items():
            with self.subTest(label):
                rendering = self.render_hook({**fields, "command": "loud-command"})
                self.assertIn("loud-command", rendering.text)
                self.assertNotIn("silent hook_success", rendering.left_out)


class RowFieldTests(unittest.TestCase):
    def test_row_field_prints_when_long_and_held_nowhere(self):
        row = user("hi", wireToolInputs="w" * 70)
        text = pages.render_transcript(rows_bytes(row)).text
        self.assertIn("wireToolInputs: " + "w" * 70 + "\n", text)

    def test_held_row_field_is_a_copy_and_a_short_unheld_one_is_a_short_row_field(self):
        held = "c" * 70
        row = user(held, extra=held, short="short value")
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertEqual(rendering.text.count(held), 1)
        self.assertEqual(rendering.left_out["row field copy"], [1, 70])
        self.assertEqual(rendering.left_out["short row field"], [1, len("short value") + len("user")])

    def test_short_tool_input_and_plan_content_print_at_any_length_when_held_nowhere(self):
        row = user("hi", wireToolInputs={"toolu_1": {"new_string": "tiny edit"}}, planContent="tiny plan text")
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertIn("wireToolInputs.toolu_1.new_string: tiny edit\n", rendering.text)
        self.assertIn("planContent: tiny plan text\n", rendering.text)
        self.assertEqual(rendering.left_out["short row field"], [1, len("user")])
        self.assertNotIn("row field copy", rendering.left_out)

    def test_short_tool_input_held_by_printed_text_is_a_copy(self):
        row = user("hi", wireToolInputs={"toolu_1": {"new_string": "hi"}})
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertNotIn("wireToolInputs", rendering.text)
        self.assertEqual(rendering.left_out["row field copy"], [1, len("hi")])

    def test_short_row_field_is_a_copy_only_when_it_equals_the_printed_text(self):
        equal_row = user("hello there", extra="hello there")
        equal_raw = rows_bytes(equal_row)
        equal = pages.render_transcript(equal_raw)
        self.assertEqual(equal.left_out["row field copy"], [1, len("hello there")])
        self.assertEqual(equal.left_out["short row field"], [1, len("user")])
        for label, printed, field in (
            ("a part of a printed text", "hello there", "there"),
            ("holds a printed text", "hello", "hello there"),
        ):
            with self.subTest(label):
                row = user(printed, extra=field)
                raw = rows_bytes(row)
                rendering = pages.render_transcript(raw)
                self.assertNotIn("row field copy", rendering.left_out, label)
                self.assertEqual(rendering.left_out["short row field"], [1, len(field) + len("user")], label)

    def test_non_string_row_field_is_counted(self):
        row = user("hi", numCols=80)
        raw = rows_bytes(row)
        rendering = pages.render_transcript(raw)
        self.assertEqual(rendering.left_out["non-text fields"], [1, 2])

    def test_message_and_block_ids_are_counted(self):
        block = {"type": "text", "text": "hi", "id": "blk"}
        row = assistant(block, id="msg_01", stop_reason="end_turn")
        raw = rows_bytes(row)
        rendering = pages.render_transcript(raw)
        self.assertEqual(rendering.left_out["ids"], [1, len("msg_01") + len("blk")])
        self.assertEqual(rendering.left_out["short row field"], [1, len("assistant") + len("end_turn")])


META = {
    "cwd": "/home/u/proj",
    "version": "2.1.0",
    "gitBranch": "main",
    "userType": "external",
    "entrypoint": "cli",
    "slug": "calm-owl",
}
META_BYTES = sum(len(value) for value in META.values())


class RowMetadataTests(unittest.TestCase):
    def test_conversation_row_counts_the_unshown_string_metadata(self):
        row = user("hello", **META)
        raw = rows_bytes(row)
        rendering = pages.render_transcript(raw)
        self.assertEqual(rendering.left_out["row metadata"], [1, META_BYTES])
        self.assertNotIn("/home/u/proj", rendering.text)

    def test_attachment_row_counts_the_unshown_string_metadata(self):
        row = {"type": "attachment", "timestamp": STAMP, "attachment": {"type": "note", "text": "hello there"}, **META}
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertEqual(rendering.left_out["row metadata"], [1, META_BYTES])

    def test_system_row_counts_the_unshown_string_metadata(self):
        row = {"type": "system", "timestamp": STAMP, "content": "ok", **META}
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertEqual(rendering.left_out["row metadata"], [1, META_BYTES])

    def test_transport_row_counts_its_metadata_once_in_the_rest_of_the_line(self):
        row = {"type": "custom-title", "timestamp": STAMP, "customTitle": "short", **META}
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertNotIn("row metadata", rendering.left_out)
        self.assertEqual(rendering.left_out["custom-title"], [1, len(line_of(row))])

    def test_a_row_with_no_string_metadata_counts_none(self):
        row = user("hello", isSidechain=False)
        raw = rows_bytes(row)
        rendering = pages.render_transcript(raw)
        self.assertNotIn("row metadata", rendering.left_out)


class TextRowTests(unittest.TestCase):
    def test_system_and_queue_rows_print_every_string_and_count_ids_and_non_text(self):
        system = {
            "type": "system",
            "timestamp": STAMP,
            "content": "ok",
            "level": "info",
            "durationMs": 1234,
            "toolUseID": "abc",
        }
        queue = {"type": "queue-operation", "timestamp": stamp_at(1), "operation": "enqueue", "content": "q"}
        rendering = pages.render_transcript(rows_bytes(system, queue))
        for text in ("content: ok\n", "level: info\n", "operation: enqueue\n", "content: q\n"):
            self.assertIn(text, rendering.text)
        self.assertEqual(rendering.left_out["ids"], [1, 3])
        self.assertEqual(rendering.left_out["non-text fields"], [1, 4])

    def test_keys_that_only_end_like_an_id_are_not_ids(self):
        row = {
            "type": "system",
            "timestamp": STAMP,
            "invalid": "abc",
            "paid": "def",
            "src/grid": "ghi",
            "toolUseID": "T",
            "uuid": "U",
            "foo_id": "F",
        }
        rendering = pages.render_transcript(rows_bytes(row))
        for text in ("invalid: abc\n", "paid: def\n", "src/grid: ghi\n"):
            self.assertIn(text, rendering.text)
        self.assertNotIn("toolUseID", rendering.text)
        self.assertEqual(rendering.left_out["ids"], [1, 3])

    def test_transport_row_prints_long_text_and_counts_the_rest(self):
        long_title = "child of a long worker title (" + "t" * 40 + ")"
        row = {"type": "custom-title", "timestamp": STAMP, "customTitle": long_title, "sessionId": "abc"}
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertIn(f"customTitle: {long_title}\n", rendering.text)
        self.assertEqual(rendering.left_out["custom-title"], [1, len(line_of(row)) - len(long_title)])
        short = {"type": "custom-title", "timestamp": STAMP, "customTitle": "child of x (y)"}
        again = pages.render_transcript(rows_bytes(short))
        self.assertNotIn("child of x (y)", again.text)
        self.assertEqual(again.left_out["custom-title"], [1, len(line_of(short))])

    def test_last_prompt_prints_when_long(self):
        row = {"type": "last-prompt", "timestamp": STAMP, "lastPrompt": "p" * 70}
        raw = rows_bytes(row)
        text = pages.render_transcript(raw).text
        self.assertIn("lastPrompt: " + "p" * 70 + "\n", text)

    def test_hashes_and_digests_of_a_transport_row_are_left_out(self):
        words = "words of the request " * 4
        row = {
            "type": "api-request",
            "timestamp": STAMP,
            "requestDigest": "a1" * 32,
            "prompt": words,
            "shape": {"tail": ["ff" * 32], "shapeHash": "not hex but under a hash key " * 3},
        }
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertIn(words, rendering.text)
        for hidden in ("a1" * 32, "ff" * 32, "not hex but under a hash key"):
            self.assertNotIn(hidden, rendering.text)
        self.assertEqual(rendering.left_out["api-request"], [1, len(line_of(row)) - len(words)])

    def test_transport_string_equal_to_a_printed_text_is_not_printed_again(self):
        words = "the prompt words " * 5
        row = {"type": "api-request", "timestamp": stamp_at(1), "prompt": words}
        words_row = user(words)
        raw = rows_bytes(words_row, row)
        rendering = pages.render_transcript(raw)
        self.assertEqual(rendering.text.count(words), 1)


class RowRuleTests(unittest.TestCase):
    def test_repeated_row_prints_a_pointer_that_names_the_first_row(self):
        raw = rows_bytes(user("dup text"), user("dup text"))
        rendering = pages.render_transcript(raw)
        dup_row = user("dup text")
        dup_line = line_of(dup_row)
        dup_digest = hashlib.sha256(dup_line).hexdigest()
        ref = pages.ref_of(dup_digest)
        pointer = (
            f"[repeat row: same bytes as #1 · user · first line: 'dup text' · 9 characters · ref {ref} · "
            "first printed on page 00001]\n"
        )
        self.assertTrue(rendering.text.endswith(f"#2 {STAMP} user\n{pointer}"))
        self.assertEqual(rendering.blocks[ref], "dup text\n")
        self.assertEqual(
            rendering.left_out,
            {"short row field": [1, len("user")]},
            "only the first row is counted: the repeat adds nothing",
        )

    def test_repeated_transport_row_is_counted_every_time_with_no_pointer(self):
        row = {"type": "mode", "timestamp": STAMP, "mode": "plan"}
        rendering = pages.render_transcript(rows_bytes(row, row))
        self.assertNotIn("repeat row", rendering.text)
        self.assertEqual(rendering.left_out["mode"], [2, 2 * len(line_of(row))])

    def test_block_of_399_characters_prints_twice_and_one_of_400_prints_a_pointer(self):
        cases = {399: 2, 400: 1}
        for size, printed in cases.items():
            with self.subTest(size):
                block = "q" * size
                first_stamp = stamp_at(0)
                second_stamp = stamp_at(1)
                first_row = user(block, first_stamp)
                second_row = user(block, second_stamp)
                raw = rows_bytes(first_row, second_row)
                rendering = pages.render_transcript(raw)
                self.assertEqual(rendering.text.count(block), printed)
                self.assertEqual(pages.REPEAT_MIN_CHARS, 400)

    def test_repeated_block_prints_once_with_pointer(self):
        block = "repeat me please\n" * 40
        first_stamp = stamp_at(0)
        second_stamp = stamp_at(1)
        first_row = user(block, first_stamp)
        second_row = user(block, second_stamp)
        raw = rows_bytes(first_row, second_row)
        rendering = pages.render_transcript(raw)
        digest = pages.text_hash(block)
        ref = pages.ref_of(digest)
        pointer = (
            f"[repeat: first line: 'repeat me please' · {len(block)} characters · text · ref {ref} · "
            "first printed on page 00001]\n"
        )
        self.assertEqual(rendering.text.count("repeat me please"), 41)
        self.assertTrue(rendering.text.endswith(pointer))
        self.assertEqual(rendering.blocks[ref], block)

    def test_pointer_names_the_page_that_holds_the_first_print(self):
        block = "block text\n" * 50
        stamps = [stamp_at(number) for number in range(1, 5)]
        first_row = user("a" * 30000, stamps[0])
        first_block_row = user(block, stamps[1])
        third_row = user("c" * 30000, stamps[2])
        repeat_block_row = user(block, stamps[3])
        raw = rows_bytes(first_row, first_block_row, third_row, repeat_block_row)
        rendering = pages.render_transcript(raw)
        bodies = rendering.bodies()
        match = re.search(r"\[repeat: .*first printed on page (\d+)\]", rendering.text)
        self.assertIsNotNone(match)
        page = int(match.group(1))
        self.assertGreaterEqual(page, 2)
        self.assertIn(block, bodies[page - 1])
        for earlier in bodies[: page - 1]:
            self.assertNotIn("block text", earlier)
        self.assertIn(match.group(0), bodies[-1])
        self.assertLess(page, len(bodies))


class TimeAndWindowTests(unittest.TestCase):
    def test_window_leaves_rows_out_and_counts_them(self):
        old = user("old row", "2026-11-29T08:00:00.000Z")
        new = user("new row", "2026-11-29T12:00:00.000Z")
        window = pages.Window(since=transcript_time.epoch_of_timestamp(STAMP))
        rendering = pages.render_transcript(rows_bytes(old, new), window)
        self.assertNotIn("old row", rendering.text)
        self.assertIn("new row", rendering.text)
        self.assertEqual(rendering.left_out["outside window"], [1, len(line_of(old))])

    def test_row_without_a_timestamp_takes_the_previous_rows_time(self):
        stamp = stamp_at(7)
        stamped_row = user("a", stamp)
        raw = rows_bytes(stamped_row, {"type": "strange", "x": 1})
        rendering = pages.render_transcript(raw)
        self.assertIn(f"#2 {stamp_at(7)} strange\n", rendering.text)

    def test_row_with_a_timestamp_that_does_not_parse_takes_the_previous_rows_time(self):
        window = pages.Window(until=transcript_time.epoch_of_timestamp("2026-11-29T11:00:00.000Z"))
        first_stamp = stamp_at(1)
        last_stamp = stamp_at(3)
        first_row = user("first", first_stamp)
        middle_row = user("middle row", "not-a-time")
        last_row = user("last", last_stamp)
        raw = rows_bytes(first_row, middle_row, {"type": "strange", "timestamp": "not-a-time"}, last_row)
        rendering = pages.render_transcript(raw, window)
        self.assertIn("middle row", rendering.text)
        self.assertIn(f"#2 {stamp_at(1)} user\n", rendering.text)
        self.assertIn(f"#3 {stamp_at(1)} strange\n", rendering.text)
        self.assertNotIn("outside window", rendering.left_out)

    def test_head_row_takes_the_files_first_timestamp_so_until_keeps_it(self):
        head = {"type": "agent-setting", "agentSetting": "a"}
        window = pages.Window(until=transcript_time.epoch_of_timestamp("2026-11-29T11:00:00.000Z"))
        hi_row = user("hi")
        raw = rows_bytes(head, hi_row)
        rendering = pages.render_transcript(raw, window)
        self.assertNotIn("outside window", rendering.left_out)
        self.assertEqual(rendering.left_out["agent-setting"], [1, len(line_of(head))])
        self.assertIn(f"#1 {STAMP} agent-setting\n", rendering.text)

    def test_transcript_wholly_after_until_has_no_page(self):
        window = pages.Window(until=transcript_time.epoch_of_timestamp("2026-11-29T09:00:00.000Z"))
        late_row = user("late")
        raw = rows_bytes(late_row)
        rendering = pages.render_transcript(raw, window)
        self.assertEqual((rendering.text, rendering.spans, rendering.first_time), ("", [], None))
        self.assertEqual(rendering.left_out["outside window"][0], 1)

    def test_first_and_last_time_are_those_of_the_rows_held(self):
        first_stamp = stamp_at(1)
        last_stamp = stamp_at(3)
        first_row = user("a", first_stamp)
        last_row = user("b", last_stamp)
        raw = rows_bytes(first_row, last_row)
        rendering = pages.render_transcript(raw)
        self.assertEqual((rendering.first_time, rendering.last_time), (stamp_at(1), stamp_at(3)))


class RowSpanTests(unittest.TestCase):
    def test_page_inside_a_long_row_names_that_row(self):
        stamp = stamp_at(1)
        short_row = user("hello")
        long_row = user("x" * 60000, stamp)
        raw = rows_bytes(short_row, long_row)
        rendering = pages.render_transcript(raw)
        self.assertEqual(len(rendering.spans), 4)
        self.assertEqual(rendering.row_span(0), (1, 2))
        self.assertEqual(rendering.row_span(1), (2, 2))
        self.assertEqual(rendering.row_span(2), (2, 2))

    def test_page_that_begins_at_a_row_says_that_row(self):
        first = user("a" * 23956)
        stamp = stamp_at(1)
        second = user("b" * 50, stamp)
        raw = rows_bytes(first, second)
        rendering = pages.render_transcript(raw)
        self.assertEqual(rendering.spans[0][1], 23990, "the first row ends exactly where page one ends")
        self.assertEqual(rendering.row_span(0), (1, 1))
        self.assertEqual(rendering.row_span(1), (2, 2))


if __name__ == "__main__":
    unittest.main()

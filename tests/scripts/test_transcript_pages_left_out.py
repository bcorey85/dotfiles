"""Tests for lib/transcript_pages.py: results that only quote the stored mark, and the row kinds left out."""

import sys
import unittest

from toolkit_paths import LIB_DIR

sys.path.insert(0, str(LIB_DIR))
import transcript_pages as pages
from test_transcript_pages import PERSISTED, STAMP, assistant, line_of, result_row, rows_bytes, stored_files, user

QUOTING_TEXT = "grep found the words <persisted-output> and tool-results/x.txt in a log"


def attachment_row(attachment_type, text):
    return {"type": "attachment", "timestamp": STAMP, "attachment": {"type": attachment_type, "text": text}}


class QuotedMarkTests(unittest.TestCase):
    def test_quoting_result_prints_no_stored_line_and_its_text_once(self):
        row = result_row(QUOTING_TEXT, toolUseResult={"stdout": QUOTING_TEXT})
        rendering = pages.render_transcript(rows_bytes(row))
        self.assertNotIn("[stored result", rendering.text)
        self.assertEqual(rendering.text.count(QUOTING_TEXT), 1)
        self.assertEqual(rendering.named_stored, set())

    def test_stored_result_prints_its_file_and_the_missing_file_line(self):
        row = result_row(PERSISTED.format(name="abc.txt"))
        found = pages.render_transcript(rows_bytes(row), stored_text=stored_files({"abc.txt": "STORED BODY"}))
        self.assertIn("[stored result abc.txt]\nSTORED BODY\n", found.text)
        gone = pages.render_transcript(rows_bytes(row))
        self.assertIn("[stored result abc.txt is not in the tool-results folders of this session]\n", gone.text)


class LeftOutKindTests(unittest.TestCase):
    def test_each_left_out_kind_prints_none_of_its_text_and_is_counted(self):
        rows = {
            "api-request-shape": {"type": "api-request-shape", "timestamp": STAMP, "shape": "SHAPE WORDS " * 10},
            "api-request-blob": {"type": "api-request-blob", "timestamp": STAMP, "blob": "BLOB WORDS " * 10},
            "prompt_snapshot": attachment_row("prompt_snapshot", "PROMPT WORDS " * 10),
            "deferred_tools_record": attachment_row("deferred_tools_record", "TOOLS WORDS " * 10),
        }
        for kind, row in rows.items():
            with self.subTest(kind):
                rendering = pages.render_transcript(rows_bytes(row))
                self.assertEqual(rendering.text, f"#1 {STAMP} {row['type']}\n")
                self.assertEqual(rendering.left_out[kind], [1, len(line_of(row))])

    def test_conversation_and_instruction_rows_beside_them_print_whole(self):
        call = {"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}
        rows = [
            user("a plain message"),
            assistant(call),
            result_row("a plain result"),
            user("skill body words", isMeta=True),
            {
                "type": "attachment",
                "timestamp": STAMP,
                "attachment": {"type": "nested_memory"},
                "rendered": [{"content": "claude md words"}],
            },
            {"type": "api-request", "timestamp": STAMP, "prompt": "request prompt words " * 5},
        ]
        text = pages.render_transcript(rows_bytes(*rows)).text
        for expected in (
            "a plain message",
            "command: ls",
            "a plain result",
            "skill body words",
            "claude md words",
            "request prompt words",
        ):
            self.assertIn(expected, text)


if __name__ == "__main__":
    unittest.main()

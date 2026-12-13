"""Tests for lib/reader_compaction.py: prints a compacted reader lost."""

import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

from toolkit_paths import LIB_DIR

sys.path.insert(0, str(LIB_DIR))
import reader_compaction as compaction

SESSION = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
PRINT_A = "0123456789abcdef"
PRINT_B = "fedcba9876543210"


def result_line(print_id):
    block = {"type": "tool_result", "tool_use_id": "t", "content": f"page header print {print_id}\nbody"}
    return json.dumps({"type": "user", "message": {"role": "user", "content": [block]}}).encode()


BOUNDARY = json.dumps({"type": "system", "subtype": "compact_boundary"}).encode()
SUMMARY = json.dumps({"type": "user", "isCompactSummary": True, "message": {"role": "user", "content": "s"}}).encode()
PLAIN = json.dumps({"type": "assistant", "message": {"role": "assistant", "content": []}}).encode()


class FileVerdictTests(unittest.TestCase):
    def test_a_boundary_after_the_result_row_loses_the_print(self):
        verdicts = compaction.file_verdicts([result_line(PRINT_A), PLAIN, BOUNDARY], {PRINT_A})
        self.assertEqual(verdicts, {PRINT_A: compaction.LOST})

    def test_a_summary_row_after_the_result_row_loses_the_print(self):
        verdicts = compaction.file_verdicts([result_line(PRINT_A), SUMMARY], {PRINT_A})
        self.assertEqual(verdicts, {PRINT_A: compaction.LOST})

    def test_a_boundary_before_the_result_row_keeps_the_print(self):
        verdicts = compaction.file_verdicts([BOUNDARY, result_line(PRINT_A)], {PRINT_A})
        self.assertEqual(verdicts, {PRINT_A: compaction.HELD})

    def test_each_print_is_judged_by_its_own_position(self):
        lines = [result_line(PRINT_A), BOUNDARY, result_line(PRINT_B)]
        verdicts = compaction.file_verdicts(lines, {PRINT_A, PRINT_B})
        self.assertEqual(verdicts, {PRINT_A: compaction.LOST, PRINT_B: compaction.HELD})

    def test_an_id_in_a_row_that_is_no_tool_result_is_not_held(self):
        text = json.dumps(
            {
                "type": "assistant",
                "message": {"role": "assistant", "content": [{"type": "text", "text": f"I saw print {PRINT_A}"}]},
            }
        ).encode()
        self.assertEqual(compaction.file_verdicts([text], {PRINT_A}), {})

    def test_lines_that_are_not_json_are_skipped(self):
        verdicts = compaction.file_verdicts(
            [b"{broken tool_result " + PRINT_A.encode(), result_line(PRINT_A)], {PRINT_A}
        )
        self.assertEqual(verdicts, {PRINT_A: compaction.HELD})

    def test_is_compaction_row(self):
        self.assertTrue(compaction.is_compaction_row({"type": "system", "subtype": "compact_boundary"}))
        self.assertTrue(compaction.is_compaction_row({"isCompactSummary": True}))
        self.assertFalse(compaction.is_compaction_row({"type": "system", "subtype": "other"}))
        self.assertFalse(compaction.is_compaction_row({"isCompactSummary": False}))


class LookUpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patch = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": self.tmp.name})
        patch.start()
        self.addCleanup(patch.stop)
        self.project = pathlib.Path(self.tmp.name) / "projects" / "-p"

    def put(self, relative, lines):
        file = self.project / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"\n".join(lines) + b"\n")

    def test_no_session_or_no_transcript_is_not_looked_up(self):
        prints = [{"print_id": PRINT_A, "session": None}, {"print_id": PRINT_B, "session": SESSION}]
        verdicts = compaction.look_up(prints)
        self.assertEqual(verdicts, {PRINT_A: compaction.NOT_LOOKED_UP, PRINT_B: compaction.NOT_LOOKED_UP})

    def test_a_session_with_transcripts_none_of_which_hold_the_print(self):
        self.put(f"{SESSION}.jsonl", [PLAIN])
        verdicts = compaction.look_up([{"print_id": PRINT_A, "session": SESSION}])
        self.assertEqual(verdicts, {PRINT_A: compaction.NO_TRANSCRIPT_HOLDS})

    def test_a_subagent_file_of_the_session_is_looked_in_and_compaction_is_per_file(self):
        self.put(f"{SESSION}.jsonl", [PLAIN, BOUNDARY])
        self.put(f"{SESSION}/subagents/agent-1.jsonl", [result_line(PRINT_A)])
        self.put(f"{SESSION}/subagents/agent-2.jsonl", [result_line(PRINT_B), BOUNDARY])
        prints = [{"print_id": PRINT_A, "session": SESSION}, {"print_id": PRINT_B, "session": SESSION}]
        self.assertEqual(compaction.look_up(prints), {PRINT_A: compaction.HELD, PRINT_B: compaction.LOST})

    def test_a_stale_transcript_is_not_opened_and_the_live_one_judges(self):
        self.put(f"{SESSION}.jsonl", [result_line(PRINT_A), BOUNDARY])
        os.utime(self.project / f"{SESSION}.jsonl", (1000, 1000))
        self.put(f"{SESSION}/subagents/agent-1.jsonl", [result_line(PRINT_A)])
        prints = [{"print_id": PRINT_A, "session": SESSION}]
        self.assertEqual(compaction.look_up(prints), {PRINT_A: compaction.LOST})
        self.assertEqual(compaction.look_up(prints, since_epoch=5000), {PRINT_A: compaction.HELD})

    def test_all_stale_transcripts_hold_nothing(self):
        self.put(f"{SESSION}.jsonl", [result_line(PRINT_A)])
        os.utime(self.project / f"{SESSION}.jsonl", (1000, 1000))
        verdicts = compaction.look_up([{"print_id": PRINT_A, "session": SESSION}], since_epoch=5000)
        self.assertEqual(verdicts, {PRINT_A: compaction.NO_TRANSCRIPT_HOLDS})


class NotLookedUpLineTests(unittest.TestCase):
    def test_none_for_zero_and_one_line_with_the_count(self):
        self.assertIsNone(compaction.not_looked_up_line(0))
        line = compaction.not_looked_up_line(3)
        self.assertIn("3 pages counted read", line)
        self.assertNotIn("\n", line)


if __name__ == "__main__":
    unittest.main()

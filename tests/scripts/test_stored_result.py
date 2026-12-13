"""Tests for lib/stored_result.py: whether a tool result text is a stored result."""

import sys
import unittest

from toolkit_paths import LIB_DIR

sys.path.insert(0, str(LIB_DIR))
import stored_result

PATH = "/home/u/.claude/projects/-p/S/tool-results/abc.txt"
HEADER = f"Output too large (12KB). Full output saved to: {PATH}"
ARTIFACT = "<artifact-content-authored-by-others/>"


def result_record(text):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t", "content": text}]}}


class StoredNameTests(unittest.TestCase):
    def test_text_that_quotes_the_tag_and_a_path_names_nothing(self):
        text = f"the output was wrapped in <persisted-output> and saved to {PATH}"
        self.assertIsNone(stored_result.stored_name_of_text(text))
        self.assertEqual(stored_result.stored_names(result_record(text)), [])

    def test_stored_text_names_one_path_with_and_without_the_artifact_line(self):
        shapes = {
            "with the artifact line": f"<persisted-output>\n{ARTIFACT}\n{HEADER}\n\nPreview\n</persisted-output>",
            "without it": f"<persisted-output>\n{HEADER}\n\nPreview\n</persisted-output>",
        }
        for label, text in shapes.items():
            with self.subTest(label):
                self.assertEqual(stored_result.stored_name_of_text(text), "abc.txt")
                self.assertTrue(stored_result.is_stored_text(text))
                self.assertEqual(stored_result.stored_names(result_record(text)), ["abc.txt"])

    def test_tag_first_text_with_no_header_names_nothing(self):
        text = f"<persisted-output>\nPreview that quotes {PATH}\n</persisted-output>"
        self.assertIsNone(stored_result.stored_name_of_text(text))
        self.assertFalse(stored_result.is_stored_text(text))


if __name__ == "__main__":
    unittest.main()

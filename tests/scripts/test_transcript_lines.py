"""Checks for lib/transcript_lines.py: the byte search over the lines of a transcript file."""

import pathlib
import sys
import tempfile
import unittest
import unittest.mock

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import transcript_lines


class TranscriptLinesTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = pathlib.Path(temp_dir.name)

    def write_bytes(self, content):
        file_name = self.root / "t.jsonl"
        file_name.write_bytes(content)
        return file_name

    def search(self, content, finder, *args, **kwargs):
        with transcript_lines.mapped_file(self.write_bytes(content)) as mapped:
            return list(finder(mapped, *args, **kwargs))

    def test_backward_gives_the_last_line_first(self):
        content = b'{"a":1,"n":1}\n{"a":1,"n":2}\n{"a":1,"n":3}\n'
        found = self.search(content, transcript_lines.records_backward, b'"a":1')
        self.assertEqual([item.record["n"] for item in found], [3, 2, 1])

    def test_forward_gives_the_first_line_first(self):
        content = b'{"a":1,"n":1}\n{"a":1,"n":2}\n{"a":1,"n":3}\n'
        found = self.search(content, transcript_lines.records_forward, b'"a":1')
        self.assertEqual([item.record["n"] for item in found], [1, 2, 3])

    def test_start_excludes_earlier_lines_in_both_directions(self):
        content = b'{"a":1,"n":1}\n{"a":1,"n":2}\n{"a":1,"n":3}\n'
        first_end = len(b'{"a":1,"n":1}')
        backward = self.search(content, transcript_lines.records_backward, b'"a":1', first_end)
        forward = self.search(content, transcript_lines.records_forward, b'"a":1', first_end)
        self.assertEqual([item.record["n"] for item in backward], [3, 2])
        self.assertEqual([item.record["n"] for item in forward], [2, 3])

    def test_a_line_holding_the_needle_twice_comes_once(self):
        content = b'{"a":1,"b":{"a":1}}\n'
        for finder in (transcript_lines.records_backward, transcript_lines.records_forward):
            with self.subTest(finder=finder.__name__):
                found = self.search(content, finder, b'"a":1')
                self.assertEqual(len(found), 1)

    def test_field_needle_spells_a_compact_field_with_non_ascii_kept(self):
        needle = transcript_lines.field_needle("filePath", '/é/"x"')
        self.assertEqual(needle, '"filePath":"/é/\\"x\\""'.encode())

    def test_also_skips_a_line_without_it(self):
        content = b'{"a":1,"k":"x"}\n{"a":1,"k":"y"}\n'
        found = self.search(content, transcript_lines.records_backward, b'"a":1', also=b'"k":"x"')
        self.assertEqual([item.record["k"] for item in found], ["x"])

    def test_a_torn_line_invalid_utf8_and_a_list_are_skipped(self):
        content = b'{"a":1,"n":1}\n{"a":1,"n\n{"a":1,"n":"\xff"}\n[{"a":1}]\n{"a":1,"n":5}\n'
        for finder in (transcript_lines.records_backward, transcript_lines.records_forward):
            with self.subTest(finder=finder.__name__):
                found = self.search(content, finder, b'"a":1')
                self.assertEqual(sorted(item.record["n"] for item in found), [1, 5])

    def test_end_is_the_offset_of_the_lines_end(self):
        """The last line has no newline: its end is the file's end."""
        first = b'{"a":1,"n":1}'
        content = first + b'\n{"a":1,"n":2}'
        for finder in (transcript_lines.records_backward, transcript_lines.records_forward):
            with self.subTest(finder=finder.__name__):
                ends = {item.record["n"]: item.end for item in self.search(content, finder, b'"a":1')}
                self.assertEqual(ends, {1: len(first), 2: len(content)})

    def test_an_empty_file_yields_nothing(self):
        for finder in (transcript_lines.records_backward, transcript_lines.records_forward):
            with self.subTest(finder=finder.__name__):
                self.assertEqual(self.search(b"", finder, b'"a":1'), [])

    def test_the_also_content_is_parsed_once_for_a_line(self):
        content = b'{"a":1,"k":"x"}\n{"a":1,"k":"y"}\n'
        calls = []
        real_parse = transcript_lines.parse_object

        def counting(line):
            calls.append(line)
            return real_parse(line)

        with unittest.mock.patch.object(transcript_lines, "parse_object", side_effect=counting):
            found = self.search(content, transcript_lines.records_backward, b'"a":1', also=b'"k":"x"')
        self.assertEqual(len(found), 1)
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()

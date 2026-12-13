"""Checks for capture_packets.py: the scrub, the secret filter, the category choice and where it writes."""

import contextlib
import importlib.util
import io
import json
import os
import pathlib
import tempfile
import unittest

import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("CAPTURE_PACKETS_SCRIPT") or toolkit_paths.TOOLS_DIR / "capture_packets.py")
spec = importlib.util.spec_from_file_location("capture_packets_under_test", str(SCRIPT))
capture_packets = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture_packets)

CODER_REPORT = (
    "Done.\n\nBEHAVIOR: orders answer 409\nWHY: src/a.py 3-9 — the guard sits first\nREVIEW: recommended — src/a.py"
)


class CapturePacketsTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = pathlib.Path(temp_dir.name)
        self.out = self.root / "out"

    def write_tree(self, report):
        row = {
            "type": "assistant",
            "message": {"content": [{"type": "tool_use", "name": "SubagentHandback", "input": {"message": report}}]},
        }
        (self.root / "tree").mkdir(exist_ok=True)
        (self.root / "tree" / "main.jsonl").write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")

    def test_a_tree_capture_reads_the_handback_report_row_form(self):
        row = {"handback_report": {"text": CODER_REPORT}}
        (self.root / "tree").mkdir(exist_ok=True)
        (self.root / "tree" / "main.jsonl").write_text(json.dumps(row) + "\n")
        written = capture_packets.capture("tree", self.root / "tree", self.out)
        self.assertEqual([path.name for path in written], ["coder-behavior.txt"])

    def test_a_packet_that_quotes_a_secret_is_dropped(self):
        self.write_tree(CODER_REPORT + "\nmail ops@example.com\n")
        self.assertEqual(capture_packets.capture("tree", self.root / "tree", self.out), [])

    def test_a_coder_report_in_two_categories_is_written_once_under_the_first(self):
        self.write_tree(CODER_REPORT)
        written = capture_packets.capture("tree", self.root / "tree", self.out)
        self.assertEqual(sorted(path.name for path in written), ["coder-behavior.txt"])
        self.assertEqual(capture_packets.coder_categories(CODER_REPORT), ["coder-why", "coder-behavior"])

    def test_coder_categories_tell_a_found_plan_impact_block_from_the_bare_fallback_line(self):
        found = (
            "Done.\n\nPLAN-IMPACT:\n  assumed: a\n  found: b\n  changes: c\n  acceptance_criteria: none\n"
            "  cause: plan\n"
        )
        self.assertEqual(capture_packets.coder_categories(found), ["coder-plan-impact"])
        self.assertEqual(capture_packets.coder_categories("Done.\n\nPLAN-IMPACT: yes\n"), [])

    def test_coder_categories_catch_open_questions_only_when_a_question_is_listed(self):
        self.assertEqual(
            capture_packets.coder_categories('OPEN QUESTIONS: ["which table?"]\n'), ["coder-open-questions"]
        )
        self.assertEqual(capture_packets.coder_categories("OPEN QUESTIONS: none\n"), [])

    def test_a_slashed_eng_spec_marker_falls_into_coder_eng_spec(self):
        report = "Too large for one agent.\n\nRECOMMEND: /eng-spec\n"
        self.assertEqual(capture_packets.coder_categories(report), ["coder-eng-spec"])

    def test_main_prints_each_file_it_wrote_and_nothing_else_leaves_the_fixtures_folder(self):
        self.write_tree(CODER_REPORT)
        self.assertEqual(capture_packets.FIXTURES_DIR.parts[-4:], ("tests", "scripts", "fixtures", "packets"))
        self.addCleanup(setattr, capture_packets, "FIXTURES_DIR", capture_packets.FIXTURES_DIR)
        capture_packets.FIXTURES_DIR = self.out
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = capture_packets.main(["capture_packets.py", "tree", str(self.root / "tree")])
        self.assertEqual(code, 0)
        lines = output.getvalue().splitlines()
        self.assertEqual(lines, [f"wrote {self.out / 'coder-behavior.txt'}"])
        outside_tree = sorted(
            p.name for p in self.root.rglob("*") if p.is_file() and (self.root / "tree") not in p.parents
        )
        self.assertEqual(outside_tree, ["coder-behavior.txt"])

    def test_main_tree_keeps_a_report_row_that_holds_a_raw_line_separator(self):
        report = CODER_REPORT.replace("Done.", "Done.\u2028Next.")
        self.write_tree(report)
        self.addCleanup(setattr, capture_packets, "FIXTURES_DIR", capture_packets.FIXTURES_DIR)
        capture_packets.FIXTURES_DIR = self.out
        with contextlib.redirect_stdout(io.StringIO()):
            code = capture_packets.main(["capture_packets.py", "tree", str(self.root / "tree")])
        self.assertEqual(code, 0)
        self.assertTrue((self.out / "coder-behavior.txt").exists())

    def test_main_rejects_tree_with_no_path_and_a_bad_verb_with_the_usage(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(capture_packets.main(["capture_packets.py", "tree"]), 2)
            self.assertEqual(capture_packets.main(["capture_packets.py", "bogus"]), 2)

    def test_main_exits_1_when_no_packet_fits_a_category(self):
        self.write_tree("Done with nothing special.\n")
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            code = capture_packets.main(["capture_packets.py", "tree", str(self.root / "tree")])
        self.assertEqual(code, 1)
        self.assertEqual(output.getvalue(), "")
        self.assertIn("no packet fit a category", errors.getvalue())


if __name__ == "__main__":
    unittest.main()

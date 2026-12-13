"""Checks that the readers of producer packets run on packets a real producer wrote.

The fixtures under fixtures/packets are captured by tools/capture_packets.py: review-loop hand-backs (with the
full-check fields they carry) from the hand-back store, and coder reports from a bench run tree. A producer that changes
its format breaks a test here, where a hand-written input would still pass.

run: python3 tests/scripts/test_producer_packets.py
"""

import pathlib
import sys
import unittest

import toolkit_paths

for folder in (toolkit_paths.REVIEW_DIR, toolkit_paths.LIB_DIR, toolkit_paths.CODE_DIR):
    sys.path.insert(0, str(folder))
import coder_report  # noqa: E402
import plan_impact  # noqa: E402

PACKETS_DIR = pathlib.Path(__file__).resolve().parent / "fixtures" / "packets"


def captured(name):
    return (PACKETS_DIR / f"{name}.txt").read_text(encoding="utf-8")


def captured_names(prefix):
    return sorted(path.stem for path in PACKETS_DIR.glob(f"{prefix}*.txt"))


class CaptureFolderTest(unittest.TestCase):
    def test_every_capture_group_is_present(self):
        self.assertGreaterEqual(len(captured_names("coder-")), 3)

    def test_no_capture_names_the_real_home_directory(self):
        home = str(pathlib.Path.home())
        for path in PACKETS_DIR.glob("*.txt"):
            self.assertNotIn(home, path.read_text(encoding="utf-8"), path.name)


class CoderReportTest(unittest.TestCase):
    def test_the_plan_impact_capture_yields_its_block(self):
        records = plan_impact.read(captured("coder-plan-impact"))
        self.assertGreaterEqual(len(records), 1)
        for record in records:
            for key in ("assumed", "found", "changes"):
                self.assertTrue(getattr(record, key), key)

    def test_a_report_without_the_block_yields_none(self):
        self.assertEqual(plan_impact.read(captured("coder-behavior")), [])
        self.assertEqual(plan_impact.read(captured("coder-why")), [])

    def test_the_behavior_line_is_read_and_none_is_dropped(self):
        behavior = coder_report.behavior_lines(captured("coder-behavior"))
        self.assertEqual(
            behavior,
            [
                "Finalizing an invoice returns its detail without a second database read of the "
                "lines inside the transaction."
            ],
        )
        self.assertEqual(coder_report.behavior_lines(captured("coder-plan-impact")), [])

    def test_the_why_line_is_grouped_by_file_with_its_line_range(self):
        grouped = coder_report.why_by_file(captured("coder-why"))
        self.assertEqual(len(grouped), 1)
        ((path, notes),) = grouped.items()
        self.assertTrue(path.endswith("spec.md"), path)
        self.assertEqual(notes[0]["lines"], "2497-2519")
        self.assertTrue(notes[0]["note"])
        self.assertEqual(coder_report.why_by_file(captured("coder-behavior")), {})

    def test_a_report_with_no_marker_line_neither_escalates_nor_asks(self):
        # No stored coder report carries an OPEN QUESTIONS line or the escalation marker, so the capture proves only
        # that the readers leave a real report alone: prose that mentions /eng-spec is not the marker.
        for name in captured_names("coder-"):
            with self.subTest(name):
                self.assertEqual(coder_report.open_questions(captured(name)), [])
                self.assertFalse(coder_report.recommends_eng_spec(captured(name)))


if __name__ == "__main__":
    unittest.main()

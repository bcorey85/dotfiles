"""The live review loop checks one dispatch before sorting its findings."""

import subprocess
import sys
import unittest

import toolkit_paths

SCRIPT = toolkit_paths.LIB_DIR / "review_row_vocab.py"


class ReviewRowVocabTest(unittest.TestCase):
    def test_live_report_requires_a_corrected_grade_for_a_test_gap(self):
        report = [
            sys.executable,
            str(SCRIPT),
            "check-labels",
            "--finding",
            "fix",
            "should-fix",
            "test:S3",
            "other",
            "--finding",
            "fix",
            "should-fix",
        ]
        bad = subprocess.run([*report, "core:S2", "test-gap"], capture_output=True, text=True)
        self.assertEqual(bad.returncode, 1)
        corrected = subprocess.run([*report, "test:S1", "test-gap"], capture_output=True, text=True)
        self.assertEqual(corrected.returncode, 0, corrected.stderr)

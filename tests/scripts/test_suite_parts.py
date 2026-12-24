"""tests/suite_parts.py check: the part reports together must have run every test once."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

SUITE_PARTS = toolkit_paths.REPO_ROOT / "tests" / "suite_parts.py"


def report(part, file_name, ran=2, total=2):
    return json.dumps({"part": part, "of": 2, "jobs": [{"file": file_name, "ran": ran, "total": total}]})


class SuitePartsCheckTest(unittest.TestCase):
    def check(self, reports):
        with tempfile.TemporaryDirectory() as scratch:
            tests_dir = pathlib.Path(scratch) / "tests" / "scripts"
            tests_dir.mkdir(parents=True)
            for file_name in ("test_a.py", "test_b.py"):
                (tests_dir / file_name).write_text("")
            return subprocess.run(
                [sys.executable, str(SUITE_PARTS), "check"],
                input=json.dumps(reports),
                env={**os.environ, "REPO_ROOT": scratch},
                capture_output=True,
                text=True,
                timeout=60,
            )

    def test_a_complete_set_of_reports_passes(self):
        finished = self.check({"1": report(1, "test_a.py"), "2": report(2, "test_b.py")})

        self.assertEqual(finished.returncode, 0, finished.stderr)

    def test_an_incomplete_set_of_reports_fails(self):
        first = report(1, "test_a.py")
        second_without_the_job = json.dumps({"part": 2, "of": 2, "jobs": [{"file": "test_a.py", "ran": 1, "total": 1}]})
        cases = {
            "part 2 of 2 has no report": {"1": first},
            "job missing from the reports: test_b.py": {"1": first, "2": second_without_the_job},
            "test_b.py: 1 tests ran, but the file holds 2": {"1": first, "2": report(2, "test_b.py", ran=1)},
        }

        for problem, reports in cases.items():
            with self.subTest(problem=problem):
                finished = self.check(reports)

                self.assertEqual(finished.returncode, 1)
                self.assertIn(problem, finished.stderr)


if __name__ == "__main__":
    unittest.main()

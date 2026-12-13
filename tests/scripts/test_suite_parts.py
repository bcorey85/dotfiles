"""Checks for tests/suite_parts.py: the parts of a scratch suite run every test once, the check of their reports fails
when a part is absent, and a part whose tests fail exits non-zero."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

DEFAULT_SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "suite_parts.py"
SCRIPT = pathlib.Path(os.environ.get("SUITE_PARTS_SCRIPT") or DEFAULT_SCRIPT)
PART_COUNT = 3
# test_gate_commands.py is the one sharded file of the scratch suite (two processes).
SUITE_TEST_COUNTS = {"test_gate_commands.py": 4, "test_plain_a.py": 2, "test_plain_b.py": 3}


def write_suite(root, test_counts, failing=()):
    scripts_folder = root / "tests" / "scripts"
    scripts_folder.mkdir(parents=True)
    for name, count in test_counts.items():
        assertion = "assertTrue(False)" if name in failing else "assertTrue(True)"
        methods = "".join(f"    def test_case_{number}(self):\n        self.{assertion}\n\n" for number in range(count))
        (scripts_folder / name).write_text(f"import unittest\n\n\nclass CaseTest(unittest.TestCase):\n{methods}")


def run_script(root, *arguments, stdin=None):
    environment = dict(
        os.environ,
        REPO_ROOT=str(root),
        SUITE_SLOT_DIR=str(root / "slots"),
        SUITE_SLOT_COUNT="2",
    )
    return subprocess.run(
        [sys.executable, str(SCRIPT), *arguments],
        env=environment,
        input=stdin,
        capture_output=True,
        text=True,
        timeout=300,
    )


class SuitePartsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = pathlib.Path(folder.name)
        write_suite(cls.root, SUITE_TEST_COUNTS)
        cls.reports = {}
        cls.run_statuses = []
        for part in range(1, PART_COUNT + 1):
            report_file = cls.root / f"report-{part}.json"
            finished = run_script(cls.root, "run", f"{part}/{PART_COUNT}", str(report_file))
            cls.run_statuses.append(finished.returncode)
            cls.reports[f"part-{part}"] = report_file.read_text()

    def check(self, reports):
        return run_script(self.root, "check", stdin=json.dumps(reports))

    def test_the_parts_run_every_test_once_and_their_reports_check_to_the_single_run_total(self):
        self.assertEqual(self.run_statuses, [0] * PART_COUNT)
        for text in self.reports.values():
            lines = text.splitlines()
            self.assertEqual(len(lines), 1, "a report is one line")

        finished = self.check(self.reports)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        total = sum(SUITE_TEST_COUNTS.values())
        expected = f"{total} tests in {len(SUITE_TEST_COUNTS)} files over {PART_COUNT} parts"
        self.assertEqual(finished.stdout.strip(), expected)

    def test_an_absent_part_report_fails_the_check(self):
        reports = {name: text for name, text in self.reports.items() if name != "part-2"}

        finished = self.check(reports)

        self.assertEqual(finished.returncode, 1)

    def test_a_part_whose_tests_fail_exits_non_zero(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            write_suite(root, {"test_plain_a.py": 2}, failing=("test_plain_a.py",))

            finished = run_script(root, "run", "1/1", str(root / "report.json"))

        self.assertEqual(finished.returncode, 1)


if __name__ == "__main__":
    unittest.main()

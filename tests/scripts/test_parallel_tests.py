"""tests/parallel_tests.py, run against a scratch folder of small test files."""

import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.REPO_ROOT / "tests"))
import parallel_tests

RUNNER = toolkit_paths.REPO_ROOT / "tests" / "parallel_tests.py"

TEST_FILE = """import unittest


class ScratchTest(unittest.TestCase):
    def test_it(self):
        {body}
"""


class ParallelTestsTest(unittest.TestCase):
    def run_runner(self, body):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = pathlib.Path(scratch.name)
        (root / "tests" / "scripts").mkdir(parents=True)
        (root / "tests" / "scripts" / "test_scratch.py").write_text(TEST_FILE.format(body=body))
        # Its own slot folder: the outer run holds the shared slots. No summary file: that one is the outer run's.
        environment = {**os.environ, "REPO_ROOT": str(root), "SUITE_SLOT_DIR": str(root / "slots")}
        environment.pop(parallel_tests.SUMMARY_FILE_VARIABLE, None)
        command = [sys.executable, str(RUNNER)]
        return subprocess.run(command, env=environment, capture_output=True, text=True, timeout=60)

    def test_a_failing_file_exits_1_and_is_named(self):
        finished = self.run_runner('self.fail("broken")')

        self.assertEqual(finished.returncode, 1, finished.stdout)
        self.assertIn("===== test_scratch.py FAILED =====", finished.stdout)

    def test_a_file_with_a_skipped_test_passes_and_says_how_many(self):
        finished = self.run_runner('self.skipTest("not here")')

        self.assertEqual(finished.returncode, 0, finished.stdout)
        self.assertIn("(1 skipped)", finished.stdout)

    def test_tests_that_do_not_add_up_to_the_file_are_one_problem(self):
        for total in (2, None):
            with self.subTest(total=total):
                self.assertEqual(len(parallel_tests.count_problems("t.py", 1, total)), 1)


if __name__ == "__main__":
    unittest.main()

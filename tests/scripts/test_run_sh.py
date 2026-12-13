"""Checks for tests/run.sh, the toolkit test run: a machine with no ruff must fail it, never skip the lint, and a
failed step is named on the last line."""

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from stubs import write_stub

SCRIPT = pathlib.Path(os.environ.get("RUN_SH_SCRIPT") or pathlib.Path(__file__).resolve().parents[1] / "run.sh")


class RunShTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bin_dir = pathlib.Path(self.tmp.name)

        # run.sh needs dirname before its ruff check, and mktemp and rm for its run temp folder and the trap that
        # removes it, and cat for the compare stub that records its stdin; nothing else is on this PATH.
        for command in ("dirname", "mktemp", "rm", "cat"):
            (self.bin_dir / command).symlink_to(shutil.which(command))

    def test_a_missing_ruff_stops_the_run_before_any_test_with_how_to_install_it(self):
        bash_path = shutil.which("bash")
        finished = subprocess.run(
            [bash_path, str(SCRIPT)], env={"PATH": str(self.bin_dir)}, capture_output=True, text=True, timeout=30
        )

        self.assertEqual(finished.returncode, 1)
        self.assertIn("ruff not installed: install it", finished.stderr)
        self.assertNotIn("python3", finished.stderr)

    def test_a_failed_lint_ends_the_run_on_a_line_naming_it_after_a_passing_test_summary(self):
        write_stub(self.bin_dir / "ruff", "exit 1")
        write_stub(self.bin_dir / "python3", 'echo "3177 tests in 86 files, 0 failed"')

        bash_path = shutil.which("bash")
        finished = subprocess.run(
            [bash_path, str(SCRIPT)], env={"PATH": str(self.bin_dir)}, capture_output=True, text=True, timeout=30
        )

        self.assertEqual(finished.returncode, 1)
        last_line = finished.stdout.splitlines()[-1]
        self.assertEqual(last_line, "FAILED: lint")

    def run_with_gate_stubs(self, snapshot_exit, compare_exit):
        """Runs run.sh with a python3 stub: snapshot prints SNAP, compare records its argument and stdin."""
        write_stub(self.bin_dir / "ruff", "exit 0")
        self.record_file = self.bin_dir / "recorded"
        self.compare_stdin_file = self.bin_dir / "compare_stdin"
        write_stub(
            self.bin_dir / "python3",
            f"""case "$*" in
  *"review_gate_unchanged.py snapshot"*) echo SNAP; exit {snapshot_exit} ;;
  *"review_gate_unchanged.py compare"*)
    echo "compare $3" >> {self.record_file}
    cat > {self.compare_stdin_file}
    echo "  credits.json: $3/repo" >&2
    exit {compare_exit} ;;
  *parallel_tests.py*) echo "tests $TMPDIR" >> {self.record_file}; exit 0 ;;
  *) exit 0 ;;
esac""",
        )

        bash_path = shutil.which("bash")
        return subprocess.run(
            [bash_path, str(SCRIPT)], env={"PATH": str(self.bin_dir)}, capture_output=True, text=True, timeout=30
        )

    def test_a_leaked_gate_key_fails_the_run_and_the_tests_use_the_folder_the_gate_compares(self):
        finished = self.run_with_gate_stubs(snapshot_exit=0, compare_exit=1)

        self.assertEqual(finished.returncode, 1)
        self.assertEqual(finished.stdout.splitlines()[-1], "FAILED: review-gate-state")
        recorded = dict(line.split(" ", 1) for line in self.record_file.read_text().splitlines())
        self.assertNotEqual(recorded["tests"], "", "the tests run with their own TMPDIR")
        self.assertEqual(recorded["tests"], recorded["compare"], "the gate compares the folder the tests used")
        self.assertEqual(self.compare_stdin_file.read_text().strip(), "SNAP", "compare gets the snapshot on stdin")

    def test_a_clean_gate_passes_the_run_with_no_failed_line(self):
        finished = self.run_with_gate_stubs(snapshot_exit=0, compare_exit=0)

        self.assertEqual(finished.returncode, 0)
        self.assertNotIn("FAILED:", finished.stdout)

    def test_a_failed_snapshot_skips_the_compare_and_fails_the_run(self):
        finished = self.run_with_gate_stubs(snapshot_exit=1, compare_exit=0)

        self.assertEqual(finished.returncode, 1)
        self.assertEqual(finished.stdout.splitlines()[-1], "FAILED: review-gate-state")
        recorded = self.record_file.read_text()
        self.assertNotIn("compare", recorded, "compare never runs after a failed snapshot")

    def run_with_scope_stub(self, scope):
        """Runs run.sh with a python3 stub that answers the scope question with `scope` and records the test run."""
        write_stub(self.bin_dir / "ruff", "exit 0")
        self.record_file = self.bin_dir / "recorded"
        write_stub(
            self.bin_dir / "python3",
            f"""case "$*" in
  *"changed_scope.py scope"*) echo {scope}; exit 0 ;;
  *"changed_scope.py kept"*) printf 'test_kept_a.py\\ntest_kept_b.py\\n'; exit 0 ;;
  *parallel_tests.py*) echo "tests $*" >> {self.record_file}; exit 0 ;;
  *) exit 0 ;;
esac""",
        )
        bash_path = shutil.which("bash")
        return subprocess.run(
            [bash_path, str(SCRIPT)], env={"PATH": str(self.bin_dir)}, capture_output=True, text=True, timeout=30
        )

    def test_a_markdown_only_change_runs_lint_and_only_the_prompt_reading_tests_and_says_so(self):
        finished = self.run_with_scope_stub("markdown-only")

        self.assertEqual(finished.returncode, 0)
        self.assertIn("markdown-only change: skipped the unit tests", finished.stdout)
        recorded = self.record_file.read_text()
        self.assertTrue(recorded.strip().endswith("parallel_tests.py test_kept_a.py test_kept_b.py"), recorded)

    def test_any_other_change_runs_the_full_suite_with_no_skip_message(self):
        finished = self.run_with_scope_stub("full")

        self.assertEqual(finished.returncode, 0)
        self.assertNotIn("skipped", finished.stdout)
        recorded = self.record_file.read_text()
        self.assertTrue(recorded.strip().endswith("parallel_tests.py"), recorded)

    def run_with_receipt_stub(self, ruff_exit, run_arguments=(), parts_exit=0):
        """Runs run.sh with a python3 stub that answers the tree question with TREE1 and records the receipt call
        and the parts call."""
        write_stub(self.bin_dir / "ruff", f"exit {ruff_exit}")
        self.record_file = self.bin_dir / "recorded"
        write_stub(
            self.bin_dir / "python3",
            f"""case "$*" in
  *"suite_receipt.py tree"*) echo TREE1; exit 0 ;;
  *"suite_receipt.py record"*) echo "$*" >> {self.record_file}; exit 0 ;;
  *"suite_parts.py"*) echo "$*" >> {self.record_file}; exit {parts_exit} ;;
  *) exit 0 ;;
esac""",
        )
        bash_path = shutil.which("bash")
        return subprocess.run(
            [bash_path, str(SCRIPT), *run_arguments],
            env={"PATH": str(self.bin_dir)},
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_the_run_records_its_receipt_on_the_tree_taken_at_the_start_with_the_run_exit(self):
        cases = ((0, "--exit 0"), (1, "--exit 1"))
        for ruff_exit, expected_exit in cases:
            with self.subTest(ruff_exit=ruff_exit):
                self.run_with_receipt_stub(ruff_exit)

                recorded = self.record_file.read_text()
                self.record_file.unlink()
                self.assertIn("--tree TREE1", recorded)
                self.assertIn(expected_exit, recorded, "a failed lint makes the receipt a failed run")
                self.assertIn("--summary ", recorded)

    def test_a_part_run_calls_the_parts_runner_with_the_part_and_records_no_receipt(self):
        finished = self.run_with_receipt_stub(0, ("--part", "2/6", "--report", "out.json"))

        self.assertEqual(finished.returncode, 0, finished.stderr)
        recorded = self.record_file.read_text()
        self.assertIn("suite_parts.py run 2/6 out.json", recorded)
        self.assertNotIn("suite_receipt.py", recorded)

    def test_a_part_run_whose_tests_fail_exits_1(self):
        finished = self.run_with_receipt_stub(0, ("--part", "2/6", "--report", "out.json"), parts_exit=1)

        self.assertEqual(finished.returncode, 1)

    def test_duplicate_code_runs_once_not_twice(self):
        write_stub(self.bin_dir / "ruff", "exit 0")
        record_file = self.bin_dir / "duplicate_calls"
        write_stub(
            self.bin_dir / "python3",
            f"""case "$*" in
  *duplicate_code.py*) echo "$*" >> {record_file}; exit 0 ;;
  *) exit 0 ;;
esac""",
        )
        bash_path = shutil.which("bash")
        finished = subprocess.run(
            [bash_path, str(SCRIPT)], env={"PATH": str(self.bin_dir)}, capture_output=True, text=True, timeout=30
        )

        self.assertEqual(finished.returncode, 0, finished.stderr)
        calls = record_file.read_text().splitlines() if record_file.exists() else []
        self.assertEqual(len(calls), 1, calls)


if __name__ == "__main__":
    unittest.main()

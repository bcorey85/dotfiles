"""Checks for bash_ast_bench.py: its `check` command must fail on a changed decision nobody classed."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPT = pathlib.Path(os.environ.get("BASH_AST_BENCH_SCRIPT")
                      or pathlib.Path(__file__).resolve().with_name("bash_ast_bench.py"))
GROUP_ID = "0123456789abcdef"


class BenchCheckTest(unittest.TestCase):
    def run_check(self, classes):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        report = {"summary": {}, "groups": [{
            "id": GROUP_ID, "probe": "wait_loop_gate.deny_reason", "category": "differ", "old": "null",
            "new": '"wait"', "tags": [], "count": 1, "hashes": ["h"], "samples": [{"hash": "h", "text": "sleep 5"}]}]}
        report_path = pathlib.Path(folder.name) / "report.json"
        classes_path = pathlib.Path(folder.name) / "classes.json"
        report_path.write_text(json.dumps(report))
        classes_path.write_text(json.dumps(classes))
        return subprocess.run([sys.executable, str(SCRIPT), "check", "--report", str(report_path),
                               "--classes", str(classes_path)], capture_output=True, text=True)

    def test_check_fails_on_an_unclassed_group_and_passes_once_it_is_classed(self):
        unclassed = self.run_check({"rules": {}, "groups": {}})
        self.assertEqual(unclassed.returncode, 1, unclassed.stdout + unclassed.stderr)
        self.assertIn(f"unclassed: wait_loop_gate.deny_reason differ x1 id={GROUP_ID}", unclassed.stdout)

        classed = self.run_check({"rules": {}, "groups": {GROUP_ID: {"class": "bug-fix", "note": "test"}}})
        self.assertEqual(classed.returncode, 0, classed.stdout + classed.stderr)

        regression = self.run_check({"rules": {}, "groups": {GROUP_ID: {"class": "regression", "note": "test"}}})
        self.assertEqual(regression.returncode, 1, regression.stdout + regression.stderr)


if __name__ == "__main__":
    unittest.main()

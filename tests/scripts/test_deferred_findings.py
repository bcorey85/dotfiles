"""Checks for tools/deferred_findings.py: reads deferred findings for the current repo and branch from
review-findings.jsonl.

run: python3 tests/scripts/test_deferred_findings.py
"""

import json
import os
import pathlib
import subprocess
import tempfile
import unittest

from toolkit_paths import TOOLS_DIR

SCRIPT = pathlib.Path(os.environ.get("DEFERRED_FINDINGS_SCRIPT") or TOOLS_DIR / "deferred_findings.py")


class DeferredFindingsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.repo = self.folder / "demo-repo"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-b", "feat/x"], cwd=self.repo, check=True, capture_output=True)
        self.findings = self.folder / "review-findings.jsonl"
        self.env = {**os.environ, "REVIEW_FINDINGS_FILE": str(self.findings)}

    def run_script(self, cwd=None):
        return subprocess.run(
            [str(SCRIPT)], cwd=cwd or self.repo, env=self.env, capture_output=True, text=True, timeout=30
        )

    def test_prints_deferred_rows_for_current_repo_and_branch(self):
        rows = [
            {
                "kind": "finding",
                "actioned": "deferred",
                "repo": "demo-repo",
                "branch": "feat/x",
                "finding_id": "f1",
                "gate": "code-reviewer",
                "class": "bug",
                "file": "a.py",
                "line": 10,
                "desc": "fix me",
            },
            {
                "kind": "finding",
                "actioned": "fixed",
                "repo": "demo-repo",
                "branch": "feat/x",
                "finding_id": "f2",
                "gate": "code-reviewer",
            },
            {
                "kind": "finding",
                "actioned": "deferred",
                "repo": "demo-repo",
                "branch": "other",
                "finding_id": "f3",
                "gate": "code-reviewer",
            },
        ]
        self.findings.write_text("\n".join(json.dumps(r) for r in rows) + "\n")

        done = self.run_script()

        self.assertEqual(done.returncode, 0)
        self.assertIn("# deferred", done.stdout)
        self.assertIn("f1\tcode-reviewer\tbug\ta.py\t10\tfix me", done.stdout)
        self.assertNotIn("f2", done.stdout)
        self.assertNotIn("f3", done.stdout)

    def test_missing_file_reports_none(self):
        done = self.run_script()

        self.assertEqual(done.returncode, 0)
        self.assertIn("deferred: none", done.stdout)


if __name__ == "__main__":
    unittest.main()

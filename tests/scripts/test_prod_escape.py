"""Tests for prod_escape.py: the candidate listing and the attribute verdicts, each driven through the CLI against a
real temporary git repo."""

import datetime
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

SCRIPT = pathlib.Path(
    os.environ.get("PROD_ESCAPE_SCRIPT")
    or toolkit_paths.CLAUDE_DIR / "skills" / "escape" / "scripts" / "prod_escape.py"
)
BRANCH = "feature"
CHECK_SOURCE = """import pathlib, sys
if pathlib.Path('skip.txt').exists():
    sys.exit(125)
for item in pathlib.Path('.').rglob('*'):
    if '.git' in item.parts or not item.is_file():
        continue
    if 'BUG' in item.read_text():
        sys.exit(1)
feature = pathlib.Path('feature.txt')
if feature.exists() and 'validated' not in feature.read_text():
    sys.exit(1)
"""


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


class ProdEscapeTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = pathlib.Path(scratch.name)
        self.repo = root / "repo"
        self.repo.mkdir()
        self.findings = root / "review-findings.jsonl"
        self.verdicts = root / "verdicts.jsonl"
        self.check = root / "check.py"
        self.check.write_text(CHECK_SOURCE)
        self.test_cmd = f"{sys.executable} {self.check}"
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "T")
        self.write("app.py", "ok\n")
        self.write("package-lock.json", "{}\n")
        self.commit("base")

    def write(self, name, text):
        (self.repo / name).write_text(text)

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", message)
        return git(self.repo, "rev-parse", "HEAD")

    def start_branch(self):
        git(self.repo, "checkout", "-q", "-b", BRANCH)

    def merge_branch(self, message="Merge feature"):
        git(self.repo, "checkout", "-q", "main")
        git(self.repo, "merge", "-q", "--no-ff", "-m", message, BRANCH)
        return git(self.repo, "rev-parse", "HEAD")

    def add_review_row(self, head, repo="repo", branch=BRANCH, age_days=0):
        moment = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=age_days)
        row = {
            "date": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "repo": repo,
            "branch": branch,
            "head": head,
            "kind": "run",
        }
        with self.findings.open("a") as handle:
            handle.write(json.dumps(row) + "\n")

    def run_script(self, *args):
        env = {**os.environ, "REVIEW_FINDINGS_FILE": str(self.findings), "PROD_ESCAPE_VERDICTS": str(self.verdicts)}
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--repo", str(self.repo), *args],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            cwd=self.repo.parent,
        )

    def escape_json(self, merge):
        return json.loads((self.repo.parent / f"prod-escape-{merge[:12]}.json").read_text())

    def attribute(self, merge, branch_args=("--branch", BRANCH)):
        ran = self.run_script("attribute", "--merge", merge, "--test", self.test_cmd, *branch_args)
        self.assertEqual(0, ran.returncode, ran.stderr)
        self.assertEqual(1, len(git(self.repo, "worktree", "list").splitlines()), "a worktree was left behind")
        rows = [json.loads(line) for line in self.verdicts.read_text().splitlines()]
        self.assertEqual(1, len(rows))
        self.assertEqual(merge, rows[0]["merge"])
        self.assertTrue(ran.stdout.startswith(f"verdict: {rows[0]['verdict']}"), ran.stdout)
        return rows[0]["verdict"], ran.stdout

    def test_later_edit_by_another_author_is_later_change(self):
        self.start_branch()
        self.write("feature.txt", "validated\n")
        self.add_review_row(self.commit("feature"))
        merge = self.merge_branch()
        self.write("app.py", "BUG\n")
        self.commit("later edit")

        verdict, output = self.attribute(merge)

        self.assertEqual("later-change", verdict)
        self.assertNotIn("escape findings", output)

    def test_refactor_that_moved_our_faulty_line_is_ours(self):
        self.start_branch()
        self.write("feature.txt", "validated BUG\n")
        self.add_review_row(self.commit("feature"))
        merge = self.merge_branch()
        git(self.repo, "mv", "feature.txt", "moved.txt")
        self.commit("refactor")

        verdict, output = self.attribute(merge)

        self.assertEqual("ours", verdict)
        payload = self.escape_json(merge)
        self.assertEqual(
            ("prod", merge, "feature.txt"), (payload["stage"], payload["line_commit"], payload["findings"][0]["file"])
        )
        self.assertIn("prod-escape-", output)

    def test_branch_comes_from_the_merge_subject_when_not_named(self):
        self.start_branch()
        self.write("feature.txt", "unchecked\n")
        self.add_review_row(self.commit("feature"))
        merge = self.merge_branch("Merge pull request #7 from org/feature")

        verdict, _ = self.attribute(merge, branch_args=())

        self.assertEqual("ours", verdict)
        self.assertEqual(BRANCH, self.escape_json(merge)["branch"])

    def test_branch_is_absent_when_the_merge_subject_names_none(self):
        self.start_branch()
        self.write("feature.txt", "unchecked\n")
        self.add_review_row(self.commit("feature"))
        merge = self.merge_branch("Ship the export")

        verdict, _ = self.attribute(merge, branch_args=())

        self.assertEqual("ours", verdict)
        self.assertNotIn("branch", self.escape_json(merge))

    def test_missing_check_already_faulty_at_merge_is_ours(self):
        self.start_branch()
        self.write("feature.txt", "unchecked\n")
        self.add_review_row(self.commit("feature"))
        merge = self.merge_branch()

        verdict, output = self.attribute(merge)

        self.assertEqual("ours", verdict)
        payload = self.escape_json(merge)
        self.assertEqual(("prod", merge, BRANCH), (payload["stage"], payload["line_commit"], payload["branch"]))
        self.assertIn("prod-escape-", output)

    def test_lock_file_change_after_merge_is_outside_cause(self):
        self.start_branch()
        self.write("feature.txt", "validated\n")
        self.add_review_row(self.commit("feature"))
        merge = self.merge_branch()
        self.write("package-lock.json", "BUG\n")
        self.commit("bump lock")

        verdict, output = self.attribute(merge)

        self.assertEqual("outside-cause", verdict)
        self.assertNotIn("escape findings", output)

    def test_hand_edit_after_last_reviewed_head_is_undetermined(self):
        self.start_branch()
        self.write("feature.txt", "validated\n")
        self.add_review_row(self.commit("feature"))
        self.write("feature.txt", "validated BUG\n")
        self.commit("hand edit")
        merge = self.merge_branch()

        verdict, output = self.attribute(merge)

        self.assertEqual("undetermined", verdict)
        self.assertNotIn("escape findings", output)

    def test_candidate_for_a_feature_ticket_prints_nothing(self):
        ticket = self.repo.parent / "ticket.md"
        ticket.write_text("ABC-1 add export, touches app.py\n")

        ran = self.run_script("candidate", str(ticket), "--kind", "story")

        self.assertEqual(0, ran.returncode, ran.stderr)
        self.assertEqual("", ran.stdout)

    def test_candidate_names_the_trunk_merge_of_earlier_work_and_writes_nothing(self):
        self.start_branch()
        self.write("feature.txt", "validated\n")
        self.commit("ABC-1 add export")
        merge = self.merge_branch("Merge ABC-1 export")
        self.write("app.py", "other\n")
        self.commit("ABC-12 unrelated")
        ticket = self.repo.parent / "ticket.md"
        ticket.write_text("ABC-9: export broke after ABC-1 shipped\n")

        ran = self.run_script("candidate", str(ticket), "--kind", "Bug", "--self", "ABC-9")

        self.assertEqual(0, ran.returncode, ran.stderr)
        self.assertEqual(
            f"prior work: ABC-1 {merge} (ticket text; 1 commits name it, newest {merge[:9]})\n", ran.stdout
        )
        self.assertFalse(self.verdicts.exists())
        self.assertFalse(self.findings.exists())

    def test_candidate_with_no_earlier_work_says_so(self):
        ticket = self.repo.parent / "ticket.md"
        ticket.write_text("ABC-9 export is broken\n")

        ran = self.run_script("candidate", str(ticket), "--kind", "Bug")

        self.assertEqual(0, ran.returncode, ran.stderr)
        self.assertEqual("no prior work found\n", ran.stdout)


if __name__ == "__main__":
    unittest.main()

"""Checks for verify_common.review_ran and review_state.

review_ran reads the branch's review trees from REVIEW_FINDINGS_FILE (default ~/.claude/review-findings.jsonl).

run: python3 tests/scripts/test_verify_common_review_ran.py
"""
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS_DIR = pathlib.Path(os.environ.get("VERIFY_COMMON_SCRIPTS_DIR") or REPO_ROOT / "claude" / ".claude" / "scripts")
sys.path.insert(0, str(SCRIPTS_DIR / "review"))
sys.path.insert(0, str(SCRIPTS_DIR / "lib"))
import verify_common

PLANTED_TREE = "sha256:" + "ab12" * 16
OTHER_TREE = "sha256:" + "cd34" * 16


def run_row(repo="some-repo", branch="some-branch", tree=PLANTED_TREE):
    return {
        "kind": "run",
        "gate": verify_common.REVIEW_GATE,
        "scope": "branch-exit",
        "source": verify_common.REVIEW_MARKER,
        "repo": repo,
        "branch": branch,
        "tree": tree,
    }


class ReviewRan(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.findings = pathlib.Path(self.directory.name) / "review-findings.jsonl"
        patcher = mock.patch.dict(os.environ, {"REVIEW_FINDINGS_FILE": str(self.findings)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_planted_fingerprint_ran_and_other_did_not(self):
        self.findings.write_text(json.dumps(run_row()) + "\n")

        ran, _ = verify_common.review_ran("some-repo", "some-branch", PLANTED_TREE)
        not_ran, reason = verify_common.review_ran("some-repo", "some-branch", OTHER_TREE)

        self.assertTrue(ran)
        self.assertFalse(not_ran)
        self.assertIn("differs", reason)

    def test_missing_or_empty_findings_file_did_not_run(self):
        ran, _ = verify_common.review_ran("some-repo", "some-branch", PLANTED_TREE)
        self.assertFalse(ran)

        self.findings.write_text("")
        ran, _ = verify_common.review_ran("some-repo", "some-branch", PLANTED_TREE)
        self.assertFalse(ran)


class ReviewState(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.findings = pathlib.Path(directory.name) / "review-findings.jsonl"
        patcher = mock.patch.dict(os.environ, {"REVIEW_FINDINGS_FILE": str(self.findings)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def credit_check(self, status):
        return verify_common.review_credit.CreditCheck(status, None, None)

    def patch_credit(self, status):
        return mock.patch.object(verify_common.review_credit, "check_credit",
                                 return_value=self.credit_check(status))

    def test_the_review_logged_here_counts(self):
        with self.patch_credit(verify_common.review_credit.CREDIT_CHANGED):
            review = verify_common.review_state("some-repo", "some-branch", PLANTED_TREE, PLANTED_TREE, "/no/repo")

        self.assertEqual((review["read"], review["ran"]), (False, True))
        self.assertFalse(review.get("coveredByCommitReview"))

    def test_no_review_logged_here_did_not_run(self):
        review = verify_common.review_state("some-repo", "some-branch", PLANTED_TREE, None, "/no/repo")

        self.assertEqual((review["read"], review["ran"]), (True, False))

    def test_a_review_logged_on_an_earlier_tree_counts_when_a_converged_review_covers_this_one(self):
        with self.patch_credit(verify_common.review_credit.CREDIT_MATCHED) as covers:
            review = verify_common.review_state("some-repo", "some-branch", PLANTED_TREE, OTHER_TREE, "/the/top")

        covers.assert_called_once_with("/the/top", target=None)
        self.assertEqual((review["read"], review["ran"]), (False, True))
        self.assertIn(verify_common.COVERED_BY_COMMIT_REVIEW_REASON, review["reason"])
        self.assertTrue(review["coveredByCommitReview"])

    def test_a_review_logged_in_findings_on_an_earlier_tree_counts_when_credit_matches(self):
        self.findings.write_text(json.dumps(run_row(tree=OTHER_TREE)) + "\n")
        with self.patch_credit(verify_common.review_credit.CREDIT_MATCHED):
            review = verify_common.review_state("some-repo", "some-branch", PLANTED_TREE, None, "/the/top")

        self.assertEqual((review["read"], review["ran"]), (True, True))
        self.assertTrue(review["coveredByCommitReview"])

    def test_a_converged_review_alone_does_not_count_with_no_branch_review_saved(self):
        with self.patch_credit(verify_common.review_credit.CREDIT_MATCHED):
            review = verify_common.review_state("some-repo", "some-branch", PLANTED_TREE, None, "/the/top")

        self.assertEqual((review["read"], review["ran"]), (True, False))


if __name__ == "__main__":
    unittest.main()

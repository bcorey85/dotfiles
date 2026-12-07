"""Checks for the reviewed-tree record: a reviewed tree keeps its credit after part of it is committed."""
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

MODULE = pathlib.Path(os.environ.get("REVIEWED_TREE_MODULE") or toolkit_paths.LIB_DIR / "reviewed_tree.py")
sys.path.insert(0, str(MODULE.parent))
module_spec = importlib.util.spec_from_file_location("reviewed_tree", MODULE)
reviewed_tree = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(reviewed_tree)

SESSION = "split-commit-session"


def git(top, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=top, check=True,
                   capture_output=True)


def git_text(top, *args):
    finished = subprocess.run(["git", *args], cwd=top, check=True, capture_output=True, text=True)
    return finished.stdout.strip()


def write(top, name, content):
    (pathlib.Path(top) / name).write_text(content)


class RepoCase(unittest.TestCase):
    """A two-file repo with one commit and a home folder of its own."""

    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        self.home = pathlib.Path(self.directory) / "home"
        self.home.mkdir()
        self.repo = pathlib.Path(self.directory) / "repo"
        self.repo.mkdir()
        patched = mock.patch.dict(os.environ, {"HOME": str(self.home), "GIT_CONFIG_GLOBAL": os.devnull,
                                               "GIT_CONFIG_SYSTEM": os.devnull})
        patched.start()
        self.addCleanup(patched.stop)
        git(self.repo, "init", "-q")
        write(self.repo, "a.txt", "a\n")
        write(self.repo, "b.txt", "b\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "base")


class SplitCommitCredit(RepoCase):
    def record_two_file_change(self):
        write(self.repo, "a.txt", "a edited\n")
        write(self.repo, "b.txt", "b edited\n")
        self.assertTrue(reviewed_tree.record_reviewed(SESSION, self.repo))

    def test_unchanged_tree_is_reviewed(self):
        self.record_two_file_change()
        self.assertTrue(reviewed_tree.is_reviewed(SESSION, self.repo))

    def test_rest_of_tree_stays_reviewed_after_one_file_is_committed(self):
        self.record_two_file_change()
        git(self.repo, "commit", "-q", "-m", "first half", "a.txt")
        self.assertTrue(reviewed_tree.is_reviewed(SESSION, self.repo))

    def test_second_commit_of_the_split_keeps_credit(self):
        self.record_two_file_change()
        git(self.repo, "commit", "-q", "-m", "first half", "a.txt")
        git(self.repo, "commit", "-q", "-am", "second half")
        self.assertTrue(reviewed_tree.is_reviewed(SESSION, self.repo))

    def test_re_record_replaces_the_stored_base_and_tree(self):
        self.record_two_file_change()
        git(self.repo, "commit", "-q", "-m", "first half", "a.txt")
        self.assertTrue(reviewed_tree.record_reviewed(SESSION, self.repo))
        git(self.repo, "commit", "-q", "-am", "second half")
        self.assertTrue(reviewed_tree.is_reviewed(SESSION, self.repo))
        write(self.repo, "a.txt", "unrelated edit\n")
        self.assertFalse(reviewed_tree.is_reviewed(SESSION, self.repo))

    def test_malformed_base_entry_is_not_reviewed(self):
        self.record_two_file_change()
        top = str(self.repo.resolve())
        reviewed_tree.base_file(SESSION).write_text(json.dumps({top: "junk"}))
        git(self.repo, "commit", "-q", "-m", "first half", "a.txt")
        self.assertFalse(reviewed_tree.is_reviewed(SESSION, self.repo))

    def test_non_string_base_value_is_not_reviewed(self):
        self.record_two_file_change()
        top = str(self.repo.resolve())
        tree_hash = reviewed_tree.reviewed_fingerprint(self.repo)[1]
        reviewed_tree.base_file(SESSION).write_text(json.dumps({top: {"base": 7, "tree": tree_hash}}))
        git(self.repo, "commit", "-q", "-m", "first half", "a.txt")
        self.assertFalse(reviewed_tree.is_reviewed(SESSION, self.repo))

    def test_stored_tree_taken_before_a_commit_stores_no_base(self):
        write(self.repo, "a.txt", "a edited\n")
        write(self.repo, "b.txt", "b edited\n")
        stored = reviewed_tree.reviewed_fingerprint(self.repo)
        git(self.repo, "commit", "-q", "-m", "first half", "a.txt")
        self.assertTrue(reviewed_tree.record_reviewed(SESSION, self.repo, tree=stored))
        self.assertFalse(reviewed_tree.base_file(SESSION).exists())
        git(self.repo, "commit", "-q", "-am", "second half")
        self.assertFalse(reviewed_tree.is_reviewed(SESSION, self.repo))

    def test_a_record_that_stores_no_base_drops_the_earlier_base(self):
        self.record_two_file_change()
        top = str(self.repo.resolve())
        self.assertIn(top, json.loads(reviewed_tree.base_file(SESSION).read_text()))
        second_tree = reviewed_tree.reviewed_fingerprint(self.repo)
        git(self.repo, "commit", "-q", "-m", "first half", "a.txt")
        self.assertTrue(reviewed_tree.record_reviewed(SESSION, self.repo, tree=second_tree))
        self.assertNotIn(top, json.loads(reviewed_tree.base_file(SESSION).read_text()))
        git(self.repo, "commit", "-q", "-am", "second half")
        self.assertFalse(reviewed_tree.is_reviewed(SESSION, self.repo))

    def test_stored_tree_taken_at_current_head_stores_base_and_credits_split(self):
        write(self.repo, "a.txt", "a edited\n")
        write(self.repo, "b.txt", "b edited\n")
        stored = reviewed_tree.reviewed_fingerprint(self.repo)
        self.assertTrue(reviewed_tree.record_reviewed(SESSION, self.repo, tree=stored))
        self.assertTrue(reviewed_tree.base_file(SESSION).exists())
        git(self.repo, "commit", "-q", "-m", "first half", "a.txt")
        git(self.repo, "commit", "-q", "-am", "second half")
        self.assertTrue(reviewed_tree.is_reviewed(SESSION, self.repo))

    def test_new_file_split_across_commits_stays_reviewed(self):
        write(self.repo, "new.txt", "new\n")
        write(self.repo, "b.txt", "b edited\n")
        self.assertTrue(reviewed_tree.record_reviewed(SESSION, self.repo))
        git(self.repo, "add", "new.txt")
        git(self.repo, "commit", "-q", "-m", "first half", "new.txt")
        self.assertTrue(reviewed_tree.is_reviewed(SESSION, self.repo))

    def test_edit_after_first_commit_is_not_reviewed(self):
        self.record_two_file_change()
        git(self.repo, "commit", "-q", "-m", "first half", "a.txt")
        write(self.repo, "b.txt", "b edited again\n")
        self.assertFalse(reviewed_tree.is_reviewed(SESSION, self.repo))

    def test_edit_before_first_commit_is_not_reviewed(self):
        self.record_two_file_change()
        write(self.repo, "a.txt", "a edited again\n")
        git(self.repo, "commit", "-q", "-m", "first half", "a.txt")
        self.assertFalse(reviewed_tree.is_reviewed(SESSION, self.repo))

    def test_head_that_is_not_a_descendant_of_the_base_is_not_reviewed(self):
        self.record_two_file_change()
        git(self.repo, "checkout", "-q", "--orphan", "other")
        git(self.repo, "rm", "-rfq", "--cached", ".")
        write(self.repo, "a.txt", "a edited\n")
        write(self.repo, "b.txt", "b edited\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "unrelated root")
        self.assertFalse(reviewed_tree.is_reviewed(SESSION, self.repo))

    def test_missing_base_file_falls_back_to_the_head_check(self):
        self.record_two_file_change()
        reviewed_tree.base_file(SESSION).unlink()
        self.assertTrue(reviewed_tree.is_reviewed(SESSION, self.repo))
        git(self.repo, "commit", "-q", "-m", "first half", "a.txt")
        self.assertFalse(reviewed_tree.is_reviewed(SESSION, self.repo))

    def test_unborn_repo_records_no_base_and_is_not_reviewed(self):
        unborn = pathlib.Path(self.directory) / "unborn"
        unborn.mkdir()
        git(unborn, "init", "-q")
        write(unborn, "x.txt", "x\n")
        self.assertFalse(reviewed_tree.record_reviewed(SESSION, unborn))
        self.assertFalse(reviewed_tree.base_file(SESSION).exists())
        self.assertFalse(reviewed_tree.is_reviewed(SESSION, unborn))

    def test_clean_tree_record_does_not_credit_other_session_or_later_commit(self):
        self.assertTrue(reviewed_tree.record_reviewed(SESSION, self.repo))
        self.assertTrue(reviewed_tree.is_reviewed(SESSION, self.repo))
        self.assertFalse(reviewed_tree.is_reviewed("other-session", self.repo))

        write(self.repo, "a.txt", "a committed\n")
        git(self.repo, "commit", "-q", "-am", "later commit")
        self.assertFalse(reviewed_tree.is_reviewed(SESSION, self.repo))
        self.assertFalse(reviewed_tree.is_reviewed("other-session", self.repo))


class ReviewableBaseTest(RepoCase):
    """newest_reviewable_base starts a review where the unpushed commits start, not at a stale recorded base."""

    def head(self):
        found = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, check=True, capture_output=True, text=True)
        return found.stdout.strip()

    def push_to_upstream(self):
        upstream = pathlib.Path(self.directory) / "upstream.git"
        git(self.directory, "init", "--bare", "-q", str(upstream))
        git(self.repo, "branch", "-M", "work")
        git(self.repo, "remote", "add", "origin", str(upstream))
        git(self.repo, "push", "-q", "-u", "origin", "work")

    def test_upstream_merge_base_wins_over_an_older_recorded_base(self):
        recorded_base = self.head()
        write(self.repo, "a.txt", "a reviewed\n")
        self.assertTrue(reviewed_tree.record_reviewed(SESSION, self.repo))
        git(self.repo, "commit", "-q", "-am", "reviewed change")
        pushed = self.head()
        self.push_to_upstream()
        write(self.repo, "b.txt", "b unpushed\n")
        git(self.repo, "commit", "-q", "-am", "unpushed")

        found = reviewed_tree.newest_reviewable_base(self.repo)

        self.assertEqual(found, pushed)
        self.assertNotEqual(found, recorded_base)
        self.assertEqual(reviewed_tree.reviewable_base(self.repo), (pushed, False))

    def test_upstream_merge_base_is_the_base_when_no_review_recorded_one(self):
        pushed = self.head()
        self.push_to_upstream()
        write(self.repo, "b.txt", "b unpushed\n")
        git(self.repo, "commit", "-q", "-am", "unpushed")

        self.assertEqual(reviewed_tree.newest_reviewable_base(self.repo), pushed)
        self.assertEqual(reviewed_tree.reviewable_base(self.repo), (pushed, False))

    def test_recorded_base_newer_than_the_upstream_merge_base_wins_and_is_flagged_recorded(self):
        self.push_to_upstream()
        write(self.repo, "c.txt", "c unpushed\n")
        git(self.repo, "add", "c.txt")
        git(self.repo, "commit", "-q", "-m", "unpushed before review")
        recorded_base = self.head()
        write(self.repo, "a.txt", "a reviewed\n")
        self.assertTrue(reviewed_tree.record_reviewed(SESSION, self.repo))
        git(self.repo, "commit", "-q", "-am", "reviewed change")
        write(self.repo, "b.txt", "b unpushed\n")
        git(self.repo, "commit", "-q", "-am", "unpushed")

        self.assertEqual(reviewed_tree.reviewable_base(self.repo), (recorded_base, True))


class WholeBranchBaseRefTest(RepoCase):
    def setUp(self):
        super().setUp()
        import review_credit
        self.review_credit = review_credit
        git(self.repo, "branch", "-M", "master")
        git(self.repo, "checkout", "-q", "-b", "feature")
        write(self.repo, "a.txt", "one\n")
        git(self.repo, "commit", "-q", "-am", "first")
        write(self.repo, "a.txt", "two\n")
        git(self.repo, "commit", "-q", "-am", "second")

    def test_a_base_at_the_branch_start_gives_the_default_ref(self):
        found = self.review_credit.whole_branch_base_ref(self.repo, "HEAD~2")
        self.assertEqual(found, "master")

    def test_a_base_after_the_branch_start_gives_itself(self):
        found = self.review_credit.whole_branch_base_ref(self.repo, "HEAD~1")
        self.assertEqual(found, "HEAD~1")

    def test_no_base_gives_the_default_ref(self):
        found = self.review_credit.whole_branch_base_ref(self.repo, None)
        self.assertEqual(found, "master")

    def test_a_narrow_base_folded_with_a_later_master_merge_gives_itself(self):
        git(self.repo, "checkout", "-q", "master")
        write(self.repo, "m.txt", "master\n")
        git(self.repo, "add", "m.txt")
        git(self.repo, "commit", "-q", "-m", "master moves")
        git(self.repo, "checkout", "-q", "feature")
        git(self.repo, "merge", "-q", "--no-edit", "master")
        narrow_tree = git_text(self.repo, "rev-parse", "HEAD~1^{tree}")
        folded = git_text(self.repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit-tree",
                          narrow_tree, "-p", "HEAD~2", "-p", "master", "-m", "folded")

        found = self.review_credit.whole_branch_base_ref(self.repo, folded)

        self.assertEqual(found, folded)


class PushCreditStateTest(unittest.TestCase):
    def state_for(self, push_state, credit_status):
        import review_credit
        credit = review_credit.CreditCheck(status=credit_status, record=None, problem=None)
        with mock.patch.object(reviewed_tree, "push_review_state", return_value=push_state), \
                mock.patch.object(review_credit, "check_credit", return_value=credit):
            return reviewed_tree.push_credit_state("/unused")

    def test_a_changed_credit_with_no_push_record_is_changed(self):
        import review_credit
        found = self.state_for(reviewed_tree.PUSH_NO_RECORD, review_credit.CREDIT_CHANGED)
        self.assertEqual(found, reviewed_tree.PUSH_CHANGED)

    def test_no_credit_and_no_push_record_is_no_record(self):
        import review_credit
        found = self.state_for(reviewed_tree.PUSH_NO_RECORD, review_credit.CREDIT_NO_RECORD)
        self.assertEqual(found, reviewed_tree.PUSH_NO_RECORD)


if __name__ == "__main__":
    unittest.main()

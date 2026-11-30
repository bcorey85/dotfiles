"""Tests for merge_free_base.py, the review base that leaves out what merge commits brought in."""
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import merge_free_base


def git(repo, *args):
    done = subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          capture_output=True, text=True, check=True)
    return done.stdout.strip()


def stage_file(repo, name, text):
    """Writes `text` at `name` and stages it; a None text removes the file and stages that."""
    if text is None:
        git(repo, "rm", "-q", "-f", "--", name)
        return
    target = repo / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    git(repo, "add", "--", name)


def commit_file(repo, name, text):
    stage_file(repo, name, text)
    git(repo, "commit", "-q", "-m", f"add {name}")


class MergeFreeBaseTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = pathlib.Path(folder.name).resolve()
        git(self.repo, "init", "-q", "-b", "main")
        commit_file(self.repo, "base.py", "base\n")
        self.base = git(self.repo, "rev-parse", "HEAD")

    def merge_integration_branch_after_a_phase_commit(self):
        git(self.repo, "checkout", "-q", "-b", "integration")
        commit_file(self.repo, "integration.py", "from the integration branch\n")
        git(self.repo, "checkout", "-q", "main")
        commit_file(self.repo, "phase.py", "the phase\n")
        git(self.repo, "merge", "-q", "--no-ff", "-m", "merge integration", "integration")

    def test_a_range_with_no_merge_commit_keeps_the_base(self):
        commit_file(self.repo, "phase.py", "the phase\n")

        self.assertEqual(merge_free_base.merge_free_base(self.repo, self.base), self.base)

    def test_a_merge_commit_gives_a_base_whose_diff_holds_only_the_phase_change(self):
        self.merge_integration_branch_after_a_phase_commit()

        review_base = merge_free_base.merge_free_base(self.repo, self.base)

        self.assertNotEqual(review_base, self.base)
        self.assertEqual(git(self.repo, "diff", "--name-only", review_base).splitlines(), ["phase.py"])

    def test_the_synthetic_base_is_no_ref(self):
        self.merge_integration_branch_after_a_phase_commit()
        refs_before = git(self.repo, "for-each-ref")

        merge_free_base.merge_free_base(self.repo, self.base)

        self.assertEqual(git(self.repo, "for-each-ref"), refs_before)

    def test_a_merged_in_parent_that_cannot_merge_into_the_base_names_the_merge(self):
        git(self.repo, "checkout", "-q", "--orphan", "unrelated")
        commit_file(self.repo, "base.py", "an unrelated history\n")
        git(self.repo, "checkout", "-q", "main")
        git(self.repo, "merge", "-q", "--allow-unrelated-histories", "-X", "ours", "-m", "merge unrelated", "unrelated")
        merge = git(self.repo, "rev-parse", "HEAD")

        with self.assertRaises(merge_free_base.MergeConflictError) as raised:
            merge_free_base.merge_free_base(self.repo, self.base)

        self.assertEqual(raised.exception.merge, merge)
        self.assertIn(merge, str(raised.exception))
        self.assertIn("base.py", str(raised.exception))

    def test_a_signing_config_does_not_stop_the_synthetic_commit(self):
        self.merge_integration_branch_after_a_phase_commit()
        git(self.repo, "config", "commit.gpgsign", "true")
        git(self.repo, "config", "gpg.program", "/bin/false")

        review_base = merge_free_base.merge_free_base(self.repo, self.base)

        self.assertEqual(git(self.repo, "diff", "--name-only", review_base).splitlines(), ["phase.py"])

    def test_a_merge_inside_the_merged_in_branch_is_not_folded_in_a_second_time(self):
        git(self.repo, "checkout", "-q", "-b", "integration")
        git(self.repo, "checkout", "-q", "-b", "feature")
        commit_file(self.repo, "h.py", "X\n")
        git(self.repo, "checkout", "-q", "integration")
        git(self.repo, "merge", "-q", "--no-ff", "-m", "merge feature", "feature")
        commit_file(self.repo, "h.py", "Y\n")
        git(self.repo, "checkout", "-q", "main")
        commit_file(self.repo, "phase.py", "the phase\n")
        git(self.repo, "merge", "-q", "--no-ff", "-m", "merge integration", "integration")

        review_base = merge_free_base.merge_free_base(self.repo, self.base)

        self.assertEqual(git(self.repo, "diff", "--name-only", review_base).splitlines(), ["phase.py"])

    def test_two_merges_each_fold_onto_the_result_of_the_one_before(self):
        commit_file(self.repo, "phase.py", "the phase\n")
        for name in ("a.py", "b.py"):
            git(self.repo, "checkout", "-q", "-b", f"side-{name}", self.base)
            commit_file(self.repo, name, f"{name}\n")
            git(self.repo, "checkout", "-q", "main")
            git(self.repo, "merge", "-q", "--no-ff", "-m", f"merge {name}", f"side-{name}")

        review_base = merge_free_base.merge_free_base(self.repo, self.base)

        self.assertEqual(git(self.repo, "diff", "--name-only", review_base).splitlines(), ["phase.py"])

    def test_a_base_git_cannot_list_a_range_for_raises_and_does_not_keep_the_base(self):
        with self.assertRaises(merge_free_base.MergeBaseGitError) as raised:
            merge_free_base.merge_free_base(self.repo, "no-such-ref")

        self.assertIn("no-such-ref", str(raised.exception))

    def test_a_merge_tree_failure_that_is_no_conflict_names_the_git_version_need(self):
        self.merge_integration_branch_after_a_phase_commit()
        real_git = merge_free_base._git

        def git_without_write_tree(repo, *args):
            if args[0] == "merge-tree":
                return subprocess.CompletedProcess(args, 129, "", "error: unknown option `write-tree'")
            return real_git(repo, *args)

        with (
            mock.patch.object(merge_free_base, "_git", git_without_write_tree),
            self.assertRaises(merge_free_base.MergeBaseGitError) as raised,
        ):
            merge_free_base.merge_free_base(self.repo, self.base)

        self.assertNotIsInstance(raised.exception, merge_free_base.MergeConflictError)
        self.assertIn("2.38", str(raised.exception))

    def test_a_parent_listing_failure_raises_with_gits_stderr(self):
        self.merge_integration_branch_after_a_phase_commit()
        real_git = merge_free_base._git

        def git_failing_parent_listing(repo, *args):
            if args[0] == "rev-list" and "--parents" in args:
                return subprocess.CompletedProcess(args, 128, "", "fatal: bad object")
            return real_git(repo, *args)

        with (
            mock.patch.object(merge_free_base, "_git", git_failing_parent_listing),
            self.assertRaises(merge_free_base.MergeBaseGitError) as raised,
        ):
            merge_free_base.merge_free_base(self.repo, self.base)

        self.assertIn("fatal: bad object", str(raised.exception))


PAGE = "docs/changes/changelog.md"


def commit_files(repo, files):
    """Commits `files`, a name to text map; a None text deletes the file."""
    for name, text in files.items():
        stage_file(repo, name, text)
    git(repo, "commit", "-q", "-m", "commit " + ", ".join(files))


class NotesPathConflictTest(unittest.TestCase):
    """A merged-in parent whose conflict is only in notes paths folds in with the parent's side of each."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = pathlib.Path(folder.name).resolve()
        git(self.repo, "init", "-q", "-b", "main")

    def merge_with_conflict(self, page, side_page_text="side\n", code_conflict=False, extra_pages=()):
        """The review base. `main` edits `page` (the base), then commits phase.py; `side`, forked before the base,
        edits `page` too (or deletes it when side_page_text is None); main merges side with the page conflict
        resolved to side's version. Each of `extra_pages` conflicts the same way."""
        commit_files(self.repo, {page: "base\n", "shared.py": "base\n", **dict.fromkeys(extra_pages, "base\n")})
        git(self.repo, "checkout", "-q", "-b", "side")
        side_files = {page: side_page_text, "side.py": "side\n", **dict.fromkeys(extra_pages, "side\n")}
        main_files = {page: "main\n", **dict.fromkeys(extra_pages, "main\n")}
        if code_conflict:
            side_files["shared.py"] = "side\n"
            main_files["shared.py"] = "main\n"
        commit_files(self.repo, side_files)
        git(self.repo, "checkout", "-q", "main")
        commit_files(self.repo, main_files)
        review_base = git(self.repo, "rev-parse", "HEAD")
        commit_files(self.repo, {"phase.py": "phase\n"})
        merged = subprocess.run(["git", "-C", str(self.repo), "merge", "--no-ff", "--no-commit", "side"],
                                capture_output=True, text=True, check=False)
        self.assertEqual(merged.returncode, 1, merged.stdout + merged.stderr)
        stage_file(self.repo, page, side_page_text)
        for extra in extra_pages:
            stage_file(self.repo, extra, "side\n")
        if code_conflict:
            stage_file(self.repo, "shared.py", "resolved\n")
        git(self.repo, "commit", "-q", "-m", "merge side")
        return review_base

    def merge_side_keeping_main(self):
        """Merges `side` into main with no content change, so folding it into the base re-creates the conflicts."""
        git(self.repo, "merge", "-q", "--no-ff", "-s", "ours", "-m", "merge side", "side")

    def test_a_conflict_that_names_no_path_raises_with_git_stderr_or_a_fixed_message(self):
        no_paths = merge_free_base.MergeTreeResult("t" * 40, [], [])
        cases = [("", "git named no conflicted path"), ("  merge-tree said no\n", "merge-tree said no")]
        for stderr, expected in cases:
            with self.subTest(stderr=stderr):
                with self.assertRaises(merge_free_base.MergeConflictError) as raised:
                    merge_free_base.resolve_notes_conflicts(self.repo, "m" * 40, "p" * 40, no_paths, stderr)

                self.assertIn(expected, str(raised.exception))

    def test_a_conflict_only_in_a_page_folds_with_the_parents_page_and_the_diff_holds_the_branchs_own_change(self):
        base = self.merge_with_conflict(PAGE)

        review_base = merge_free_base.merge_free_base(self.repo, base)

        self.assertEqual(git(self.repo, "diff", "--name-only", review_base).splitlines(), ["phase.py"])
        self.assertEqual(git(self.repo, "show", f"{review_base}:{PAGE}"), "side")

    def test_the_repos_own_index_is_left_as_it_was(self):
        base = self.merge_with_conflict(PAGE)
        index_before = git(self.repo, "ls-files", "--stage")

        merge_free_base.merge_free_base(self.repo, base)

        self.assertEqual(git(self.repo, "ls-files", "--stage"), index_before)

    def test_a_page_the_parent_deleted_is_deleted_in_the_review_base(self):
        base = self.merge_with_conflict(PAGE, side_page_text=None)

        review_base = merge_free_base.merge_free_base(self.repo, base)

        listed = git(self.repo, "ls-tree", "-r", "--name-only", review_base).splitlines()
        self.assertNotIn(PAGE, listed)
        self.assertEqual(git(self.repo, "diff", "--name-only", review_base).splitlines(), ["phase.py"])

    def assert_page_folds(self, page):
        base = self.merge_with_conflict(page)

        review_base = merge_free_base.merge_free_base(self.repo, base)

        self.assertEqual(git(self.repo, "-c", "core.quotepath=off", "diff", "--name-only",
                             review_base).splitlines(), ["phase.py"])
        self.assertEqual(git(self.repo, "show", f"{review_base}:{page}"), "side")

    def test_a_nested_page_name_folds(self):
        self.assert_page_folds("docs/a/b/c/changelog.md")

    def test_a_non_ascii_page_name_folds(self):
        self.assert_page_folds("docs/déjà vu/页面 \"quoted\".md")

    def test_a_path_the_committed_notes_list_names_counts_as_a_page(self):
        page = "generated/overview.md"
        commit_files(self.repo, {".claude/notes-paths": "generated/\n"})
        base = self.merge_with_conflict(page)

        review_base = merge_free_base.merge_free_base(self.repo, base)

        self.assertEqual(git(self.repo, "diff", "--name-only", review_base).splitlines(), ["phase.py"])

    def test_a_code_file_conflict_beside_a_page_conflict_still_raises_naming_both(self):
        base = self.merge_with_conflict(PAGE, code_conflict=True)

        with self.assertRaises(merge_free_base.MergeConflictError) as raised:
            merge_free_base.merge_free_base(self.repo, base)

        self.assertIn("shared.py", str(raised.exception))
        self.assertIn(PAGE, str(raised.exception))

    def test_a_markdown_file_outside_docs_and_the_list_is_no_page(self):
        base = self.merge_with_conflict("README.md")

        with self.assertRaises(merge_free_base.MergeConflictError) as raised:
            merge_free_base.merge_free_base(self.repo, base)

        self.assertIn("README.md", str(raised.exception))

    def test_a_code_conflict_git_lists_no_stage_entry_for_raises_beside_a_page_conflict(self):
        same_text = "one\ntwo\nthree\nfour\n"
        commit_files(self.repo, {"src/x.py": same_text, "src/y.py": same_text + "y\n", PAGE: "orig\n"})
        git(self.repo, "checkout", "-q", "-b", "side")
        commit_files(self.repo, {"src/new.py": "new\n", PAGE: "side\n"})
        git(self.repo, "checkout", "-q", "main")
        commit_files(self.repo, {"a/x.py": same_text, "b/y.py": same_text + "y\n", "src/x.py": None,
                                 "src/y.py": None, PAGE: "main\n"})
        base = git(self.repo, "rev-parse", "HEAD")
        commit_files(self.repo, {"phase.py": "phase\n"})
        self.merge_side_keeping_main()
        folded = subprocess.run(["git", "-C", str(self.repo), "merge-tree", "--write-tree", "-z",
                                 "--allow-unrelated-histories", base, "side"], capture_output=True, text=True,
                                check=False)
        merge_result = merge_free_base.parse_merge_tree(folded.stdout)
        staged_paths = {entry.path for entry in merge_result.entries}
        code_paths = [path for path in merge_result.conflict_paths if path.split("/")[0] == "src"]
        self.assertTrue(code_paths, "git must name a src conflict in its messages")
        self.assertFalse(staged_paths & set(code_paths), "git must list no stage entry for the src conflict")

        with self.assertRaises(merge_free_base.MergeConflictError) as raised:
            merge_free_base.merge_free_base(self.repo, base)

        self.assertIn(code_paths[0], str(raised.exception))

    def test_a_page_the_branch_renamed_takes_the_parents_version_at_the_new_name(self):
        lines = "".join(f"line {number}\n" for number in range(1, 9))
        commit_files(self.repo, {PAGE: lines})
        git(self.repo, "checkout", "-q", "-b", "side")
        side_text = lines.replace("line 1\n", "side line\n")
        commit_files(self.repo, {PAGE: side_text})
        git(self.repo, "checkout", "-q", "main")
        renamed = "docs/changes/renamed.md"
        commit_files(self.repo, {renamed: lines.replace("line 1\n", "main line\n"), PAGE: None})
        base = git(self.repo, "rev-parse", "HEAD")
        commit_files(self.repo, {"phase.py": "phase\n"})
        self.merge_side_keeping_main()

        review_base = merge_free_base.merge_free_base(self.repo, base)

        self.assertEqual(git(self.repo, "show", f"{review_base}:{renamed}"), side_text.rstrip("\n"))

    def test_a_fold_run_from_a_subfolder_takes_a_root_page_from_the_parent(self):
        base = self.merge_with_conflict(PAGE)
        subfolder = self.repo / "sub"
        subfolder.mkdir()

        review_base = merge_free_base.merge_free_base(subfolder, base)

        self.assertEqual(git(self.repo, "show", f"{review_base}:{PAGE}"), "side")
        self.assertEqual(git(self.repo, "diff", "--name-only", review_base).splitlines(), ["phase.py"])

    def test_a_fold_run_from_a_subfolder_refuses_a_code_page_named_like_a_notes_page(self):
        page = "pkg/docs/changes/p.md"
        base = self.merge_with_conflict(page)

        with self.assertRaises(merge_free_base.MergeConflictError) as raised:
            merge_free_base.merge_free_base(self.repo / "pkg", base)

        self.assertIn(page, str(raised.exception))

    def test_a_folder_outside_any_work_tree_raises_a_git_error(self):
        with tempfile.TemporaryDirectory() as outside, self.assertRaises(merge_free_base.MergeBaseGitError):
            merge_free_base.merge_free_base(pathlib.Path(outside), "HEAD")

    def test_two_conflicting_pages_each_take_the_parents_side(self):
        other = "docs/changes/other.md"
        base = self.merge_with_conflict(PAGE, extra_pages=(other,))

        review_base = merge_free_base.merge_free_base(self.repo, base)

        self.assertEqual(git(self.repo, "show", f"{review_base}:{PAGE}"), "side")
        self.assertEqual(git(self.repo, "show", f"{review_base}:{other}"), "side")
        self.assertEqual(git(self.repo, "diff", "--name-only", review_base).splitlines(), ["phase.py"])

    def test_a_code_conflict_beside_two_pages_names_each_path_once(self):
        other = "docs/changes/other.md"
        base = self.merge_with_conflict(PAGE, code_conflict=True, extra_pages=(other,))

        with self.assertRaises(merge_free_base.MergeConflictError) as raised:
            merge_free_base.merge_free_base(self.repo, base)

        for path in ("shared.py", PAGE, other):
            self.assertEqual(str(raised.exception).count(path), 1, f"{path} in: {raised.exception}")


class ResolveBaseTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = pathlib.Path(folder.name).resolve()
        git(self.repo, "init", "-q", "-b", "master")
        commit_file(self.repo, "base.py", "base\n")
        self.fork_point = git(self.repo, "rev-parse", "HEAD")

    def branch_off_with_master_ahead(self):
        git(self.repo, "checkout", "-q", "-b", "feature")
        commit_file(self.repo, "feature.py", "the branch's own change\n")
        git(self.repo, "checkout", "-q", "master")
        commit_file(self.repo, "master_only.py", "master moved\n")
        git(self.repo, "checkout", "-q", "feature")

    def test_a_base_ahead_of_the_merge_base_resolves_to_the_merge_base(self):
        self.branch_off_with_master_ahead()

        resolved = merge_free_base.resolve_base(self.repo, "master")

        self.assertEqual(resolved.given, "master")
        self.assertEqual(resolved.used, self.fork_point)

    def test_an_ancestor_base_is_used_as_given(self):
        commit_file(self.repo, "later.py", "later\n")

        resolved = merge_free_base.resolve_base(self.repo, self.fork_point)

        self.assertEqual((resolved.given, resolved.used), (self.fork_point, self.fork_point))
        self.assertIsNone(resolved.given_if_moved())

    def test_the_given_name_is_kept_and_reported_only_when_the_base_moved(self):
        self.branch_off_with_master_ahead()
        moved = merge_free_base.resolve_base(self.repo, "master", "master")
        git(self.repo, "checkout", "-q", "master")
        git(self.repo, "checkout", "-q", "-b", "later")
        commit_file(self.repo, "later.py", "later\n")
        ancestor = merge_free_base.resolve_base(self.repo, self.fork_point, "the-fork")

        self.assertEqual(moved.given_if_moved(), "master")
        self.assertEqual(ancestor.given, "the-fork")
        self.assertIsNone(ancestor.given_if_moved())

    def test_a_base_with_no_merge_base_raises_with_the_reason_and_the_recovery_command(self):
        git(self.repo, "checkout", "-q", "--orphan", "unrelated")
        commit_file(self.repo, "other.py", "an unrelated history\n")
        git(self.repo, "checkout", "-q", "master")

        with self.assertRaises(merge_free_base.NoMergeBaseError) as raised:
            merge_free_base.resolve_base(self.repo, "unrelated")

        message = str(raised.exception)
        self.assertIn("no merge base", message)
        self.assertIn("git merge-base HEAD unrelated", message)

    def test_a_base_git_cannot_resolve_raises_the_git_error(self):
        with self.assertRaises(merge_free_base.MergeBaseGitError):
            merge_free_base.resolve_base(self.repo, "no-such-ref")


if __name__ == "__main__":
    unittest.main()

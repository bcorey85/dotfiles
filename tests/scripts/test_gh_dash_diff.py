"""gh-dash-diff runs hunk in a folder that holds the PR's code, and leaves no worktree behind unless it was edited."""

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

import toolkit_paths
from stubs import copy_script_lib_modules, make_repo_with_origin, write_stub

SCRIPT = toolkit_paths.REPO_ROOT / "scripts" / ".local" / "bin" / "gh-dash-diff"
GH_STUB = """
case "$2" in
    view) printf '%s\\t%s\\t%s\\n' "$PR_COMMIT" "$FROM_FORK" "$PR_BRANCH" ;;
    diff) echo "the pr diff" ;;
esac
"""
HUNK_STUB = """
pwd -P > "$RECORD/folder"
cat > "$RECORD/diff"
cat code.txt > "$RECORD/code" 2>/dev/null
[ -z "${EDIT:-}" ] || echo edited > code.txt
[ -z "${COMMIT:-}" ] || git commit -q --allow-empty -m mine
"""


class GhDashDiffTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = pathlib.Path(tmp.name).resolve()
        self.clone = self.home / "dev" / "app"
        self.clone.parent.mkdir()
        self.elsewhere = self.home / "elsewhere"
        self.elsewhere.mkdir()
        self.record = self.home / "record"
        self.record.mkdir()

        bin_dir = self.home / "install" / "bin"
        bin_dir.mkdir(parents=True)
        self.script = bin_dir / SCRIPT.name
        shutil.copy(SCRIPT, self.script)
        copy_script_lib_modules(bin_dir.parent, "main-checkout.bash", "mise-shims.bash")
        write_stub(bin_dir.parent / "lib" / "hunk_keybindings.py", "exit 0")
        stubs = self.home / ".local" / "bin"
        stubs.mkdir(parents=True)
        write_stub(stubs / "gh", GH_STUB)
        write_stub(stubs / "hunk", HUNK_STUB)

        self.env = {
            "HOME": str(self.home),
            "PATH": os.environ["PATH"],
            "RECORD": str(self.record),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "T",
            "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "T",
            "GIT_COMMITTER_EMAIL": "t@example.invalid",
        }
        origin = make_repo_with_origin(self.git, self.home, self.clone)
        github = self.home / "acme" / "app.git"
        github.parent.mkdir()
        origin.rename(github)
        self.git(self.clone, "remote", "set-url", "origin", str(github))

        self.git(self.clone, "checkout", "-q", "-b", "feature")
        self.pr_commit = self.commit_code("from the pr")
        self.git(self.clone, "push", "-q", "origin", "HEAD:refs/pull/7/head")
        self.git(self.clone, "checkout", "-q", "main")
        self.throwaway = self.home / ".cache" / "gh-dash-diff" / "acme-app-7"

    def git(self, folder, *args):
        return subprocess.run(
            ["git", "-C", str(folder), *args], env=self.env, check=True, capture_output=True, text=True, timeout=30
        ).stdout.strip()

    def commit_code(self, text):
        (self.clone / "code.txt").write_text(text + "\n")
        self.git(self.clone, "add", "code.txt")
        self.git(self.clone, "commit", "-q", "-m", text)
        return self.git(self.clone, "rev-parse", "HEAD")

    def review(self, repo="acme/app", from_fork="false", branch="feature", **extra):
        env = {**self.env, "PR_COMMIT": self.pr_commit, "FROM_FORK": from_fork, "PR_BRANCH": branch, **extra}
        finished = subprocess.run(
            [str(self.script), repo, "7"],
            env=env,
            cwd=self.elsewhere,
            input="\n\n",
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(0, finished.returncode, finished.stderr)
        self.assertEqual("the pr diff\n", (self.record / "diff").read_text())
        return finished.stderr

    def reviewed_folder(self):
        return pathlib.Path((self.record / "folder").read_text().strip())

    def test_a_worktree_on_the_pr_branch_is_used_and_kept(self):
        worktree = self.home / "dev" / "app-7"
        self.git(self.clone, "worktree", "add", "-q", str(worktree), "feature")

        messages = self.review()

        self.assertEqual(worktree, self.reviewed_folder())
        self.assertTrue(worktree.is_dir())
        self.assertFalse(self.throwaway.exists())
        self.assertNotIn("latest commit", messages)

    def test_a_worktree_behind_the_pr_warns(self):
        self.git(self.clone, "branch", "-f", "feature", "main")
        self.git(self.clone, "checkout", "-q", "feature")

        messages = self.review()

        self.assertEqual(self.clone, self.reviewed_folder())
        self.assertIn("does not have the PR's latest commit", messages)

    def test_with_no_worktree_a_throwaway_holds_the_pr_code_and_then_goes(self):
        self.review()

        self.assertEqual(self.throwaway, self.reviewed_folder())
        self.assertEqual("from the pr\n", (self.record / "code").read_text())
        self.assertFalse(self.throwaway.exists())
        self.assertNotIn(str(self.throwaway), self.git(self.clone, "worktree", "list"))

    def test_a_fork_branch_never_matches_a_local_branch_of_the_same_name(self):
        self.review(from_fork="true", branch="main")

        self.assertEqual(self.throwaway, self.reviewed_folder())

    def test_an_edited_throwaway_is_kept_and_opened_again(self):
        self.assertIn("kept", self.review(EDIT="1"))
        self.assertEqual("edited\n", (self.throwaway / "code.txt").read_text())

        self.review()

        self.assertEqual("edited\n", (self.record / "code").read_text())
        self.assertTrue(self.throwaway.is_dir())

    def test_a_throwaway_with_a_new_commit_is_kept(self):
        self.review(COMMIT="1")

        self.assertTrue(self.throwaway.is_dir())

    def test_a_hook_the_pr_can_change_does_not_run(self):
        hooks = self.home / "hooks"
        hooks.mkdir()
        write_stub(hooks / "post-checkout", 'touch "$RECORD/hook-ran"')
        self.git(self.clone, "config", "core.hooksPath", str(hooks))

        self.review()

        self.assertFalse((self.record / "hook-ran").exists())

    def test_with_no_clone_the_diff_still_opens_with_a_note(self):
        messages = self.review(repo="other/app")

        self.assertEqual(self.elsewhere, self.reviewed_folder())
        self.assertIn("no local clone of other/app", messages)


if __name__ == "__main__":
    unittest.main()

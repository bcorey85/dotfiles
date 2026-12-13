"""worktree_pushed against a real bare origin: which commits of a branch tip no head of origin holds."""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

from stubs import SCRIPT_LIB_DIR, write_stub

LIB_FOLDER = pathlib.Path(os.environ.get("WORKTREE_LIB") or SCRIPT_LIB_DIR)
sys.path.insert(0, str(LIB_FOLDER))

import worktree_pushed  # noqa: E402

REAL_GIT = shutil.which("git")
GIT_ENV = {
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


class PushedVerdictTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name).resolve()
        environment = mock.patch.dict(os.environ, GIT_ENV)
        environment.start()
        self.addCleanup(environment.stop)
        self.origin = self.root / "origin.git"
        self.main = self.root / "repo"
        self.git(self.root, "init", "--bare", "-b", "main", str(self.origin))
        self.git(self.root, "init", "-b", "main", str(self.main))
        self.commit("base.txt")
        self.git(self.main, "remote", "add", "origin", str(self.origin))
        self.git(self.main, "push", "-q", "-u", "origin", "main")
        self.repo = types.SimpleNamespace(main_path=str(self.main))

    def git(self, folder, *args):
        done = subprocess.run([REAL_GIT, "-C", str(folder), *args], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def commit(self, name):
        (self.main / name).write_text("x\n")
        self.git(self.main, "add", name)
        self.git(self.main, "commit", "-q", "-m", name)

    def branch_with_commits(self, name, commits=1):
        self.git(self.main, "checkout", "-q", "-b", name, "main")
        for number in range(commits):
            self.commit(f"{name}-{number}.txt")
        tip = self.git(self.main, "rev-parse", "HEAD")
        self.git(self.main, "checkout", "-q", "main")
        return tip

    def advance_origin_branch(self, branch, name, tag=None, force=False):
        """From a second clone, commit `name` on origin's `branch` (rewriting it when `force`), tagged `tag`."""
        other = self.root / "other"
        if not other.exists():
            self.git(self.root, "clone", "-q", str(self.origin), str(other))
        start = "origin/main" if force else f"origin/{branch}"
        self.git(other, "checkout", "-q", "-B", branch, start)
        (other / name).write_text("y\n")
        self.git(other, "add", name)
        self.git(other, "commit", "-q", "-m", name)
        if tag:
            self.git(other, "tag", tag)
        self.git(other, "push", "-q", "--force", "--tags", "origin", branch)

    def verdict(self, branch, tip):
        return worktree_pushed.pushed_verdict(self.repo, branch, tip)

    def test_a_fresh_branch_with_no_commits_is_pushed(self):
        tip = self.git(self.main, "rev-parse", "main")

        self.assertEqual(self.verdict("fresh", tip).unpushed_count, 0)

    def test_unpushed_commits_are_counted(self):
        tip = self.branch_with_commits("lane", 3)

        self.assertEqual(self.verdict("lane", tip), worktree_pushed.PushedVerdict(unpushed_count=3))

    def test_a_branch_pushed_by_name_without_an_upstream_is_pushed(self):
        tip = self.branch_with_commits("lane", 2)
        self.git(self.main, "push", "-q", "origin", "lane")

        self.assertEqual(self.verdict("lane", tip).unpushed_count, 0)

    def test_a_deleted_remote_branch_with_a_stale_tracking_ref_is_unpushed(self):
        tip = self.branch_with_commits("lane")
        self.git(self.main, "push", "-q", "origin", "lane")
        self.git(self.main, "fetch", "-q", "origin")
        self.git(self.origin, "branch", "-q", "-D", "lane")

        self.assertEqual(self.verdict("lane", tip).unpushed_count, 1)

    def test_a_deleted_remote_branch_merged_into_the_default_is_pushed(self):
        tip = self.branch_with_commits("lane")
        self.git(self.main, "push", "-q", "origin", "lane")
        self.git(self.main, "merge", "-q", "--ff-only", "lane")
        self.git(self.main, "push", "-q", "origin", "main")
        self.git(self.origin, "branch", "-q", "-D", "lane")

        self.assertEqual(self.verdict("lane", tip).unpushed_count, 0)

    def test_a_remote_branch_ahead_of_the_tip_is_pushed(self):
        tip = self.branch_with_commits("lane")
        self.git(self.main, "push", "-q", "origin", "lane")
        self.advance_origin_branch("lane", "more.txt")

        self.assertEqual(self.verdict("lane", tip).unpushed_count, 0)

    def test_a_force_pushed_remote_branch_leaves_the_old_tip_unpushed(self):
        tip = self.branch_with_commits("lane")
        self.git(self.main, "push", "-q", "origin", "lane")
        self.advance_origin_branch("lane", "rewritten.txt", force=True)

        self.assertEqual(self.verdict("lane", tip).unpushed_count, 1)

    def test_a_branch_merged_into_a_pushed_integration_branch_is_pushed(self):
        tip = self.branch_with_commits("lane")
        self.git(self.main, "checkout", "-q", "-b", "integration", "main")
        self.git(self.main, "merge", "-q", "--no-ff", "--no-edit", "lane")
        self.git(self.main, "push", "-q", "origin", "integration")
        self.git(self.main, "checkout", "-q", "main")

        self.assertEqual(self.verdict("lane", tip).unpushed_count, 0)

    def test_a_branch_merged_only_into_a_local_integration_branch_is_unpushed(self):
        tip = self.branch_with_commits("lane")
        self.git(self.main, "checkout", "-q", "-b", "integration", "main")
        self.git(self.main, "merge", "-q", "--no-ff", "--no-edit", "lane")
        self.git(self.main, "checkout", "-q", "main")

        self.assertEqual(self.verdict("lane", tip).unpushed_count, 1)

    def test_no_tracking_ref_is_written(self):
        tip = self.branch_with_commits("lane")
        self.git(self.main, "push", "-q", "origin", "lane")
        self.git(self.main, "fetch", "-q", "origin")
        self.git(self.main, "config", "remote.origin.tagOpt", "--tags")
        self.advance_origin_branch("lane", "more.txt", tag="v1")
        before = self.git(self.main, "for-each-ref")

        self.verdict("lane", tip)

        self.assertEqual(self.git(self.main, "for-each-ref"), before)

    def test_origin_without_the_own_branch_makes_no_fetch_call(self):
        tip = self.branch_with_commits("lane")
        log = self.root / "git.log"
        self.stub_git(f'echo "$@" >> {log}\nexec {REAL_GIT} "$@"')

        self.verdict("lane", tip)

        calls = log.read_text().splitlines()
        self.assertTrue(any("ls-remote" in call for call in calls), calls)
        self.assertEqual([call for call in calls if " fetch " in f" {call} "], [])

    def test_an_unresolvable_tip_is_an_error(self):
        result = self.verdict("lane", "0" * 40)

        self.assertIsNone(result.unpushed_count)
        self.assertIn("does not resolve to a commit", result.error)

    def stub_git(self, script):
        stub_dir = self.root / "git-bin"
        stub_dir.mkdir(exist_ok=True)
        write_stub(stub_dir / "git", script)
        path = f"{stub_dir}{os.pathsep}{os.environ['PATH']}"
        patched = mock.patch.dict(os.environ, {"PATH": path})
        patched.start()
        self.addCleanup(patched.stop)

    def test_a_failed_ls_remote_is_an_error(self):
        tip = self.branch_with_commits("lane")
        self.stub_git(f'[ "$3" = ls-remote ] && {{ echo "fatal: no route" >&2; exit 128; }}\nexec {REAL_GIT} "$@"')

        result = self.verdict("lane", tip)

        self.assertIsNone(result.unpushed_count)
        self.assertIn("git ls-remote --heads origin failed: fatal: no route", result.error)

    def test_a_timed_out_ls_remote_is_an_error(self):
        tip = self.branch_with_commits("lane")
        self.stub_git(f'[ "$3" = ls-remote ] && sleep 5\nexec {REAL_GIT} "$@"')

        started = time.monotonic()
        with mock.patch.object(worktree_pushed, "FETCH_TIMEOUT_SECONDS", 1):
            result = self.verdict("lane", tip)

        self.assertLess(time.monotonic() - started, 4, "the ls-remote timeout was not applied")
        self.assertIsNone(result.unpushed_count)
        self.assertIn("git ls-remote --heads origin failed", result.error)

    def test_a_malformed_ls_remote_line_is_an_error(self):
        tip = self.branch_with_commits("lane")
        self.stub_git(f'[ "$3" = ls-remote ] && {{ echo "not a head line"; exit 0; }}\nexec {REAL_GIT} "$@"')

        result = self.verdict("lane", tip)

        self.assertIsNone(result.unpushed_count)
        self.assertIn("is not `<hash><tab><ref>`", result.error)
        self.assertIn("not a head line", result.error)

    def test_an_origin_with_no_heads_holds_none_of_the_commits(self):
        tip = self.branch_with_commits("lane", 2)
        self.git(self.origin, "update-ref", "-d", "refs/heads/main")

        result = self.verdict("lane", tip)

        reachable = int(self.git(self.main, "rev-list", "--count", tip))
        self.assertEqual(result, worktree_pushed.PushedVerdict(unpushed_count=reachable))

    def test_a_failed_fetch_of_the_own_branch_is_an_error(self):
        tip = self.branch_with_commits("lane")
        self.git(self.main, "push", "-q", "origin", "lane")
        self.stub_git(f'[ "$3" = fetch ] && {{ echo "fatal: gone" >&2; exit 128; }}\nexec {REAL_GIT} "$@"')

        result = self.verdict("lane", tip)

        self.assertIsNone(result.unpushed_count)
        self.assertIn("git fetch origin refs/heads/lane failed", result.error)


class ParseHeadLineTest(unittest.TestCase):
    def test_a_well_formed_line_gives_ref_and_hash(self):
        line = f"{'a' * 40}\trefs/heads/feature/x"

        self.assertEqual(worktree_pushed.parse_head_line(line), ("refs/heads/feature/x", "a" * 40))

    def test_a_sha256_hash_is_accepted(self):
        self.assertIsNotNone(worktree_pushed.parse_head_line(f"{'b' * 64}\trefs/heads/x"))

    def test_malformed_lines_give_none(self):
        for line in (
            "",
            "abc\trefs/heads/x",
            f"{'g' * 40}\trefs/heads/x",
            f"{'a' * 40}\trefs/tags/x",
            f"{'a' * 40} refs/heads/x",
        ):
            with self.subTest(line):
                self.assertIsNone(worktree_pushed.parse_head_line(line))


if __name__ == "__main__":
    unittest.main()

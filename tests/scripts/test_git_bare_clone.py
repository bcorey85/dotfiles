"""Tests for git-bare-clone and bare-repo layout integration."""

import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

SCRIPT = toolkit_paths.REPO_ROOT / "scripts" / ".local" / "bin" / "git-bare-clone"


def run_git(cwd, *args):
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@t",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_SYSTEM": "/dev/null",
        },
    )


class GitBareCloneTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name)
        self.origin = self.root / "origin.git"
        run_git(self.root, "init", "-q", "--bare", "-b", "main", str(self.origin))
        seed = self.root / "seed"
        run_git(self.root, "clone", "-q", str(self.origin), str(seed))
        (seed / "README.md").write_text("hello\n")
        run_git(seed, "add", "README.md")
        run_git(seed, "commit", "-q", "-m", "initial")
        run_git(seed, "push", "-q", "origin", "main")

    def test_relative_destination_places_the_worktree_directly_under_it(self):
        subprocess.run([SCRIPT, self.origin, "demo"], cwd=self.root, check=True, capture_output=True)
        worktrees = run_git(self.root / "demo", "worktree", "list", "--porcelain").stdout.splitlines()
        self.assertIn(f"worktree {self.root.resolve()}/demo/main", worktrees)
        self.assertEqual((self.root / "demo/main/README.md").read_text(), "hello\n")

    def test_clone_creates_bare_layout_and_protects_default_worktree(self):
        if str(toolkit_paths.LIB_DIR) not in sys.path:
            sys.path.insert(0, str(toolkit_paths.LIB_DIR))
        import git_calls
        import script_core

        target = self.root / "demo"
        result = subprocess.run([str(SCRIPT), str(self.origin), str(target)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((target / ".bare").is_dir())
        self.assertEqual((target / ".git").read_text().strip(), "gitdir: ./.bare")
        self.assertEqual((target / "main" / "README.md").read_text(), "hello\n")

        fetch_spec = run_git(target, "config", "--get", "remote.origin.fetch").stdout.strip()
        self.assertEqual(fetch_spec, "+refs/heads/*:refs/remotes/origin/*")
        self.assertEqual(script_core.branch_worktree(target / "main", "main"), (target / "main").resolve())

        # Default-branch worktree reads as a main checkout; feature worktree reads as linked.
        self.assertFalse(git_calls.is_linked_git_folder(str(target / "main")))
        feature = target / "fix-bug"
        run_git(target, "worktree", "add", "-q", "-b", "fix/bug", str(feature), "main")
        self.assertTrue(git_calls.is_linked_git_folder(str(feature)))

    def test_convert_preserves_gitignored_files_and_refuses_dirty_repo(self):
        repo = self.root / "existing"
        run_git(self.root, "clone", "-q", str(self.origin), str(repo))
        (repo / ".gitignore").write_text(".env\n")
        run_git(repo, "add", ".gitignore")
        run_git(repo, "commit", "-q", "-m", "ignore env")
        (repo / ".env").write_text("SECRET=1\n")

        # Dirty tracked file must be refused.
        (repo / "README.md").write_text("dirty\n")
        refused = subprocess.run([str(SCRIPT), "--convert", str(repo)], capture_output=True, text=True)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("uncommitted or untracked", refused.stderr)

        run_git(repo, "checkout", "--", "README.md")
        converted = subprocess.run([str(SCRIPT), "--convert", str(repo)], capture_output=True, text=True)
        self.assertEqual(converted.returncode, 0, converted.stderr)
        self.assertTrue((repo / ".bare").is_dir())
        self.assertEqual((repo / "main" / ".env").read_text(), "SECRET=1\n")
        self.assertEqual((repo / "main" / "README.md").read_text(), "hello\n")

    def test_convert_keeps_ignored_files_inside_tracked_folders(self):
        repo = self.root / "existing"
        run_git(self.root, "clone", "-q", str(self.origin), str(repo))
        (repo / ".gitignore").write_text("local.yaml\ncache/\n")
        settings = repo / "backend" / "settings"
        settings.mkdir(parents=True)
        (settings / "base.py").write_text("base\n")
        run_git(repo, "add", ".")
        run_git(repo, "commit", "-q", "-m", "settings")
        (settings / "local.yaml").write_text("local\n")
        (settings / "cache").mkdir()
        (settings / "cache" / "entry").write_text("cached\n")
        (settings / "link.local.yaml").symlink_to("local.yaml")
        run_git(repo, "update-index", "--skip-worktree", "README.md")
        (repo / "README.md").write_text("my hidden edit\n")
        with (repo / ".git" / "info" / "exclude").open("a") as exclude:
            exclude.write("link.local.yaml\n")

        converted = subprocess.run([str(SCRIPT), "--convert", str(repo)], capture_output=True, text=True)
        self.assertEqual(converted.returncode, 0, converted.stderr)
        self.assertEqual(repo.stat().st_mode & 0o777, 0o755)
        moved = repo / "main" / "backend" / "settings"
        self.assertEqual((moved / "base.py").read_text(), "base\n")
        self.assertEqual((moved / "local.yaml").read_text(), "local\n")
        self.assertEqual((moved / "cache" / "entry").read_text(), "cached\n")
        self.assertEqual(os.readlink(moved / "link.local.yaml"), "local.yaml")
        self.assertEqual((repo / "main" / "README.md").read_text(), "my hidden edit\n")

    def test_convert_puts_the_repo_back_when_the_worktree_cannot_be_added(self):
        repo = self.root / "existing"
        run_git(self.root, "clone", "-q", str(self.origin), str(repo))
        hook = repo / ".git" / "hooks" / "post-checkout"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        config_before = (repo / ".git" / "config").read_text()
        siblings_before = sorted(self.root.iterdir())

        failed = subprocess.run([str(SCRIPT), "--convert", str(repo)], capture_output=True, text=True)

        self.assertNotEqual(failed.returncode, 0)
        self.assertIn(f"{repo.resolve()} is unchanged", failed.stderr)
        self.assertEqual((repo / ".git" / "config").read_text(), config_before)
        self.assertEqual(run_git(repo, "status", "--porcelain").stdout, "")
        self.assertEqual(run_git(repo, "worktree", "list", "--porcelain").stdout.count("worktree "), 1)
        self.assertEqual(sorted(self.root.iterdir()), siblings_before)

    @unittest.skipIf(os.geteuid() == 0, "root ignores folder permissions")
    def test_convert_says_where_the_files_are_when_a_move_fails(self):
        repo = self.root / "existing"
        run_git(self.root, "clone", "-q", str(self.origin), str(repo))
        source = repo / "src"
        source.mkdir()
        (source / "app.py").write_text("app\n")
        run_git(repo, "add", ".")
        run_git(repo, "commit", "-q", "-m", "source")
        source.chmod(0o555)
        self.addCleanup(source.chmod, 0o755)

        failed = subprocess.run([str(SCRIPT), "--convert", str(repo)], capture_output=True, text=True)

        self.assertNotEqual(failed.returncode, 0)
        staging = next(self.root.glob(".git-bare-convert.*"))
        self.assertIn(f"files already moved are in {staging.resolve()}", failed.stderr)
        self.assertIn(f"not moved yet are still in {repo.resolve()}", failed.stderr)
        self.assertTrue((staging / ".bare").is_dir())
        self.assertEqual((source / "app.py").read_text(), "app\n")


if __name__ == "__main__":
    unittest.main()

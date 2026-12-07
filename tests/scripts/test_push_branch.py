"""Checks for tools/push_branch.py: protected-branch refusal, review credit, clean merge, notes-only, and pull+push."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

PUSH_SCRIPT = pathlib.Path(os.environ.get("PUSH_BRANCH_SCRIPT") or toolkit_paths.TOOLS_DIR / "push_branch.py")
CREDIT_SCRIPT = pathlib.Path(os.environ.get("REVIEW_CREDIT_SCRIPT") or toolkit_paths.LIB_DIR / "review_credit.py")


class PushBranchCli(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        self.state_dir = pathlib.Path(self.directory) / "state"
        self.state_dir.mkdir()
        self.home = pathlib.Path(self.directory) / "home"
        self.home.mkdir()
        self.remote = pathlib.Path(self.directory) / "remote.git"
        self.repo = pathlib.Path(self.directory) / "repo"
        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "TOOLKIT_STATE_DIR": str(self.state_dir),
            "SUITES_ON_GITHUB_OFF": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
        }

        self.run_git(self.directory, "init", "--bare", "-q", str(self.remote))
        self.run_git(self.directory, "clone", "-q", str(self.remote), str(self.repo))
        self.run_git(self.repo, "checkout", "-q", "-b", "master")
        self.write_file("app.py", "base\n")
        self.write_file("other.py", "other\n")
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-q", "-m", "base")
        self.run_git(self.repo, "push", "-q", "-u", "origin", "master")
        self.run_git(self.repo, "remote", "set-head", "origin", "master")

    def run_git(self, cwd, *args):
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=cwd,
            env=self.env,
            check=True,
            capture_output=True,
            text=True,
        )

    def write_file(self, rel_path, content):
        target = self.repo / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def run_push(self, *args):
        finished = subprocess.run(
            [sys.executable, str(PUSH_SCRIPT), *args],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        return finished.returncode, json.loads(finished.stdout)

    def record_credit(self):
        finished = subprocess.run(
            [sys.executable, str(CREDIT_SCRIPT), "record", str(self.repo), "--committed"],
            env=self.env,
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(finished.stdout)

    def test_refuses_protected_and_worktree_prefix_branches(self):
        code, res = self.run_push(str(self.repo), "--dry-run")
        self.assertEqual(code, 1)
        self.assertFalse(res["allowed"])

        self.run_git(self.repo, "checkout", "-q", "-b", "worktree-temp")
        code, res = self.run_push(str(self.repo), "--dry-run")
        self.assertEqual(code, 1)
        self.assertFalse(res["allowed"])

    def test_blocks_unreviewed_code_change_and_allows_after_review_and_clean_merge(self):
        self.run_git(self.repo, "checkout", "-q", "-b", "feature/demo")
        self.write_file("app.py", "v1\n")
        self.run_git(self.repo, "add", "app.py")
        self.run_git(self.repo, "commit", "-q", "-m", "v1")
        self.record_credit()

        self.write_file("app.py", "v2-unreviewed\n")
        self.run_git(self.repo, "add", "app.py")
        self.run_git(self.repo, "commit", "-q", "-m", "v2")

        code, res = self.run_push(str(self.repo))
        self.assertEqual(code, 1)
        self.assertFalse(res["allowed"])

        self.record_credit()
        other = pathlib.Path(self.directory) / "other"
        self.run_git(self.directory, "clone", "-q", str(self.remote), str(other))
        self.run_git(other, "checkout", "-q", "master")
        (other / "other.py").write_text("upstream\n", encoding="utf-8")
        self.run_git(other, "add", "other.py")
        self.run_git(other, "commit", "-q", "-m", "upstream master")
        self.run_git(other, "push", "-q", "origin", "master")

        self.run_git(self.repo, "fetch", "-q", "origin")
        self.run_git(self.repo, "merge", "-q", "--no-edit", "origin/master")

        code, res = self.run_push(str(self.repo))
        self.assertEqual(code, 0)
        self.assertTrue(res["pushed"])
        self.assertEqual(res["reason"], "reviewed")

    def test_allows_notes_only_push_after_code_review(self):
        self.run_git(self.repo, "checkout", "-q", "-b", "feature/notes")
        self.write_file("app.py", "v1\n")
        self.run_git(self.repo, "add", "app.py")
        self.run_git(self.repo, "commit", "-q", "-m", "v1")
        self.record_credit()

        code, res = self.run_push(str(self.repo))
        self.assertEqual(code, 0)
        self.assertTrue(res["pushed"])

        self.write_file("docs/plan.md", "# updated\n")
        self.run_git(self.repo, "add", "docs/plan.md")
        self.run_git(self.repo, "commit", "-q", "-m", "docs update")

        code, res = self.run_push(str(self.repo))
        self.assertEqual(code, 0)
        self.assertTrue(res["pushed"])
        self.assertEqual(res["reason"], "notes-only")

    def test_pulls_upstream_and_pushes_in_one_call(self):
        self.run_git(self.repo, "checkout", "-q", "-b", "feature/shared")
        self.write_file("app.py", "v1\n")
        self.run_git(self.repo, "add", "app.py")
        self.run_git(self.repo, "commit", "-q", "-m", "v1")
        self.run_git(self.repo, "push", "-q", "-u", "origin", "feature/shared")

        peer = pathlib.Path(self.directory) / "peer"
        self.run_git(self.directory, "clone", "-q", str(self.remote), str(peer))
        self.run_git(peer, "checkout", "-q", "feature/shared")
        (peer / "peer.py").write_text("from peer\n", encoding="utf-8")
        self.run_git(peer, "add", "peer.py")
        self.run_git(peer, "commit", "-q", "-m", "peer commit")
        self.run_git(peer, "push", "-q", "origin", "feature/shared")

        self.write_file("local.py", "from local\n")
        self.run_git(self.repo, "add", "local.py")
        self.run_git(self.repo, "commit", "-q", "-m", "local commit")

        code, res = self.run_push(str(self.repo))
        self.assertEqual(code, 0)
        self.assertTrue(res["pushed"])
        self.assertTrue((self.repo / "peer.py").exists())


if __name__ == "__main__":
    unittest.main()

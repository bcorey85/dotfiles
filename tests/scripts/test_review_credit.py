"""Checks for lib/review_credit.py: merge-base code-path review credit across merges, doc commits, and asks."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("REVIEW_CREDIT_SCRIPT") or toolkit_paths.LIB_DIR / "review_credit.py")


class ReviewCreditCli(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        self.state_dir = pathlib.Path(self.directory) / "state"
        self.state_dir.mkdir()
        self.remote = pathlib.Path(self.directory) / "remote.git"
        self.repo = pathlib.Path(self.directory) / "repo"
        self.env = {
            **os.environ,
            "HOME": str(pathlib.Path(self.directory) / "home"),
            "TOOLKIT_STATE_DIR": str(self.state_dir),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
        }
        pathlib.Path(self.env["HOME"]).mkdir()

        self.run_git(self.directory, "init", "--bare", "-q", str(self.remote))
        self.run_git(self.directory, "clone", "-q", str(self.remote), str(self.repo))
        self.run_git(self.repo, "checkout", "-q", "-b", "master")
        self.write_file("app.py", "base\n")
        self.write_file("other.py", "other-base\n")
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-q", "-m", "base")
        self.run_git(self.repo, "push", "-q", "-u", "origin", "master")
        self.run_git(self.repo, "remote", "set-head", "origin", "master")

        self.run_git(self.repo, "checkout", "-q", "-b", "feature/work")
        self.write_file("app.py", "feature\n")
        self.run_git(self.repo, "add", "app.py")
        self.run_git(self.repo, "commit", "-q", "-m", "feature change")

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

    def run_cli(self, *args):
        finished = subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        return finished.returncode, json.loads(finished.stdout)

    def advance_origin_master(self, rel_path="other.py", content="other-updated\n"):
        other = pathlib.Path(self.directory) / "other-clone"
        self.run_git(self.directory, "clone", "-q", str(self.remote), str(other))
        self.run_git(other, "checkout", "-q", "master")
        (other / rel_path).write_text(content, encoding="utf-8")
        self.run_git(other, "add", rel_path)
        self.run_git(other, "commit", "-q", "-m", "upstream master change")
        self.run_git(other, "push", "-q", "origin", "master")
        self.run_git(self.repo, "fetch", "-q", "origin")

    def test_clean_merge_of_base_keeps_credit(self):
        code, rec = self.run_cli("record", str(self.repo), "--committed", "--by", "agy")
        self.assertEqual(code, 0)
        self.assertTrue(rec["recorded"])

        self.advance_origin_master()
        self.run_git(self.repo, "merge", "-q", "--no-edit", "origin/master")

        code, chk = self.run_cli("check", str(self.repo))
        self.assertEqual(code, 0)
        self.assertEqual(chk["status"], "matched")

    def test_hand_edit_inside_merge_commit_voids_credit(self):
        code, _ = self.run_cli("record", str(self.repo), "--committed")
        self.assertEqual(code, 0)

        self.advance_origin_master()
        self.run_git(self.repo, "merge", "-q", "--no-commit", "origin/master")
        self.write_file("app.py", "feature-plus-sneaky-edit\n")
        self.run_git(self.repo, "add", "app.py")
        self.run_git(self.repo, "commit", "-q", "-m", "merge with edit")

        code, chk = self.run_cli("check", str(self.repo))
        self.assertEqual(code, 1)
        self.assertEqual(chk["status"], "changed")

    def test_post_review_change_note_keeps_credit(self):
        code, _ = self.run_cli("record", str(self.repo), "--committed")
        self.assertEqual(code, 0)

        self.write_file("docs/changes/notes/2026-12-06-note.md", "# change note\n")
        self.run_git(self.repo, "add", "docs/changes/notes/2026-12-06-note.md")
        self.run_git(self.repo, "commit", "-q", "-m", "add change note")

        code, chk = self.run_cli("check", str(self.repo))
        self.assertEqual(code, 0)
        self.assertEqual(chk["status"], "matched")

    def test_open_asks_blocks_only_when_required(self):
        code, _ = self.run_cli("record", str(self.repo), "--committed", "--open-asks", "2")
        self.assertEqual(code, 0)

        code, chk = self.run_cli("check", str(self.repo))
        self.assertEqual(code, 0)
        self.assertEqual(chk["status"], "matched")

        code, chk = self.run_cli("check", str(self.repo), "--require-no-open-asks")
        self.assertEqual(code, 1)
        self.assertEqual(chk["status"], "open-asks")

    def test_split_commits_of_reviewed_worktree_keeps_credit(self):
        self.write_file("a.py", "part-a\n")
        self.write_file("b.py", "part-b\n")
        code, _ = self.run_cli("record", str(self.repo))
        self.assertEqual(code, 0)

        self.run_git(self.repo, "add", "a.py")
        self.run_git(self.repo, "commit", "-q", "-m", "part a")
        self.run_git(self.repo, "add", "b.py")
        self.run_git(self.repo, "commit", "-q", "-m", "part b")

        code, chk = self.run_cli("check", str(self.repo))
        self.assertEqual(code, 0)
        self.assertEqual(chk["status"], "matched")


if __name__ == "__main__":
    unittest.main()

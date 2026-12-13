"""vault-sync refuses to commit when a rebase, merge, or conflict is in progress."""

import os
import pathlib
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin" / "vault-sync"
GIT_IDENTITY = ("-c", "user.name=Test", "-c", "user.email=test@example.com")


class VaultSyncConflictGuardTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name) / "vault"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        (self.repo / "note.md").write_text("initial\n")
        subprocess.run(["git", "add", "note.md"], cwd=self.repo, check=True)
        subprocess.run(["git", *GIT_IDENTITY, "commit", "-q", "-m", "init"], cwd=self.repo, check=True)
        self.git_dir = pathlib.Path(
            subprocess.run(
                ["git", "rev-parse", "--git-dir"], cwd=self.repo, capture_output=True, text=True, check=True
            ).stdout.strip()
        )
        if not self.git_dir.is_absolute():
            self.git_dir = self.repo / self.git_dir

    def head_sha(self):
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=self.repo, capture_output=True, text=True, check=True
        ).stdout.strip()

    def test_refuses_to_commit_while_rebase_or_merge_marker_exists(self):
        before_sha = self.head_sha()
        (self.repo / "note.md").write_text("<<<<<<< HEAD\nours\n=======\ntheirs\n>>>>>>> other\n")

        for marker, is_dir in (("rebase-merge", True), ("rebase-apply", True), ("MERGE_HEAD", False)):
            with self.subTest(marker=marker):
                marker_path = self.git_dir / marker
                if is_dir:
                    marker_path.mkdir()
                else:
                    marker_path.write_text(before_sha + "\n")
                try:
                    env = {**os.environ, "VAULT_DIR": str(self.repo)}
                    finished = subprocess.run([str(SCRIPT)], env=env, capture_output=True, text=True, timeout=15)
                finally:
                    if is_dir:
                        marker_path.rmdir()
                    else:
                        marker_path.unlink()

                self.assertNotEqual(finished.returncode, 0)
                self.assertEqual(self.head_sha(), before_sha)
                status = subprocess.run(
                    ["git", "status", "--porcelain"], cwd=self.repo, capture_output=True, text=True, check=True
                ).stdout
                self.assertIn(" M note.md", status)


if __name__ == "__main__":
    unittest.main()

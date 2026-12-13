"""Checks that branch_identity.py names the branch of a detached HEAD.

Every case runs in a temp git repo.

Script location: BRANCH_IDENTITY_SCRIPT, defaulting to the script in this tree.
"""

import os
import pathlib
import subprocess
import tempfile
import unittest

import toolkit_paths

BRANCH_IDENTITY = pathlib.Path(
    os.environ.get("BRANCH_IDENTITY_SCRIPT") or toolkit_paths.CLAUDE_DIR / "scripts" / "lib" / "branch_identity.py"
)
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_SYSTEM": "/dev/null",
}
UNRESOLVED_EXIT = 4


class BranchIdentityTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.repo = pathlib.Path(temp_dir.name).resolve()
        self.git("init", "-q", "-b", "main")
        self.commit("base")

    def git(self, *args):
        done = subprocess.run(
            ["git", *args], cwd=self.repo, env={**os.environ, **GIT_ENV}, check=True, capture_output=True, text=True
        )
        return done.stdout.strip()

    def commit(self, message):
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def identify(self):
        return subprocess.run(
            ["python3", str(BRANCH_IDENTITY), str(self.repo)],
            env={**os.environ, **GIT_ENV},
            capture_output=True,
            text=True,
        )

    def test_detached_head_resolves_to_the_nearest_containing_branch_and_a_tie_fails(self):
        self.git("checkout", "-q", "-b", "feature")
        self.commit("feature work")
        self.git("checkout", "-q", "-b", "other")
        self.commit("other work")
        self.git("checkout", "-q", "--detach", "feature")

        resolved = self.identify()
        self.assertEqual((resolved.returncode, resolved.stdout.strip()), (0, "feature"), resolved.stderr)

        self.git("branch", "twin", "feature")
        tied = self.identify()
        self.assertEqual((tied.returncode, tied.stdout), (UNRESOLVED_EXIT, ""), tied.stderr)
        self.assertIn("twin", tied.stderr)

    def test_a_rebase_in_progress_names_its_branch_unless_it_started_on_a_detached_head(self):
        self.git("checkout", "-q", "-b", "feature")
        self.git("branch", "twin", "feature")
        self.git("checkout", "-q", "--detach", "feature")
        rebase_dir = self.repo / ".git" / "rebase-merge"
        rebase_dir.mkdir()
        head_name_file = rebase_dir / "head-name"

        head_name_file.write_text("refs/heads/feature\n")
        rebasing = self.identify()
        self.assertEqual((rebasing.returncode, rebasing.stdout.strip()), (0, "feature"), rebasing.stderr)

        head_name_file.write_text("detached HEAD\n")
        fell_through = self.identify()
        self.assertEqual((fell_through.returncode, fell_through.stdout), (UNRESOLVED_EXIT, ""), fell_through.stderr)


if __name__ == "__main__":
    unittest.main()

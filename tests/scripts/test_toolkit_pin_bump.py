"""toolkit-pin-bump picks the newest vMAJOR.MINOR.PATCH tag by version order."""

import os
import pathlib
import subprocess
import tempfile
import unittest

import stubs
import toolkit_paths

PIN_BUMP = pathlib.Path(
    os.environ.get("TOOLKIT_PIN_BUMP", toolkit_paths.REPO_ROOT / ".github" / "scripts" / "toolkit-pin-bump")
)


class ToolkitPinBumpTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name).resolve()
        self.env = {
            "HOME": str(self.root),
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
        }
        stub_bin = self.root / "bin"
        stub_bin.mkdir()
        stubs.write_stub(stub_bin / "gh", "exit 0")
        self.env["PATH"] = f"{stub_bin}:{os.environ['PATH']}"

    def git(self, cwd, *args):
        result = subprocess.run(["git", *args], cwd=cwd, env=self.env, check=True, capture_output=True, text=True)
        return result.stdout.strip()

    def commit(self, repo, message):
        self.git(repo, "commit", "-q", "--allow-empty", "-m", message)
        return self.git(repo, "rev-parse", "HEAD")

    def build(self, tags_in_commit_order):
        """A toolkit remote whose later commits carry the tags, and a host repo pinned to its first commit."""
        toolkit = self.root / "toolkit"
        toolkit.mkdir()
        self.git(toolkit, "init", "-q", "-b", "master")
        pin = self.commit(toolkit, "pin")
        commits = {}
        for tag in tags_in_commit_order:
            commits[tag] = self.commit(toolkit, tag)
            self.git(toolkit, "tag", tag)
        remote = self.root / "toolkit.git"
        self.git(self.root, "clone", "-q", "--bare", str(toolkit), str(remote))

        host = self.root / "host"
        host.mkdir()
        self.git(host, "init", "-q", "-b", "master")
        self.git(host, "update-index", "--add", "--cacheinfo", f"160000,{pin},agent-toolkit")
        self.git(host, "commit", "-q", "-m", "pin")
        origin = self.root / "host.git"
        self.git(self.root, "clone", "-q", "--bare", str(host), str(origin))
        self.git(host, "remote", "add", "origin", str(origin))
        return host, remote, commits

    def dry_run(self, host, remote):
        return subprocess.run(
            [str(PIN_BUMP), "--dry-run", "--remote", str(remote)],
            cwd=host,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_picks_highest_version_over_text_order_weekly_and_prerelease(self):
        host, remote, commits = self.build(["v1.9.0", "v1.10.0", "toolkit-2026-W50", "v1.11.0-rc.1"])

        result = self.dry_run(host, remote)

        self.assertEqual(result.returncode, 0, result.stderr)
        bump_lines = [line for line in result.stdout.splitlines() if line.startswith("bump:")]
        self.assertEqual(len(bump_lines), 1, result.stdout)
        self.assertIn(f"-> {commits['v1.10.0'][:12]} (v1.10.0)", bump_lines[0])


if __name__ == "__main__":
    unittest.main()

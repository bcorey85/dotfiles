"""Tests for scripts/.local/bin/lane — harness-agnostic git worktree and lane lifecycle CLI."""

import json
import os
import pathlib
import subprocess
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
LANE_CLI = pathlib.Path(os.environ.get("LANE_CLI_SCRIPT", str(REPO_ROOT / "scripts" / ".local" / "bin" / "lane")))


def _git(cwd, *args):
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.com",
            "GIT_TERMINAL_PROMPT": "0",
        }
    )
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True, env=env)


def _make_repo_with_origin(root):
    origin = root / "origin.git"
    repo = root / "demo"
    _git(root, "init", "--bare", str(origin))
    _git(root, "init", "-b", "main", str(repo))
    (repo / "README.md").write_text("hello\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "initial")
    _git(repo, "remote", "add", "origin", str(origin))
    _git(repo, "push", "-u", "origin", "main")
    _git(repo, "remote", "set-head", "origin", "main")
    return repo, origin


class TestLaneCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.state_dir = self.root / "state"
        self.state_dir.mkdir()
        self.repo, self.origin = _make_repo_with_origin(self.root)

    def _run(self, *args, check=True):
        env = os.environ.copy()
        env["XDG_STATE_HOME"] = str(self.state_dir)
        res = subprocess.run(
            [str(LANE_CLI), *args],
            capture_output=True,
            text=True,
            env=env,
        )
        if check and res.returncode != 0:
            raise AssertionError(f"lane {' '.join(args)} failed ({res.returncode}): {res.stderr}")
        return res

    def test_start_inspect_refuse_unmerged_then_close_merged(self):
        out = self._run("create", "fix/demo-bug", "--repo", str(self.repo), "--brief", "fix it", "--json").stdout
        started = json.loads(out)
        worktree = pathlib.Path(started["worktree"])
        self.assertTrue(worktree.is_dir())
        self.assertEqual(started["branch"], "fix/demo-bug")

        (worktree / "fix.txt").write_text("fixed\n", encoding="utf-8")
        _git(worktree, "add", "fix.txt")
        _git(worktree, "commit", "-m", "fix bug")

        check_unmerged = json.loads(self._run("close", started["name"], "--check", "--json").stdout)
        self.assertEqual(check_unmerged["verdict"], "keep")

        _git(self.repo, "merge", "--ff-only", "fix/demo-bug")
        _git(self.repo, "push", "origin", "main")

        closed = json.loads(self._run("close", started["name"], "--json").stdout)
        self.assertTrue(closed["closed"])
        self.assertTrue(closed["worktree_removed"])
        self.assertTrue(closed["branch_deleted"])
        self.assertFalse(worktree.exists())

        listed = json.loads(self._run("list", "--json").stdout)
        self.assertEqual(listed["lanes"], [])

    def test_prune_closes_merged_and_keeps_unmerged(self):
        merged_lane = json.loads(self._run("create", "feat/merged-one", "--repo", str(self.repo), "--json").stdout)
        open_lane = json.loads(self._run("create", "feat/open-one", "--repo", str(self.repo), "--json").stdout)

        merged_wt = pathlib.Path(merged_lane["worktree"])
        (merged_wt / "done.txt").write_text("done\n", encoding="utf-8")
        _git(merged_wt, "add", "done.txt")
        _git(merged_wt, "commit", "-m", "done")
        _git(self.repo, "merge", "--ff-only", "feat/merged-one")
        _git(self.repo, "push", "origin", "main")

        open_wt = pathlib.Path(open_lane["worktree"])
        (open_wt / "wip.txt").write_text("wip\n", encoding="utf-8")
        _git(open_wt, "add", "wip.txt")
        _git(open_wt, "commit", "-m", "wip")

        pruned = json.loads(self._run("sweep", "--apply", "--json").stdout)
        outcomes = {row["name"]: row["outcome"] for row in pruned["results"]}
        self.assertEqual(outcomes[merged_lane["name"]], "closed")
        self.assertEqual(outcomes[open_lane["name"]], "kept")
        self.assertFalse(merged_wt.exists())
        self.assertTrue(open_wt.exists())

    def test_close_removes_stale_entry_when_worktree_gone(self):
        started = json.loads(self._run("create", "feat/stale-entry", "--repo", str(self.repo), "--json").stdout)
        _git(self.repo, "worktree", "remove", started["worktree"])

        closed = json.loads(self._run("close", started["name"], "--json").stdout)
        self.assertTrue(closed["closed"])
        self.assertFalse(closed["worktree_removed"])
        self.assertTrue(closed["entry_removed"])


if __name__ == "__main__":
    unittest.main()

"""Checks for tools/push_branch.py: protected-branch refusal, review credit, clean merge, and pull+push."""

import importlib.util
import io
import json
import os
import pathlib
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

import row_files
import toolkit_paths
from suites_setting_file import setting_source

PUSH_SCRIPT = pathlib.Path(os.environ.get("PUSH_BRANCH_SCRIPT") or toolkit_paths.TOOLS_DIR / "push_branch.py")

spec = importlib.util.spec_from_file_location("push_branch", PUSH_SCRIPT)
push_branch = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(PUSH_SCRIPT.parent))
spec.loader.exec_module(push_branch)
lane_entries = push_branch.lane_entries


class PushBranchBase(unittest.TestCase):
    """A clone of a bare remote with a committed master, plus helpers to run Git and seed review credit."""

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
            "REVIEW_GATE_DIR": str(self.state_dir),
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

    def record_credit(self, folder=None):
        with unittest.mock.patch.dict(os.environ, self.env):
            credit = push_branch.review_credit.write_credit(folder or self.repo, target="HEAD", by_label=True)
        self.assertIsNotNone(credit)


class PushBranchCli(PushBranchBase):
    def test_refuses_protected_and_worktree_prefix_branches(self):
        code, res = self.run_push(str(self.repo), "--dry-run")
        self.assertEqual(code, 1)
        self.assertFalse(res["allowed"])

        self.run_git(self.repo, "checkout", "-q", "-b", "worktree-temp")
        code, res = self.run_push(str(self.repo), "--dry-run")
        self.assertEqual(code, 1)
        self.assertFalse(res["allowed"])

    def test_reminds_on_unreviewed_code_change_and_has_none_after_review_and_clean_merge(self):
        self.run_git(self.repo, "checkout", "-q", "-b", "feature/demo")
        self.write_file("app.py", "v1\n")
        self.run_git(self.repo, "add", "app.py")
        self.run_git(self.repo, "commit", "-q", "-m", "v1")
        self.record_credit()

        self.write_file("app.py", "v2-unreviewed\n")
        self.run_git(self.repo, "add", "app.py")
        self.run_git(self.repo, "commit", "-q", "-m", "v2")

        code, res = self.run_push(str(self.repo), "--dry-run")
        self.assertEqual(code, 0)
        self.assertTrue(res["allowed"])
        self.assertTrue(res["reminder"])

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

    def test_a_branch_that_changes_code_with_no_review_record_is_pushed_with_a_reminder(self):
        self.run_git(self.repo, "checkout", "-q", "-b", "sprint/unreviewed")
        self.write_file("app.py", "never reviewed\n")
        self.run_git(self.repo, "commit", "-q", "-a", "-m", "unreviewed code")

        code, res = self.run_push(str(self.repo))

        self.assertEqual(code, 0, res)
        self.assertTrue(res["pushed"])
        self.assertTrue(res["reminder"])
        listed = self.run_git(self.remote, "branch", "--list", "sprint/unreviewed").stdout
        self.assertIn("sprint/unreviewed", listed)

    def test_an_entry_lets_only_its_own_repos_listed_branch_push_unreviewed(self):
        self.run_git(self.repo, "checkout", "-q", "-b", "sprint/listed")
        self.write_file("app.py", "never reviewed\n")
        self.run_git(self.repo, "commit", "-q", "-a", "-m", "unreviewed code")
        local_file = self.home / ".claude" / "CLAUDE.local.md"
        local_file.parent.mkdir(parents=True, exist_ok=True)

        local_file.write_text("Push without review (some-other-repo): sprint/listed\n", encoding="utf-8")
        code, res = self.run_push(str(self.repo), "--dry-run")
        self.assertEqual(code, 0, res)
        self.assertEqual(res["reason"], "unreviewed")
        self.assertTrue(res["reminder"])

        local_file.write_text(f"Push without review ({self.repo.name}): sprint/other\n", encoding="utf-8")
        code, res = self.run_push(str(self.repo), "--dry-run")
        self.assertEqual(code, 0, res)
        self.assertEqual(res["reason"], "unreviewed")
        self.assertTrue(res["reminder"])

        local_file.write_text(f"Push without review ({self.repo.name}): sprint/listed\n", encoding="utf-8")
        code, res = self.run_push(str(self.repo), "--dry-run")
        self.assertEqual(code, 0, res)
        self.assertTrue(res["allowed"])
        self.assertEqual(res["reason"], "listed-unreviewed-branch")

    def test_an_unreviewed_branch_that_changes_no_code_is_pushed(self):
        self.run_git(self.repo, "checkout", "-q", "-b", "sprint/notes")
        self.write_file("docs/changes/notes/a-note.md", "a note\n")
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-q", "-m", "notes only")

        code, res = self.run_push(str(self.repo))

        self.assertEqual(code, 0)
        self.assertEqual(res["reason"], "no-code-change")

    def test_an_unreviewed_branch_is_judged_on_what_the_push_adds_over_its_upstream(self):
        self.run_git(self.repo, "checkout", "-q", "-b", "bench-base")
        self.write_file("app.py", "already on the remote\n")
        self.run_git(self.repo, "commit", "-q", "-a", "-m", "code pushed earlier")
        self.run_git(self.repo, "push", "-q", "-u", "origin", "bench-base")
        self.write_file("docs/notes.md", "a note\n")
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-q", "-m", "docs only")

        code, res = self.run_push(str(self.repo))

        self.assertEqual(code, 0, res)
        self.assertEqual(res["reason"], "no-code-change")

    def test_an_unreviewed_branch_that_merges_master_does_not_count_masters_code(self):
        self.push_bench_base_then_advance_master()
        self.run_git(self.repo, "merge", "-q", "--no-edit", "origin/master")

        code, res = self.run_push(str(self.repo))

        self.assertEqual(code, 0, res)
        self.assertTrue(res["pushed"])

    def push_bench_base_then_advance_master(self):
        """Push an unreviewed `bench-base` branch, then land a code commit on master and fetch it."""
        self.run_git(self.repo, "checkout", "-q", "-b", "bench-base")
        self.write_file("app.py", "already on the remote\n")
        self.run_git(self.repo, "commit", "-q", "-a", "-m", "code pushed earlier")
        self.run_git(self.repo, "push", "-q", "-u", "origin", "bench-base")
        other = pathlib.Path(self.directory) / "other"
        self.run_git(self.directory, "clone", "-q", "-b", "master", str(self.remote), str(other))
        (other / "other.py").write_text("landed on master\n", encoding="utf-8")
        self.run_git(other, "commit", "-q", "-a", "-m", "master code")
        self.run_git(other, "push", "-q", "origin", "master")
        self.run_git(self.repo, "fetch", "-q", "origin")

    def test_new_code_after_a_merge_of_master_is_pushed_with_a_reminder_on_a_pushed_branch(self):
        self.push_bench_base_then_advance_master()
        self.run_git(self.repo, "merge", "-q", "--no-edit", "origin/master")
        self.write_file("app.py", "new and unreviewed\n")
        self.run_git(self.repo, "commit", "-q", "-a", "-m", "unreviewed code")

        code, res = self.run_push(str(self.repo))

        self.assertEqual(code, 0, res)
        self.assertTrue(res["pushed"])
        self.assertTrue(res["reminder"])

    def test_a_branch_that_changes_no_code_is_pushed_in_a_repo_with_a_credit_row(self):
        self.run_git(self.repo, "checkout", "-q", "-b", "feature/reviewed")
        self.write_file("app.py", "reviewed\n")
        self.run_git(self.repo, "commit", "-q", "-a", "-m", "reviewed code")
        self.record_credit()
        self.run_git(self.repo, "checkout", "-q", "-b", "sprint/notes", "master")
        self.write_file("docs/changes/notes/a-note.md", "a note\n")
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-q", "-m", "notes only")

        code, res = self.run_push(str(self.repo))

        self.assertEqual(code, 0, res)
        self.assertEqual(res["reason"], "no-code-change")

    def test_an_unreviewed_branch_whose_base_does_not_resolve_is_pushed_with_a_reminder(self):
        self.run_git(self.repo, "checkout", "-q", "-b", "sprint/bad-base")
        self.write_file("app.py", "never reviewed\n")
        self.run_git(self.repo, "commit", "-q", "-a", "-m", "unreviewed code")

        code, res = self.run_push(str(self.repo), "--base", "no-such-ref")

        self.assertEqual(code, 0, res)
        self.assertTrue(res["pushed"])
        self.assertTrue(res["reminder"])

    def push_feature_x(self):
        self.run_git(self.repo, "checkout", "-q", "-b", "feature/x")
        self.write_file("app.py", "v1\n")
        self.run_git(self.repo, "commit", "-q", "-a", "-m", "v1")
        self.run_git(self.repo, "push", "-q", "-u", "origin", "feature/x")

    def peer_pushes(self, file_name, content):
        peer = pathlib.Path(self.directory) / "peer"
        self.run_git(self.directory, "clone", "-q", str(self.remote), str(peer))
        self.run_git(peer, "checkout", "-q", "feature/x")
        (peer / file_name).write_text(content, encoding="utf-8")
        self.run_git(peer, "add", file_name)
        self.run_git(peer, "commit", "-q", "-m", "peer commit")
        self.run_git(peer, "push", "-q", "origin", "feature/x")
        return self.run_git(peer, "rev-parse", "HEAD").stdout.strip()

    def test_the_branch_row_records_the_head_sent_to_the_remote_on_final_push(self):
        self.push_feature_x()
        base = self.run_git(self.repo, "rev-parse", "master").stdout.strip()
        self.env.update(row_files.install(self.directory), CLAUDE_TOOLKIT_TELEMETRY="1")
        logger = toolkit_paths.TELEMETRY_DIR / "log_branch_row.py"
        subprocess.run(
            [sys.executable, str(logger), "--repo", str(self.repo), "--base", base],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        (before,) = row_files.file_rows(self.env, "BRANCH_RECAP_FILE")
        self.peer_pushes("peer.py", "from peer\n")
        self.write_file("app.py", "final local change\n")
        self.run_git(self.repo, "commit", "-q", "-a", "-m", "final local change")

        code, result = self.run_push(str(self.repo))

        self.assertEqual(code, 0, result)
        remote_head = self.run_git(self.remote, "rev-parse", "feature/x").stdout.strip()
        self.assertNotEqual(remote_head, before["head"])
        self.assertEqual(row_files.file_rows(self.env, "BRANCH_RECAP_FILE")[-1]["head"], remote_head)

    def test_commit_and_push_to_a_sibling_worktree_refreshes_agent_attribution(self):
        self.push_feature_x()
        base = self.run_git(self.repo, "rev-parse", "master").stdout.strip()
        sibling = pathlib.Path(self.directory) / "sibling"
        self.run_git(self.repo, "checkout", "master")
        self.run_git(self.repo, "worktree", "add", str(sibling), "feature/x")
        self.env.update(row_files.install(self.directory), CLAUDE_TOOLKIT_TELEMETRY="1")
        logger = toolkit_paths.TELEMETRY_DIR / "log_branch_row.py"
        subprocess.run(
            [sys.executable, str(logger), "--repo", str(sibling), "--base", base],
            env=self.env,
            capture_output=True,
            text=True,
        )
        (before,) = row_files.file_rows(self.env, "BRANCH_RECAP_FILE")

        (sibling / "app.py").write_text("final agent change\n")
        commit = ["git", "-C", str(sibling), "commit", "-am", "final"]
        push = [sys.executable, str(PUSH_SCRIPT), str(sibling)]
        command = f"{shlex.join(commit)} && {shlex.join(push)}"
        hook = toolkit_paths.TELEMETRY_DIR / "branch_facts.py"
        payload = {
            "tool_name": "Bash",
            "tool_use_id": "toolu_sibling",
            "session_id": "agent",
            "cwd": str(self.repo),
            "tool_input": {"command": command},
        }
        for mode, event in (("pre", "PreToolUse"), ("commit", "PostToolUse")):
            if mode == "commit":
                for argv in (commit, push):
                    subprocess.run(argv, cwd=self.repo, env=self.env, capture_output=True, check=True)
            subprocess.run(
                [sys.executable, str(hook), mode],
                input=json.dumps({**payload, "hook_event_name": event}),
                cwd=self.repo,
                env=self.env,
                capture_output=True,
                text=True,
                check=True,
            )

        latest = row_files.file_rows(self.env, "BRANCH_RECAP_FILE")[-1]
        self.assertEqual(
            (latest["agent_commits"], latest["user_commits"]), (before["agent_commits"] + 1, before["user_commits"])
        )

    def test_a_conflicting_remote_branch_stops_at_the_preflight(self):
        self.push_feature_x()
        peer_head = self.peer_pushes("app.py", "from peer\n")
        self.write_file("app.py", "from local\n")
        self.run_git(self.repo, "commit", "-q", "-a", "-m", "local change")

        code, res = self.run_push(str(self.repo))
        self.assertEqual(code, 1)
        self.assertIn("would conflict in: app.py", res["reason"])
        remote_head = self.run_git(self.remote, "rev-parse", "feature/x").stdout.strip()
        self.assertEqual(remote_head, peer_head)

    def test_a_tracked_edit_with_a_moved_remote_stops_and_leaves_no_stash(self):
        self.push_feature_x()
        peer_head = self.peer_pushes("peer.py", "from peer\n")
        self.write_file("app.py", "uncommitted edit\n")

        code, res = self.run_push(str(self.repo))
        self.assertEqual(code, 1)
        self.assertIn("commit your work, then rerun", res["reason"])
        self.assertEqual(self.run_git(self.repo, "stash", "list").stdout, "")
        self.assertEqual((self.repo / "app.py").read_text(encoding="utf-8"), "uncommitted edit\n")
        remote_head = self.run_git(self.remote, "rev-parse", "feature/x").stdout.strip()
        self.assertEqual(remote_head, peer_head)

    def test_an_unreachable_remote_refuses_the_push(self):
        self.run_git(self.repo, "checkout", "-q", "-b", "feature/x")
        self.write_file("app.py", "v1\n")
        self.run_git(self.repo, "commit", "-q", "-a", "-m", "v1")
        missing = pathlib.Path(self.directory) / "missing.git"
        self.run_git(self.repo, "remote", "set-url", "origin", str(missing))

        code, res = self.run_push(str(self.repo))
        self.assertEqual(code, 1)
        self.assertFalse(res["pushed"])
        self.assertIn("git fetch origin feature/x failed", res["reason"])

    def test_a_direct_edit_repo_pushes_master(self):
        self.write_file("CLAUDE.md", "This is a direct-edit repo.\n")
        self.write_file("app.py", "changed\n")
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-q", "-m", "direct edit")

        code, res = self.run_push(str(self.repo))
        self.assertEqual(code, 0)
        self.assertTrue(res["pushed"])
        head = self.run_git(self.repo, "rev-parse", "HEAD").stdout.strip()
        remote_master = self.run_git(self.remote, "rev-parse", "master").stdout.strip()
        self.assertEqual(remote_master, head)

    def test_a_direct_edit_repo_with_a_stale_credit_row_pushes_master(self):
        self.record_credit()
        self.write_file("CLAUDE.md", "This is a direct-edit repo.\n")
        self.write_file("app.py", "changed\n")
        self.run_git(self.repo, "add", ".")
        self.run_git(self.repo, "commit", "-q", "-m", "direct edit")

        code, res = self.run_push(str(self.repo))

        self.assertEqual(code, 0, res)
        self.assertEqual(res["reason"], "default-branch")

    def test_pulls_upstream_and_pushes_in_one_call(self):
        self.run_git(self.repo, "checkout", "-q", "-b", "feature/shared")
        self.write_file("app.py", "v1\n")
        self.run_git(self.repo, "add", "app.py")
        self.run_git(self.repo, "commit", "-q", "-m", "v1")
        self.run_git(self.repo, "push", "-q", "-u", "origin", "feature/shared")

        peer = pathlib.Path(self.directory) / "peer"
        self.run_git(self.directory, "clone", "-q", str(self.remote), str(peer))
        self.run_git(peer, "checkout", "-q", "feature/shared")
        (peer / "docs").mkdir()
        (peer / "docs" / "peer.md").write_text("from peer\n", encoding="utf-8")
        self.run_git(peer, "add", "docs/peer.md")
        self.run_git(peer, "commit", "-q", "-m", "peer commit")
        self.run_git(peer, "push", "-q", "origin", "feature/shared")

        self.write_file("local.py", "from local\n")
        self.run_git(self.repo, "add", "local.py")
        self.run_git(self.repo, "commit", "-q", "-m", "local commit")
        self.record_credit()

        code, res = self.run_push(str(self.repo))
        self.assertEqual(code, 0)
        self.assertTrue(res["pushed"])
        self.assertTrue((self.repo / "docs" / "peer.md").exists())


class SuitesOnGithubLaneTest(PushBranchBase):
    """With the setting on, a lane branch whose credit is stale still pushes from its own linked worktree."""

    def setUp(self):
        super().setUp()
        patcher = unittest.mock.patch.dict(os.environ, {**self.env, "XDG_STATE_HOME": str(self.home / "state")})
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("SUITES_ON_GITHUB_OFF")
        self.source = setting_source(self)

    def commit_stale_credit(self, folder, name):
        """Commit a change in `folder`, credit it, then commit a second change the credit does not cover."""
        for version in ("reviewed", "unreviewed"):
            (pathlib.Path(folder) / "app.py").write_text(f"{version}\n", encoding="utf-8")
            self.run_git(folder, "commit", "-q", "-a", "-m", f"{name} {version}")
            if version == "reviewed":
                self.record_credit(folder)

    def lane_worktree(self, entry_branch):
        worktree = pathlib.Path(self.directory) / "lane-wt"
        self.run_git(self.repo, "worktree", "add", "-q", "-b", "lane/a", str(worktree))
        self.commit_stale_credit(worktree, "lane")
        lane_entries.add_entry("lane-a", str(worktree), str(self.repo), entry_branch, "brief", "")
        return worktree

    def judge(self, folder, branch):
        return push_branch.judge_push(folder, "origin", branch, suites_source=self.source)

    def test_a_linked_worktree_whose_lane_entry_names_its_branch_may_push(self):
        worktree = self.lane_worktree("lane/a")
        decision = self.judge(worktree, "lane/a")
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, "suites-on-github-lane")

    def test_the_main_checkout_may_not_push_on_the_lane_exemption(self):
        self.run_git(self.repo, "checkout", "-q", "-b", "lane/a")
        self.commit_stale_credit(self.repo, "main")
        lane_entries.add_entry("lane-a", str(self.repo), str(self.repo), "lane/a", "brief", "")
        decision = self.judge(self.repo, "lane/a")
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, "unreviewed")
        self.assertTrue(decision.reminder)

    def test_a_lane_entry_that_names_another_branch_does_not_exempt_the_push(self):
        worktree = self.lane_worktree("lane/other")
        decision = self.judge(worktree, "lane/a")
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason, "unreviewed")
        self.assertTrue(decision.reminder)


class BranchRowRefreshTest(unittest.TestCase):
    """A refresh is appended after a push using the prior row's base, and a failure never fails the push."""

    def setUp(self):
        self.directory = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)
        self.rows_file = self.directory / "rows.jsonl"
        patcher = unittest.mock.patch.object(push_branch.script_utils, "repo_name", return_value="repo-x")
        patcher.start()
        self.addCleanup(patcher.stop)

    def write_rows(self, rows):
        self.rows_file.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def fake_run(self, log_result):
        calls = []

        def run(argv, **kwargs):
            calls.append(argv)
            if str(push_branch.branch_row_store.APPEND_ROW) in argv:
                return subprocess.CompletedProcess(argv, 0, stdout=f"{self.rows_file}\n", stderr="")
            return log_result

        return calls, run

    def log_calls(self, calls):
        return [argv for argv in calls if str(push_branch.LOG_BRANCH_ROW) in argv]

    def test_a_prior_row_of_the_branch_reruns_the_logger_with_its_base(self):
        self.write_rows(
            [
                {"repo": "repo-x", "branch": "feat", "base": "old"},
                {"repo": "repo-x", "branch": "feat", "base": "abc123"},
            ]
        )
        calls, run = self.fake_run(subprocess.CompletedProcess([], 0, stdout="", stderr=""))
        with unittest.mock.patch.object(push_branch.subprocess, "run", side_effect=run):
            push_branch.rerun_branch_row(pathlib.Path("/top"), "feat")

        logger_calls = self.log_calls(calls)
        self.assertEqual(len(logger_calls), 1)
        self.assertEqual(logger_calls[0][-2:], ["--base", "abc123"])

    def test_a_prior_row_of_another_branch_writes_nothing(self):
        self.write_rows([{"repo": "repo-x", "branch": "other", "base": "abc123"}])
        calls, run = self.fake_run(subprocess.CompletedProcess([], 0, stdout="", stderr=""))
        with unittest.mock.patch.object(push_branch.subprocess, "run", side_effect=run):
            push_branch.rerun_branch_row(pathlib.Path("/top"), "feat")

        self.assertEqual(self.log_calls(calls), [])

    def test_a_failing_logger_prints_one_line_and_does_not_raise(self):
        self.write_rows([{"repo": "repo-x", "branch": "feat", "base": "abc123"}])
        failed = subprocess.CompletedProcess([], 1, stdout="", stderr="boom\n")
        _, run = self.fake_run(failed)
        stderr = io.StringIO()
        with (
            unittest.mock.patch.object(push_branch.subprocess, "run", side_effect=run),
            unittest.mock.patch.object(sys, "stderr", stderr),
        ):
            push_branch.rerun_branch_row(pathlib.Path("/top"), "feat")

        self.assertIn("branch row not refreshed: boom", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()

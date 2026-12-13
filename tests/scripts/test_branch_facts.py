"""Checks for telemetry/branch_facts.py, the hook that appends agent commits and per-turn usage to the branch facts."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import row_files
import toolkit_paths

sys.path[:0] = [str(toolkit_paths.LIB_DIR)]
import branch_facts  # noqa: E402

SCRIPT = pathlib.Path(os.environ.get("BRANCH_FACTS_SCRIPT") or toolkit_paths.TELEMETRY_DIR / "branch_facts.py")
LOG_BRANCH_ROW = pathlib.Path(
    os.environ.get("LOG_BRANCH_ROW_SCRIPT") or toolkit_paths.TELEMETRY_DIR / "log_branch_row.py"
)
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_SYSTEM": "/dev/null",
}
MODEL = "claude-opus-test"


class BranchFactsTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit("base.txt", "base")

    def environment(self):
        environment = {key: value for key, value in os.environ.items() if key != "CLAUDE_PROJECT_DIR"}
        environment.update(GIT_ENV)
        environment.update(HOME=str(self.home), CLAUDE_TOOLKIT_TELEMETRY="1")
        return environment

    def git(self, *args):
        done = subprocess.run(
            ["git", *args], cwd=self.repo, env=self.environment(), capture_output=True, text=True, check=True
        )
        return done.stdout.strip()

    def commit(self, name, text):
        (self.repo / name).write_text(text)
        self.git("add", name)
        self.git("commit", "-q", "-m", name)

    def hook(self, mode, payload):
        finished = subprocess.run(
            [sys.executable, str(SCRIPT), mode],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            env=self.environment(),
            cwd=self.repo,
        )
        self.assertEqual((finished.returncode, finished.stderr), (0, ""))

    def bash_event(self, event, command):
        return {
            "hook_event_name": event,
            "tool_name": "Bash",
            "tool_use_id": "toolu_1",
            "session_id": "s1",
            "cwd": str(self.repo),
            "tool_input": {"command": command},
        }

    def facts(self, branch, kind):
        path = self.repo / ".git" / "branch-facts" / f"{branch}.jsonl"
        if not path.exists():
            return []

        facts = [json.loads(line) for line in path.read_text().splitlines()]
        return [fact for fact in facts if fact["kind"] == kind]

    def patch_id_of(self, sha):
        shown = subprocess.run(
            ["git", "show", sha], cwd=self.repo, env=self.environment(), capture_output=True, check=True
        )
        done = subprocess.run(
            ["git", "patch-id", "--stable"],
            input=shown.stdout,
            cwd=self.repo,
            env=self.environment(),
            capture_output=True,
            check=True,
        )
        return done.stdout.split()[0].decode()

    def assistant(self, request, output):
        usage = {
            "input_tokens": 10,
            "cache_creation_input_tokens": 20,
            "cache_read_input_tokens": 30,
            "output_tokens": output,
        }
        return {
            "type": "assistant",
            "requestId": request,
            "cwd": str(self.repo),
            "gitBranch": "main",
            "version": "2.1.0",
            "timestamp": "2026-12-11T10:00:00.000Z",
            "message": {"model": MODEL, "usage": usage},
        }

    def write_records(self, name, records, mode="w"):
        transcript = self.root / name
        with open(transcript, mode) as handle:
            for record in records:
                handle.write(json.dumps(record) + "\n")
        return transcript

    def usage(self, output):
        return {MODEL: {"input": 10, "cache_write": 20, "cache_read": 30, "output": output}}

    def test_a_commit_made_inside_a_script_between_pre_and_post_is_recorded_with_sha_and_patch_id(self):
        self.hook("pre", self.bash_event("PreToolUse", "sh make.sh"))
        self.commit("made.txt", "made by a script")
        self.hook("commit", self.bash_event("PostToolUse", "sh make.sh"))

        sha = self.git("rev-parse", "HEAD")
        recorded = self.facts("main", "commit")
        self.assertEqual(
            [(fact["sha"], fact["patch_id"], fact["session"]) for fact in recorded],
            [(sha, self.patch_id_of(sha), "s1")],
        )

    def test_agent_pull_merge_counts_only_the_new_merge_as_an_agent_commit(self):
        base = self.git("rev-parse", "HEAD")
        upstream = self.root / "upstream"
        subprocess.run(["git", "clone", "-q", str(self.repo), str(upstream)], env=self.environment(), check=True)
        (upstream / "remote.txt").write_text("made on another machine")
        subprocess.run(["git", "add", "remote.txt"], cwd=upstream, env=self.environment(), check=True)
        subprocess.run(["git", "commit", "-qm", "upstream work"], cwd=upstream, env=self.environment(), check=True)
        self.git("remote", "add", "origin", str(upstream))
        self.commit("local.txt", "the user's commit")

        command = "git pull --no-rebase origin main"
        self.hook("pre", self.bash_event("PreToolUse", command))
        self.git("pull", "--no-rebase", "origin", "main")
        self.hook("commit", self.bash_event("PostToolUse", command))

        row_env = row_files.install(self.root)
        subprocess.run(
            [sys.executable, str(LOG_BRANCH_ROW), "--repo", str(self.repo), "--base", base],
            cwd=self.repo,
            env={**self.environment(), **row_env},
            capture_output=True,
            text=True,
        )
        (row,) = row_files.file_rows(row_env, "BRANCH_RECAP_FILE")
        self.assertEqual((row["agent_commits"], row["user_commits"]), (1, 2))

    def recap(self, base):
        row_env = row_files.install(self.root)
        subprocess.run(
            [sys.executable, str(LOG_BRANCH_ROW), "--repo", str(self.repo), "--base", base],
            cwd=self.repo,
            env={**self.environment(), **row_env},
            capture_output=True,
            text=True,
        )
        (row,) = row_files.file_rows(row_env, "BRANCH_RECAP_FILE")
        return row

    def test_recap_does_not_credit_the_upstream_merge_with_the_same_patch(self):
        base = self.git("rev-parse", "HEAD")
        upstream = self.root / "upstream"
        subprocess.run(["git", "clone", "-q", str(self.repo), str(upstream)], env=self.environment(), check=True)
        checkout = self.repo
        self.repo = upstream
        self.git("checkout", "-qb", "topic")
        self.commit("remote.txt", "upstream topic")
        self.git("checkout", "-q", "main")
        self.git("merge", "--no-ff", "--no-edit", "topic")
        self.repo = checkout
        self.git("remote", "add", "origin", str(upstream))
        self.commit("local.txt", "the user's commit")

        command = "git pull --no-rebase origin main"
        self.hook("pre", self.bash_event("PreToolUse", command))
        self.git("pull", "--no-rebase", "origin", "main")
        self.hook("commit", self.bash_event("PostToolUse", command))

        row = self.recap(base)
        self.assertEqual((row["agent_commits"], row["user_commits"]), (1, 3))

    def test_recap_credits_the_commit_created_and_rebased_in_one_call_after_its_patch_changes(self):
        self.git("checkout", "-qb", "feat")
        self.commit("user.txt", "the user's commit")
        self.git("checkout", "-q", "main")
        self.commit("shared.txt", "also added upstream\n")
        self.git("checkout", "-q", "feat")

        command = "sh commit-and-rebase.sh"
        self.hook("pre", self.bash_event("PreToolUse", command))
        (self.repo / "shared.txt").write_text("also added upstream\n")
        (self.repo / "agent.txt").write_text("only added by the agent\n")
        self.git("add", "shared.txt", "agent.txt")
        self.git("commit", "-qm", "add shared and agent files")
        self.git("rebase", "main")
        self.hook("commit", self.bash_event("PostToolUse", command))

        row = self.recap("main")
        self.assertEqual((row["agent_commits"], row["user_commits"]), (1, 1))

    def topic_with_changed_upstream_context(self):
        self.commit("lines.txt", "one\ntwo\nthree\nfour\nfive\nsix\nseven\neight\n")
        self.git("checkout", "-qb", "side")
        self.commit("lines.txt", "topic\ntwo\nthree\nfour\nfive\nsix\nseven\neight\n")
        self.git("checkout", "-q", "main")
        self.commit("lines.txt", "one\ntwo\nthree\nupstream\nfive\nsix\nseven\neight\n")
        self.git("checkout", "-qb", "feat", "main^")

    def test_merge_then_rebase_in_one_call_records_the_created_merge_not_the_user_pick(self):
        self.topic_with_changed_upstream_context()
        command = "git merge --no-ff side && git rebase --rebase-merges main"
        self.hook("pre", self.bash_event("PreToolUse", command))
        self.git("merge", "--no-ff", "--no-edit", "side")
        created = self.git("rev-parse", "HEAD")
        self.git("rebase", "--rebase-merges", "main")
        self.hook("commit", self.bash_event("PostToolUse", command))

        self.assertEqual([fact["sha"] for fact in self.facts("feat", "commit")], [created])

    def test_recap_credits_the_rebased_merge_after_upstream_changes_its_patch_context(self):
        self.topic_with_changed_upstream_context()
        command = "git merge --no-ff side"
        self.hook("pre", self.bash_event("PreToolUse", command))
        self.git("merge", "--no-ff", "--no-edit", "side")
        self.hook("commit", self.bash_event("PostToolUse", command))
        self.git("rebase", "--rebase-merges", "main")

        row = self.recap("main")
        self.assertEqual((row["agent_commits"], row["user_commits"]), (1, 1))

    def test_recap_credits_the_rebased_merge_when_its_diff_is_empty(self):
        self.git("checkout", "-qb", "side")
        self.git("commit", "--allow-empty", "-qm", "empty topic")
        self.git("checkout", "-q", "main")
        self.commit("upstream.txt", "upstream")
        self.git("checkout", "-qb", "feat", "main^")
        command = "git merge --no-ff side"
        self.hook("pre", self.bash_event("PreToolUse", command))
        self.git("merge", "--no-ff", "--no-edit", "side")
        self.hook("commit", self.bash_event("PostToolUse", command))
        self.git("rebase", "--rebase-merges", "main")

        row = self.recap("main")
        self.assertEqual((row["agent_commits"], row["user_commits"]), (1, 1))

    def test_a_user_commit_rebased_by_an_agent_push_is_not_recorded_as_an_agent_commit(self):
        self.git("checkout", "-q", "-b", "feat")
        self.commit("user.txt", "the user's commit")
        self.git("checkout", "-q", "main")
        self.commit("main.txt", "a newer main")
        self.git("checkout", "-q", "feat")

        self.hook("pre", self.bash_event("PreToolUse", "git rebase main"))
        self.git("rebase", "main")
        self.hook("commit", self.bash_event("PostToolUse", "git rebase main"))

        self.assertEqual(self.facts("feat", "commit"), [])

    def test_commits_pulled_in_the_same_call_as_an_agent_commit_are_not_recorded(self):
        upstream = self.root / "upstream"
        subprocess.run(["git", "clone", "-q", str(self.repo), str(upstream)], env=self.environment(), check=True)
        (upstream / "remote.txt").write_text("made on another machine")
        subprocess.run(["git", "add", "remote.txt"], cwd=upstream, env=self.environment(), check=True)
        subprocess.run(["git", "commit", "-q", "-m", "remote"], cwd=upstream, env=self.environment(), check=True)
        self.git("remote", "add", "origin", str(upstream))

        self.hook("pre", self.bash_event("PreToolUse", "git pull && git commit"))
        self.git("pull", "-q", "--ff-only", "origin", "main")
        self.commit("agent.txt", "the agent's commit")
        self.hook("commit", self.bash_event("PostToolUse", "git pull && git commit"))

        self.assertEqual([fact["sha"] for fact in self.facts("main", "commit")], [self.git("rev-parse", "HEAD")])

    def test_fetched_rebase_base_is_not_recorded_as_an_agent_commit(self):
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("branch", "upstream")
        self.commit("user.txt", "the user's commit")
        self.hook("pre", self.bash_event("PreToolUse", "git fetch && git rebase origin/main"))
        self.git("checkout", "-q", "upstream")
        self.commit("remote.txt", "the remote commit")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-q", "main")
        self.git("rebase", "origin/main")
        self.hook("commit", self.bash_event("PostToolUse", "git fetch && git rebase origin/main"))

        self.assertEqual(self.facts("main", "commit"), [])

    def sweep_event(self, session, transcript):
        return {
            "hook_event_name": "SessionStart",
            "session_id": session,
            "transcript_path": str(transcript),
            "cwd": str(self.repo),
        }

    def test_sweep_records_a_crashed_sessions_unrecorded_turn_once(self):
        crashed = self.write_records("crashed.jsonl", [self.assistant("r1", 5)])
        self.hook("sweep", self.sweep_event("dead", crashed))
        live = self.write_records("live.jsonl", [])

        self.hook("sweep", self.sweep_event("live", live))
        self.hook("sweep", self.sweep_event("live", live))

        turns = self.facts("main", "turn")
        self.assertEqual([(turn["session"], turn["usage"]) for turn in turns], [("dead", self.usage(5))])

    def test_sweep_recovers_a_turn_after_its_worktree_is_pruned(self):
        lane = self.root / "lane"
        self.git("worktree", "add", "-qb", "lane", str(lane))
        record = dict(self.assistant("r1", 5), cwd=str(lane), gitBranch="lane")
        transcript = self.write_records("crashed.jsonl", [record])
        self.hook("sweep", dict(self.sweep_event("dead", transcript), cwd=str(lane)))
        self.git("worktree", "remove", str(lane))

        self.hook("sweep", self.sweep_event("live", self.write_records("live.jsonl", [])))

        self.assertEqual([fact["usage"] for fact in self.facts("lane", "turn")], [self.usage(5)])

    def test_turn_reads_only_the_tail_after_the_stored_offset(self):
        transcript = self.write_records("main.jsonl", [self.assistant("r1", 5)])
        stop = {
            "hook_event_name": "Stop",
            "session_id": "s1",
            "transcript_path": str(transcript),
            "cwd": str(self.repo),
        }
        self.hook("turn", stop)
        self.write_records("main.jsonl", [self.assistant("r2", 7)], mode="a")
        self.hook("turn", stop)

        turns = self.facts("main", "turn")
        self.assertEqual([turn["usage"] for turn in turns], [self.usage(5), self.usage(7)])

    def test_a_streamed_request_counts_only_its_newest_record(self):
        records = [self.assistant("r1", 3), self.assistant("r1", 5)]
        transcript = self.write_records("main.jsonl", records)
        stop = {
            "hook_event_name": "Stop",
            "session_id": "s1",
            "transcript_path": str(transcript),
            "cwd": str(self.repo),
        }

        self.hook("turn", stop)

        turns = self.facts("main", "turn")
        self.assertEqual([turn["usage"] for turn in turns], [self.usage(5)])

    def test_subagent_stop_with_unwritten_transcript_logs_no_failure_while_pending_loss_still_fails(self):
        unwritten = self.root / "never-written-subagent.jsonl"
        subagent_stop = {
            "hook_event_name": "SubagentStop",
            "session_id": "s1",
            "agent_type": "code-reviewer",
            "agent_transcript_path": str(unwritten),
            "cwd": str(self.repo),
        }
        self.hook("turn", subagent_stop)
        failed_log = self.repo / ".git" / "branch-facts" / branch_facts.FAILED_NAME
        self.assertFalse(failed_log.exists())

        offsets_path = self.home / ".claude" / "state" / "branch-facts-offsets" / "s1.json"
        offsets_path.parent.mkdir(parents=True, exist_ok=True)
        offsets_path.write_text(json.dumps({str(unwritten): {"offset": 0, "pending": 120, "directories": {}}}))
        finished = subprocess.run(
            [sys.executable, str(SCRIPT), "turn"],
            input=json.dumps(subagent_stop),
            text=True,
            capture_output=True,
            env=self.environment(),
            cwd=self.repo,
        )
        self.assertEqual(finished.returncode, 0)
        self.assertTrue(failed_log.exists())
        self.assertIn("turn", failed_log.read_text())

    def test_read_gives_each_branch_only_its_own_facts_and_nothing_for_an_unwritten_branch(self):
        branch_facts.append_fact(self.repo, "main", {"kind": "ask", "at": "1", "session": "s1"})
        branch_facts.append_fact(self.repo, "feat/x", {"kind": "commit", "at": "2", "session": "s1"})

        self.assertEqual([fact["kind"] for fact in branch_facts.read_facts(self.repo, "main")], ["ask"])
        self.assertEqual([fact["kind"] for fact in branch_facts.read_facts(self.repo, "feat/x")], ["commit"])
        self.assertEqual(branch_facts.read_facts(self.repo, "never-written"), [])


if __name__ == "__main__":
    unittest.main()

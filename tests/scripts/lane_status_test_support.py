"""Shared fixture for lane_status tests: stub herdr-api/df/du commands, a temp lane folder and scratch root."""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths
from stubs import write_stub

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import lane_entries
import process_table

LANE_STATUS = pathlib.Path(os.environ.get("LANE_STATUS_SCRIPT", toolkit_paths.TOOLS_DIR / "lane_status.py"))
VIEWER_CAP = 1024**3
BASE_COMMIT_DATE = "2099-01-01T00:00:00+00:00"
# Any real process holds more than this.
TINY_CAP = 1
ROOMY_DF = "Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/x 999999999 1 99999999 1% /"
TIGHT_DF = "Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/x 999999999 1 100 99% /"
# A Bash call sent to the background, the result that hands back its task id, the notification when it ends, and the
# closing text of a turn that stops to wait on it.
BACKGROUND_SHELL_CALL = {
    "type": "assistant",
    "message": {
        "content": [
            {
                "type": "tool_use",
                "id": "t1",
                "name": "Bash",
                "input": {"command": "make bench", "run_in_background": True},
            }
        ]
    },
}
BACKGROUND_SHELL = {
    "type": "user",
    "toolUseResult": {"backgroundTaskId": "b1"},
    "message": {
        "content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": "Command running in background with ID: b1"}
        ]
    },
}
SHELL_NOTIFICATION = {
    "type": "user",
    "message": {
        "content": (
            "<task-notification><task-id>b1</task-id><tool-use-id>t1</tool-use-id><status>completed</status>"
            "<result>done</result></task-notification>"
        )
    },
}
BACKGROUND_RUN = [BACKGROUND_SHELL_CALL, BACKGROUND_SHELL]
CLOSING_TEXT = {
    "type": "assistant",
    "message": {"content": [{"type": "text", "text": "The bench runs in the background; I will report when it ends."}]},
}


class LaneStatusFixture(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(os.path.realpath(scratch.name))
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.state_home = self.root / "state"
        self.temp_base = self.root / "tmp"
        self.temp_base.mkdir()
        self.worktree = self.root / "wt-one"
        self.worktree.mkdir()
        patched = mock.patch.dict(os.environ, {"XDG_STATE_HOME": str(self.state_home)})
        patched.start()
        self.addCleanup(patched.stop)
        self.stub_agents([])
        self.stub_df(ROOMY_DF)
        self.stub_du("100")
        self.stub_viewers(json.dumps({"cap_bytes": VIEWER_CAP, "viewers": []}))
        self.program_count = 0

    def stub_viewers(self, json_text, exit_code=0):
        write_stub(self.bin_dir / "hunk-review-pane", f"cat <<'EOF'\n{json_text}\nEOF\nexit {exit_code}")

    def live_hunk(self, program="hunk"):
        """Starts a real process whose program name is `program` and returns its pid."""
        self.program_count += 1
        program_dir = self.root / f"prog{self.program_count}"
        program_dir.mkdir()
        copied = program_dir / program
        # perl, not sleep: a multicall coreutils binary refuses to run under a name it does not know.
        shutil.copy(shutil.which("perl"), copied)
        process = subprocess.Popen([str(copied), "-e", "sleep 60"])
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process.pid

    def viewer_row(self, pane, root, pid):
        return {"pane": pane, "root": str(root), "pid": pid}

    def stub_viewer_rows(self, rows, cap_bytes):
        self.stub_viewers(json.dumps({"cap_bytes": cap_bytes, "viewers": rows}))

    def stub_agents(self, agents):
        reply = json.dumps({"result": {"agents": agents}})
        write_stub(self.bin_dir / "herdr-api", f"echo '{reply}'")

    def stub_df(self, text):
        write_stub(self.bin_dir / "df", f"cat <<'EOF'\n{text}\nEOF")

    def stub_du(self, kilobytes):
        write_stub(self.bin_dir / "du", f"printf '{kilobytes}\\t%s\\n' \"$2\"")

    def add_lane(self, name="one", worktree=None):
        worktree = worktree or self.worktree
        lane_entries.add_entry(name, str(worktree), str(self.root), f"branch-{name}", "brief", "")

    def status_env(self, **overrides):
        env = {key: value for key, value in os.environ.items() if not key.startswith("LANE_STATUS_")}
        env["PATH"] = f"{self.bin_dir}:{env['PATH']}"
        env["CLAUDE_CODE_TMPDIR"] = str(self.temp_base)
        env["CLAUDE_CONFIG_DIR"] = str(self.root / "config")
        env.update(overrides)
        return env

    def run_status(self, *arguments, **env_overrides):
        env = self.status_env(**{"LANE_STATUS_MIN_MEMORY_GB": "0", **env_overrides})
        return subprocess.run(["python3", str(LANE_STATUS), *arguments], env=env, capture_output=True, text=True)

    def agent(self, status, cwd=None):
        return {"agent": "claude", "agent_status": status, "cwd": str(cwd or self.worktree), "pane_id": "p1"}

    def agent_with_transcript(self, status, records):
        """An agent whose session transcript holds `records`, one JSON object per line."""
        session_id = "s-one"
        transcript = self.root / "config" / "projects" / "-wt-one" / f"{session_id}.jsonl"
        transcript.parent.mkdir(parents=True, exist_ok=True)
        transcript.write_text("".join(json.dumps(record) + "\n" for record in records))
        agent = self.agent(status)
        agent["agent_session"] = {"value": session_id}
        return agent

    def remove_lane_if_present(self, name):
        try:
            lane_entries.remove_entry(name)
        except lane_entries.LaneNotFoundError:
            return

    def run_status_on_unknown_platform(self, memory_threshold):
        runner = self.root / "run_with_unknown_platform.py"
        runner.write_text(
            "import importlib.util, sys\n"
            f"spec = importlib.util.spec_from_file_location('lane_status', {str(LANE_STATUS)!r})\n"
            "module = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(module)\n"
            # shutil.which cannot run under a faked win32 platform; this run is about memory only.
            "module.viewer_report = dict\n"
            "sys.platform = 'win32'\n"
            "sys.exit(module.main(['lane_status.py']))\n"
        )
        env = self.status_env(LANE_STATUS_MIN_MEMORY_GB=memory_threshold)
        return subprocess.run(["python3", str(runner)], env=env, capture_output=True, text=True)

    def git(self, folder, *arguments, commit_date=None):
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@t",
        }
        if commit_date:
            env["GIT_COMMITTER_DATE"] = commit_date
        finished = subprocess.run(["git", "-C", str(folder), *arguments], env=env, capture_output=True, text=True)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        return finished.stdout

    def commit_file(self, folder, name, commit_date=None):
        (pathlib.Path(folder) / name).write_text(name)
        self.git(folder, "add", name)
        self.git(folder, "commit", "-m", name, commit_date=commit_date)

    def git_fixture(self):
        """A bare origin, a main checkout on master with one commit pushed, and a helper to add lane worktrees."""
        origin = self.root / "origin.git"
        subprocess.run(["git", "init", "--bare", "-b", "master", str(origin)], check=True, capture_output=True)
        self.main = self.root / "main"
        subprocess.run(["git", "clone", str(origin), str(self.main)], check=True, capture_output=True)
        self.git(self.main, "checkout", "-b", "master")
        # Dated a day ahead, so no lane in these tests starts after its branch tip and reads as `no commits` by
        # accident of the clock; test_git_prints_no_commits_... sets the lane start later on purpose.
        self.commit_file(self.main, "base", commit_date=BASE_COMMIT_DATE)
        self.git(self.main, "push", "origin", "master")

    def git_lane(self, name, reports_to, orchestrator=None):
        worktree = self.root / f"wt-{name}"
        self.git(self.main, "worktree", "add", "-b", f"branch-{name}", str(worktree), "master")
        lane_entries.add_entry(
            name, str(worktree), str(self.main), f"branch-{name}", "brief", reports_to, orchestrator=orchestrator
        )
        return worktree

    def register_session(self, name, session_id, pid=None):
        sessions = self.root / "config" / "sessions"
        sessions.mkdir(parents=True, exist_ok=True)
        row = {"pid": os.getpid() if pid is None else pid, "name": name, "sessionId": session_id}
        (sessions / f"{session_id}.json").write_text(json.dumps(row))

    def git_line_of(self, lane):
        finished = self.run_status("--git")
        self.assertEqual(finished.returncode, 0, finished.stderr)
        lines = [line for line in finished.stdout.splitlines() if line.startswith(f"{lane}: ")]
        self.assertEqual(1, len(lines), finished.stdout)
        return lines[0]

    def fake_table(self, rows):
        table = self.root / "process-table.json"
        table.write_text(json.dumps(rows))
        return {process_table.TABLE_FILE_VARIABLE: str(table)}

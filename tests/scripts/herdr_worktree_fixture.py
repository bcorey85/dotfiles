"""Isolated Git checkout and stub Herdr commands for worktree tests."""

import json
import os
import pathlib
import shlex
import shutil
import subprocess
import tempfile
import time
import unittest

import toolkit_paths
from stubs import copy_sourced_libs, write_stub

BIN_DIR = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin"
HERDR_WORKTREE = BIN_DIR / "herdr-worktree"
HERDR_DEV = BIN_DIR / "herdr-dev"
DETACH = BIN_DIR / "detach"
LANES_CLI = pathlib.Path(os.environ.get("HERDR_LANES_CLI", toolkit_paths.TOOLS_DIR / "lanes.py"))
SESSION_PANE = pathlib.Path(os.environ.get("HERDR_SESSION_PANE", toolkit_paths.TOOLS_DIR / "session_pane.py"))
PUSH_BRANCH_CLI = toolkit_paths.TOOLS_DIR / "push_branch.py"
CREATED_WORKSPACE = '{"result":{"workspace":{"workspace_id":"w1"}}}'
CLAUDE_PANE = '{"result":{"pane":{"agent":"claude","agent_session":{"value":"s1"}}}}'
SHELL_PANE = '{"result":{"pane":{"agent":null}}}'
FORK_COMMAND = "claude --resume s1 --fork-session -- \"$(cat '/tmp/brief')\" && rm -f '/tmp/brief'"


IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@t")


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def git_output(cwd, *args):
    finished = subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True)
    return finished.stdout.strip()


class HerdrWorktreeFixture(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(os.path.realpath(scratch.name))

        self.main_checkout = self.root / "repo"
        self.main_checkout.mkdir()
        git(self.main_checkout, "init", "-q", "-b", "master")
        git(
            self.main_checkout,
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@t",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "base",
        )
        self.linked_worktree = self.root / "repo-linked"
        git(self.main_checkout, "worktree", "add", "-q", "-b", "linked", str(self.linked_worktree))

        self.state_home = self.root / "state"
        self.config_dir = self.root / "claude"
        (self.config_dir / "sessions").mkdir(parents=True)
        row = {"pid": os.getpid(), "sessionId": "s1", "name": "orchestrator"}
        (self.config_dir / "sessions" / f"{os.getpid()}.json").write_text(json.dumps(row))

        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        shutil.copy(HERDR_WORKTREE, self.bin_dir / "herdr-worktree")
        copy_sourced_libs(self.root)
        shutil.copy(DETACH, self.bin_dir / "detach")
        self.herdr_args = self.root / "herdr-args"
        write_stub(
            self.bin_dir / "herdr",
            f"""printf "%s\\n" "$@" > {self.herdr_args}
while [ $# -gt 0 ]; do
    case "$1" in
        --cwd) repo_dir="$2"; shift ;;
        --branch) branch="$2"; shift ;;
        --path) path="$2"; shift ;;
        --base) base="$2"; shift ;;
    esac
    shift
done
git -C "${{repo_dir:-{self.main_checkout}}}" worktree add -q -b "$branch" "$path" "$base"
echo '{CREATED_WORKSPACE}'""",
        )
        write_stub(self.bin_dir / "herdr-api", "exit 0")
        write_stub(self.bin_dir / "herdr-dev", "exit 0")
        write_stub(self.bin_dir / "herdr-worktree-watch", "exit 0")
        write_stub(self.bin_dir / "herdr-lane-sweep", "exit 0")

    def run_herdr_worktree(
        self, cwd, *args, fork_start_timeout="30", base_path=None, watch_seconds=None, lanes_cli=None, session_id=None
    ):
        env = {
            key: value
            for key, value in os.environ.items()
            if key
            not in (
                "HCOM_PROCESS_ID",
                "PI_CODING_AGENT",
                "HERDR_HARNESS",
                "TUIOS_SOCKET",
                "HERDR_WORKTREE_WATCH_SECONDS",
                "CLAUDE_CODE_SESSION_ID",
                "MISE_DATA_DIR",
                "XDG_DATA_HOME",
            )
        }
        env["HERDR_LANES_CLI"] = str(lanes_cli or LANES_CLI)
        env["HERDR_SESSION_PANE"] = str(SESSION_PANE)
        env["HERDR_PUSH_BRANCH_CLI"] = str(PUSH_BRANCH_CLI)
        env["XDG_STATE_HOME"] = str(self.state_home)
        env["CLAUDE_CONFIG_DIR"] = str(self.config_dir)
        if watch_seconds is not None:
            env["HERDR_WORKTREE_WATCH_SECONDS"] = watch_seconds
        if session_id is not None:
            env["CLAUDE_CODE_SESSION_ID"] = session_id
        env["HOME"] = str(self.root)
        env["HERDR_WORKTREE_FORK_TIMEOUT"] = fork_start_timeout
        env["PATH"] = f"{self.bin_dir}:{base_path or env['PATH']}"
        return subprocess.run(
            [str(self.bin_dir / "herdr-worktree"), *args], cwd=cwd, env=env, capture_output=True, text=True
        )

    def add_session_row(self, file_stem, session_id, name):
        row = {"pid": os.getpid(), "sessionId": session_id, "name": name}
        (self.config_dir / "sessions" / f"{file_stem}.json").write_text(json.dumps(row))

    def commit_lockfiles(self, *lockfiles):
        for lockfile in lockfiles:
            lockfile_path = self.main_checkout / lockfile
            lockfile_path.parent.mkdir(parents=True, exist_ok=True)
            lockfile_path.write_text("{}\n")
        git(self.main_checkout, "add", *lockfiles)
        git(self.main_checkout, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "lockfiles")

    def stub_watcher(self):
        """A herdr-worktree-watch that records its arguments, one per line."""
        watch_args = self.root / "watch-args"
        write_stub(self.bin_dir / "herdr-worktree-watch", f'printf "%s\\n" "$@" > {watch_args}')
        return watch_args

    def wait_for_file(self, file_path):
        """The watcher runs detached, so its record appears after herdr-worktree exits."""
        for _ in range(50):
            if file_path.exists() and file_path.read_text():
                return
            time.sleep(0.1)
        self.fail(f"{file_path} was never written")

    def stub_fork(self, fork_pane):
        """The current pane runs claude; the new workspace's claude pane w1:p1 answers `pane get` with fork_pane."""
        write_stub(
            self.bin_dir / "herdr-api",
            f"""case "$1 $2" in
    "pane current") echo '{CLAUDE_PANE}' ;;
    "pane get") echo '{fork_pane}' ;;
esac""",
        )
        herdr_dev_args = self.root / "herdr-dev-args"
        write_stub(
            self.bin_dir / "herdr-dev",
            f'printf "%s\\0" "$@" > {herdr_dev_args}\necho w1:p1\nprintf "%s\\n" {shlex.quote(FORK_COMMAND)}',
        )
        return herdr_dev_args

    def lane_entry(self, name):
        """The lane file's entry for `name`, read through the lanes CLI; None when there is none."""
        env = dict(os.environ, XDG_STATE_HOME=str(self.state_home))
        finished = subprocess.run(["python3", str(LANES_CLI), "get", name], env=env, capture_output=True, text=True)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        return json.loads(finished.stdout)["entry"]

    def stub_recording_sweep(self):
        """A sweep stub that appends a line to the returned file on each call."""
        sweep_calls = self.root / "sweep-calls"
        write_stub(self.bin_dir / "herdr-lane-sweep", f"echo called >> {sweep_calls}")
        return sweep_calls

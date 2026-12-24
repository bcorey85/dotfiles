"""Runs herdr-worktree-prune against throwaway repos, each with a local bare repo as origin.

Checks that only a clean, merged, unused linked worktree is listed and removed, that every doubtful tree is kept with
a reason, and that --apply and --branches change nothing else. herdr-api is a stub; git is the real one, isolated
from the user's configuration.
"""

import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

from stubs import add_lane, write_stub

HERDR_WORKTREE_PRUNE = pathlib.Path(
    os.environ.get("HERDR_WORKTREE_PRUNE")
    or (pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin" / "herdr-worktree-prune")
)
LANES_CLI = (
    pathlib.Path(__file__).resolve().parents[2]
    / "agent-toolkit"
    / "claude"
    / ".claude"
    / "scripts"
    / "tools"
    / "lanes.py"
)
REAL_GIT = shutil.which("git")

# State lives in $STATE_DIR: workspaces.json and agents.json are the answers; `fail` makes every call fail, `garbage`
# makes every call print non-JSON, `fail-workspace` and `fail-agent` fail only that list, `fail-from-call` holding N
# fails every call from the Nth on. `calls` holds one line per call. When `dirty-on-call` holds N, the Nth call writes
# an untracked file into the folder named by `dirty-target`: it dirties a tree between the list and that tree's
# re-check without a race. When `workspaces-on-call` holds N, the Nth call first copies `workspaces-late.json` over
# the workspace answer: a workspace opens between the list and a re-check. `calls` holds "call <kind>" per call.
STUB_HERDR_API = r"""
state="$STATE_DIR"
echo "call $1" >> "$state/calls"
calls=$(wc -l < "$state/calls")
if [ -f "$state/dirty-on-call" ] && [ "$calls" -eq "$(cat "$state/dirty-on-call")" ]; then
    echo late > "$(cat "$state/dirty-target")/late.txt"
fi
if [ -f "$state/workspaces-on-call" ] && [ "$calls" -eq "$(cat "$state/workspaces-on-call")" ]; then
    cp "$state/workspaces-late.json" "$state/workspaces.json"
fi
if [ -f "$state/fail" ] || [ -f "$state/fail-$1" ]; then echo "herdr is down" >&2; exit 1; fi
if [ -f "$state/fail-from-call" ] && [ "$calls" -ge "$(cat "$state/fail-from-call")" ]; then
    echo "herdr is down" >&2
    exit 1
fi
if [ -f "$state/garbage" ]; then echo "not json {"; exit 0; fi
case "$1 $2" in
    "workspace list") cat "$state/workspaces.json" ;;
    "agent list") cat "$state/agents.json" ;;
    *) exit 1 ;;
esac
"""

# `git -C <dir> worktree remove $FAIL_PATH` fails; every other call runs the real git.
STUB_GIT_FAILING_ONE_REMOVAL = r"""
if [ "$3 $4" = "worktree remove" ] && [ "$5" = "$FAIL_PATH" ]; then
    echo "fatal: simulated removal failure" >&2
    exit 1
fi
exec "$REAL_GIT" "$@"
"""

# `git -C <dir> ls-remote` writes $STATE_DIR/asked, then waits for $STATE_DIR/proceed; every other call runs the
# real git.
STUB_GIT_SLOW_LS_REMOTE = r"""
if [ "$3" = "ls-remote" ]; then
    : > "$STATE_DIR/asked"
    while [ ! -e "$STATE_DIR/proceed" ]; do sleep 0.05; done
fi
exec "$REAL_GIT" "$@"
"""

# Every git call is appended to $GIT_LOG, then runs the real git.
STUB_GIT_LOGGING_CALLS = r"""
echo "$*" >> "$GIT_LOG"
exec "$REAL_GIT" "$@"
"""

# Just before `git -C <dir> update-ref -d refs/heads/$MOVE_BRANCH ...` runs, the branch is moved to $MOVE_TO, as
# another process would do between the check and the delete. Then the real git runs the delete.
STUB_GIT_MOVING_ONE_BRANCH = r"""
if [ "$3 $4" = "update-ref -d" ] && [ "$5" = "refs/heads/$MOVE_BRANCH" ]; then
    "$REAL_GIT" -C "$2" update-ref "refs/heads/$MOVE_BRANCH" "$MOVE_TO"
fi
exec "$REAL_GIT" "$@"
"""

# `git config --remove-section` fails with a lock error; every other call runs the real git.
STUB_GIT_FAILING_CONFIG = r"""
if [ "$3 $4" = "config --remove-section" ]; then
    echo "error: could not lock config file" >&2
    exit 255
fi
exec "$REAL_GIT" "$@"
"""

# The Nth `git -C <dir> worktree list` call ($FAIL_LIST_CALL, counted in $STATE_DIR/list-calls) fails; every other
# call runs the real git. The first list of a run is the one that reads the world before the plan.
STUB_GIT_FAILING_ONE_WORKTREE_LIST = r"""
if [ "$3 $4" = "worktree list" ]; then
    echo list >> "$STATE_DIR/list-calls"
    if [ "$(wc -l < "$STATE_DIR/list-calls")" -eq "$FAIL_LIST_CALL" ]; then
        echo "fatal: simulated list failure" >&2
        exit 1
    fi
fi
exec "$REAL_GIT" "$@"
"""

# Rewrites the todo list of an interactive rebase so that its first commit stops the rebase with `edit`.
STUB_SEQUENCE_EDITOR = r"""
sed 's/^pick/edit/' "$1" > "$1.new"
mv "$1.new" "$1"
"""

STUB_LSOF = r"""
echo p4242
echo csleep
echo fcwd
echo "n$LSOF_CWD"
"""


def path_without_herdr_api():
    kept = [
        folder for folder in os.environ["PATH"].split(os.pathsep) if not (pathlib.Path(folder) / "herdr-api").exists()
    ]
    return os.pathsep.join(kept)


def load_script_module():
    loader = importlib.machinery.SourceFileLoader("herdr_worktree_prune_under_test", str(HERDR_WORKTREE_PRUNE))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    # dataclasses looks its module up by name when annotations are strings.
    sys.modules[loader.name] = module
    loader.exec_module(module)
    return module


def load_lib_module(name):
    """A shared module from the lib folder beside the script under test."""
    lib_folder = str(HERDR_WORKTREE_PRUNE.resolve().parent.parent / "lib")
    if lib_folder not in sys.path:
        sys.path.insert(0, lib_folder)
    return importlib.import_module(name)


class Lab:
    """A main checkout, its bare origin, and helpers that make lane worktrees."""

    def __init__(self, root, default="main"):
        self.root = root
        self.default = default
        root.mkdir(parents=True, exist_ok=True)
        self.home = root / "home"
        self.home.mkdir()
        self.bin_dir = root / "bin"
        self.bin_dir.mkdir()
        self.state_dir = root / "state"
        self.state_dir.mkdir()
        write_stub(self.bin_dir / "herdr-api", STUB_HERDR_API)
        self.set_workspaces([])
        self.set_agents([])
        self.env = self.make_env()
        self.origin = root / "origin.git"
        self.main = root / "repo"
        self.git(root, "init", "--bare", "-b", default, str(self.origin))
        self.git(root, "init", "-b", default, str(self.main))
        self.commit(self.main, "base.txt")
        self.git(self.main, "remote", "add", "origin", str(self.origin))
        self.git(self.main, "push", "-u", "origin", default)
        self.git(self.main, "remote", "set-head", "origin", "--auto")

    def make_env(self):
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_") and key != "TUIOS_SOCKET"}
        env.update(
            {
                "HOME": str(self.home),
                "PATH": f"{self.bin_dir}{os.pathsep}{path_without_herdr_api()}",
                "STATE_DIR": str(self.state_dir),
                "GIT_CONFIG_GLOBAL": "/dev/null",
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_AUTHOR_NAME": "Test",
                "GIT_AUTHOR_EMAIL": "test@example.invalid",
                "GIT_COMMITTER_NAME": "Test",
                "GIT_COMMITTER_EMAIL": "test@example.invalid",
            }
        )
        return env

    def set_workspaces(self, workspaces):
        self.write_state("workspaces.json", {"result": {"workspaces": workspaces}})

    def set_agents(self, agents):
        self.write_state("agents.json", {"result": {"agents": agents}})

    def write_state(self, name, value):
        (self.state_dir / name).write_text(json.dumps(value))

    def git(self, cwd, *args, check=True):
        done = subprocess.run(
            [REAL_GIT, "-C", str(cwd), *args], env=self.env, capture_output=True, text=True, timeout=60
        )
        if check and done.returncode != 0:
            raise AssertionError(f"git {args} failed in {cwd}: {done.stderr}")
        return done

    def commit(self, cwd, filename, text="x\n"):
        (pathlib.Path(cwd) / filename).write_text(text)
        self.git(cwd, "add", filename)
        self.git(cwd, "commit", "-q", "-m", f"add {filename}")

    def lane(self, name, branch=None, commits=1):
        """A worktree beside the main checkout, on its own branch, with `commits` commits."""
        branch = branch or f"feature/{name}"
        tree = self.root / name
        self.git(self.main, "worktree", "add", "-q", "-b", branch, str(tree))
        for number in range(commits):
            self.commit(tree, f"{name.replace(' ', '_')}-{number}.txt")
        return tree

    def merge(self, branch):
        self.git(self.main, "merge", "-q", "--no-ff", "--no-edit", branch)
        self.git(self.main, "push", "-q", "origin", self.default)

    def merged_lane(self, name, branch=None):
        tree = self.lane(name, branch)
        self.merge(branch or f"feature/{name}")
        return tree

    def branches(self):
        listed = self.git(self.main, "for-each-ref", "--format=%(refname:short)", "refs/heads").stdout
        return set(listed.split())

    def worktree_list(self):
        return self.git(self.main, "worktree", "list", "--porcelain").stdout

    def herdr_calls(self, kind=None):
        """The number of herdr-api calls, or of the calls to one list (`workspace`, `agent`) when `kind` is set."""
        calls_file = self.state_dir / "calls"
        if not calls_file.exists():
            return 0
        lines = calls_file.read_text().splitlines()
        if kind is None:
            return len(lines)
        return lines.count(f"call {kind}")

    def branch_config(self):
        """The `branch.*` config lines, sorted."""
        asked = self.git(self.main, "config", "--get-regexp", r"^branch\.", check=False)
        return sorted(asked.stdout.splitlines())

    def tip(self, branch):
        return self.git(self.main, "rev-parse", f"refs/heads/{branch}").stdout.strip()

    def ahead_lane(self, name, branch):
        """A merged lane whose local tip is one commit ahead of its own upstream origin/<branch>."""
        tree = self.lane(name, branch)
        self.git(tree, "push", "-q", "-u", "origin", branch)
        self.commit(tree, "after-push.txt")
        self.merge(branch)
        return tree

    def root_commit(self):
        return self.git(self.main, "rev-list", "--max-parents=0", self.default).stdout.split()[0]

    def worktree_free_lane(self, name, branch):
        """A merged branch pushed with upstream tracking whose worktree is already gone."""
        tree = self.lane(name, branch)
        self.git(tree, "push", "-q", "-u", "origin", branch)
        self.merge(branch)
        self.git(self.main, "worktree", "remove", str(tree))
        return tree

    def lanes(self, *args):
        """Run the lanes cli against this lab's lane state folder."""
        done = subprocess.run(
            [sys.executable, self.env["HERDR_LANES_CLI"], *args],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if done.returncode != 0:
            raise AssertionError(f"lanes {args} failed: {done.stderr}")
        return done

    def open_lane(self, name, tree, base_commit=None, base_branch=None, branch=None):
        base_arguments = ["--base-commit", base_commit] if base_commit else []
        if base_branch:
            base_arguments += ["--base-branch", base_branch]
        lanes_cli = self.env["HERDR_LANES_CLI"]
        add_lane(lanes_cli, self.env, name, tree, self.main, branch or f"feature/{name}", *base_arguments)

    def prune(self, *args, cwd=None, env=None):
        return subprocess.run(
            [str(HERDR_WORKTREE_PRUNE), *args],
            cwd=str(cwd or self.main),
            env=env or self.env,
            capture_output=True,
            text=True,
            timeout=120,
        )


def line_of(finished, tree):
    """The listing line for `tree`: its path is followed by two spaces and the bracketed branch."""
    for line in finished.stdout.splitlines():
        if f"  {tree}  [" in line:
            return line
    raise AssertionError(f"no line for {tree} in:\n{finished.stdout}\n{finished.stderr}")


class PruneTestCase(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(scratch.name).resolve()
        self.lab = Lab(self.root / "lab")
        lane_state = self.root / "lane-state"
        lane_state.mkdir()
        self.lab.env["XDG_STATE_HOME"] = str(lane_state)
        self.lab.env["HERDR_LANES_CLI"] = str(LANES_CLI)

    def integration_lab(self):
        integration = self.root / "integration"
        self.lab.git(self.lab.main, "worktree", "add", "-q", "-b", "integration", str(integration))
        return integration

    def merge_into_integration(self, integration, branch):
        self.lab.git(integration, "merge", "-q", "--no-ff", "--no-edit", branch)

    def hold_cwd(self, folder):
        holder = subprocess.Popen(["sleep", "300"], cwd=str(folder))
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        return holder

    def add_plan_file(self, tree, lane, name="00-ticket.md"):
        plan_file = tree / "docs" / "plans" / lane / name
        plan_file.parent.mkdir(parents=True, exist_ok=True)
        plan_file.write_text("plan\n")
        return plan_file

    def assert_kept_and_untouched(self, tree, branch, finished, reason):
        self.assertTrue(tree.exists(), f"{tree} was removed")
        self.assertIn(branch, self.lab.branches())
        self.assertIn(reason, line_of(finished, tree))
        self.assertTrue(line_of(finished, tree).startswith("keep"), line_of(finished, tree))

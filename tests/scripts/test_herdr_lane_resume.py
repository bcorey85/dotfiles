"""Runs herdr-lane-resume against stub herdr commands and the real lanes.py.

The stubs sit beside a copy of the script, so the script finds herdr-dev and herdr-worktree-prune in its own folder.
Each stub appends what it was called with to one events file, so a test can check the order of the calls.
"""

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

import toolkit_paths
from stubs import add_submodule, copy_sourced_libs, run_through_stow_symlink, write_stub

BIN_DIR = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin"
HERDR_LANE_RESUME = pathlib.Path(os.environ.get("HERDR_LANE_RESUME", BIN_DIR / "herdr-lane-resume"))
LANES_CLI = pathlib.Path(os.environ.get("HERDR_LANES_CLI", toolkit_paths.TOOLS_DIR / "lanes.py"))
SESSION_PANE = pathlib.Path(os.environ.get("SESSION_PANE_SCRIPT", toolkit_paths.TOOLS_DIR / "session_pane.py"))

REAL_PRUNE = pathlib.Path(os.environ.get("HERDR_WORKTREE_PRUNE") or BIN_DIR / "herdr-worktree-prune")

BRIEF = "build the thing"
NAME = "repo-fork"
NEW_WORKSPACE = '{"result":{"workspace":{"workspace_id":"wNew"}}}'

# A close stub that exits 1 when told to; otherwise it writes the `closed` marker file, empties
# the workspace list and empties the agent list unless the agents stay.
CLOSE_BODY = """if [ -e "$STATE_DIR/close-fails" ]; then exit 1; fi
touch "$STATE_DIR/closed"
echo '{"result":{"workspaces":[]}}' > "$STATE_DIR/workspaces.json"
if [ ! -e "$STATE_DIR/agents-stay" ]; then echo '{"result":{"agents":[]}}' > "$STATE_DIR/agents.json"; fi"""

HERDR_BODY = f"""printf 'herdr %s\\n' "$*" >> "$EVENTS"
case "$1 $2" in
    "worktree open") echo '{NEW_WORKSPACE}' ;;
    "workspace close") {CLOSE_BODY} ;;
esac
exit 0"""

HERDR_API_BODY = f"""case "$1 $2" in
    "agent list") if [ -e "$STATE_DIR/agent-list-fails" ]; then exit 1; fi
        if [ -e "$STATE_DIR/agent-list-fails-after-close" ] && [ -e "$STATE_DIR/closed" ]; then exit 1; fi
        cat "$STATE_DIR/agents.json"; exit 0 ;;
    "workspace list") cat "$STATE_DIR/workspaces.json"; exit 0 ;;
esac
printf 'herdr-api %s\\n' "$*" >> "$EVENTS"
case "$1 $2" in
    "workspace create") echo '{NEW_WORKSPACE}' ;;
    "workspace close") {CLOSE_BODY} ;;
esac
exit 0"""

HERDR_DEV_BODY = """printf 'herdr-dev %s\\n' "$*" >> "$EVENTS"
exit 0"""

# With $STATE_DIR/real-prune, --check and --remove go to the real prune script and record no event.
# Otherwise --check prints check-verdict.json (default: remove), and --remove is recorded, then removes
# the folder or, with remove-keeps, prints a reason and exits 1. --apply is recorded; prune-fails exits 3.
PRUNE_BODY = """if [ -e "$STATE_DIR/real-prune" ] && { [ "$1" = "--check" ] || [ "$1" = "--remove" ]; }; then
    exec "$REAL_PRUNE" "$@"
fi
if [ "$1" = "--check" ]; then
    if [ -e "$STATE_DIR/check-sets-agents" ]; then cp "$STATE_DIR/check-sets-agents" "$STATE_DIR/agents.json"; fi
    if [ -e "$STATE_DIR/check-sets-workspaces" ]; then
        cp "$STATE_DIR/check-sets-workspaces" "$STATE_DIR/workspaces.json"
    fi
    cat "$STATE_DIR/check-verdict.json" 2>/dev/null || echo '{"verdict":"remove","code":null,"reason":null}'
    exit 0
fi
if [ "$1" = "--remove" ]; then
    printf 'prune %s %s entry=%s\\n' "$PWD" "$*" "$(python3 "$HERDR_LANES_CLI" list | grep -c '"name"')" >> "$EVENTS"
    if [ -e "$STATE_DIR/remove-keeps" ]; then echo "kept $2 (process): the stub keeps it" >&2; exit 1; fi
    rm -rf "$2"
    exit 0
fi
printf 'prune %s %s lanes=%s\\n' "$PWD" "$*" "$(python3 "$HERDR_LANES_CLI" list)" >> "$EVENTS"
if [ -e "$STATE_DIR/prune-fails" ]; then exit 3; fi
exit 0"""


def agent(pane_id, cwd, status, kind="claude"):
    return {"pane_id": pane_id, "cwd": str(cwd), "agent": kind, "agent_status": status}


# A lanes.py stand-in: `get` reports no entry, every other verb fails.
LANES_LIST_FAILS = """import sys
if sys.argv[1] == "get":
    print('{"entry": null}')
    sys.exit(0)
sys.exit(1)
"""


def workspace(workspace_id, checkout_path):
    return {"workspace_id": workspace_id, "label": NAME, "worktree": {"checkout_path": str(checkout_path)}}


class HerdrLaneResumeTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(os.path.realpath(scratch.name))

        self.main_checkout = self.root / "repo"
        self.main_checkout.mkdir()
        self.worktree = self.root / NAME
        self.worktree.mkdir()

        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.script = self.bin_dir / "herdr-lane-resume"
        shutil.copy(HERDR_LANE_RESUME, self.script)
        copy_sourced_libs(self.root)
        self.script.chmod(0o755)
        write_stub(self.bin_dir / "herdr", HERDR_BODY)
        write_stub(self.bin_dir / "herdr-api", HERDR_API_BODY)
        write_stub(self.bin_dir / "herdr-dev", HERDR_DEV_BODY)
        write_stub(self.bin_dir / "herdr-worktree-prune", PRUNE_BODY)

        self.state_dir = self.root / "stub-state"
        self.state_dir.mkdir()
        self.state_home = self.root / "state"
        self.events = self.root / "events"
        self.set_agents([])
        self.set_workspaces([])

    def set_agents(self, agents):
        (self.state_dir / "agents.json").write_text(json.dumps({"result": {"agents": agents}}))

    def set_workspaces(self, workspaces):
        (self.state_dir / "workspaces.json").write_text(json.dumps({"result": {"workspaces": workspaces}}))

    def write_state_file(self, name, text):
        stub = self.state_dir / name
        stub.write_text(text)
        return stub

    def env(self, tuios=False):
        env = {key: value for key, value in os.environ.items() if key != "TUIOS_SOCKET"}
        env.update(
            {
                "HOME": str(self.root),
                "PATH": f"{self.bin_dir}:{env['PATH']}",
                "XDG_STATE_HOME": str(self.state_home),
                "CLAUDE_CONFIG_DIR": str(self.root / "config"),
                "HERDR_LANES_CLI": str(LANES_CLI),
                "REAL_PRUNE": str(REAL_PRUNE),
                "HERDR_SESSION_PANE": str(SESSION_PANE),
                "HERDR_LANE_CLOSE_WAIT": "0",
                "EVENTS": str(self.events),
                "STATE_DIR": str(self.state_dir),
            }
        )
        if tuios:
            env["TUIOS_SOCKET"] = str(self.root / "tuios.sock")
        return env

    def lanes(self, *args, stdin=""):
        return subprocess.run(
            ["python3", str(LANES_CLI), *args], env=self.env(), input=stdin, capture_output=True, text=True, check=True
        )

    def add_lane(self, session_id="s1"):
        self.lanes(
            "add",
            "--name",
            NAME,
            "--worktree",
            str(self.worktree),
            "--main-checkout",
            str(self.main_checkout),
            "--branch",
            "fork",
            stdin=BRIEF,
        )
        if session_id:
            self.lanes("set-session", NAME, session_id)

    def lane_names(self):
        return [lane["name"] for lane in json.loads(self.lanes("list").stdout)["lanes"]]

    def run_script(self, *args, tuios=False, extra_env=None, cwd=None):
        env = {**self.env(tuios), **(extra_env or {})}
        return subprocess.run(
            ["bash", str(self.script), *args], env=env, capture_output=True, text=True, timeout=60, cwd=cwd
        )

    def recorded_events(self):
        if not self.events.exists():
            return []
        return self.events.read_text().splitlines()

    def prune_event(self, lane_names):
        return f"prune {self.main_checkout} --apply lanes={json.dumps({'lanes': lane_names})}"

    def remove_event(self, wait="0"):
        """The stub's record of `--remove` for a lane whose entry is still there."""
        return f"prune {self.main_checkout} --remove {self.worktree} --wait {wait} --lane {NAME} entry=1"


class ResumeTest(HerdrLaneResumeTest):
    def test_resume_opens_the_workspace_and_runs_herdr_dev_resume(self):
        self.add_lane()

        result = self.run_script(NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.recorded_events(),
            [
                f"herdr worktree open --cwd {self.main_checkout} --path {self.worktree} --label {NAME} --focus",
                f"herdr-dev --headless --resume {self.worktree} wNew s1 {BRIEF}",
            ],
        )

    def test_resume_under_tuios_creates_and_focuses_the_workspace(self):
        self.add_lane()

        result = self.run_script(NAME, tuios=True)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.recorded_events(),
            [
                f"herdr-api workspace create --cwd {self.worktree} --label {NAME} --focus",
                "herdr-api workspace focus wNew",
                f"herdr-dev --headless --resume {self.worktree} wNew s1 {BRIEF}",
            ],
        )

    def test_each_stop_exits_1_with_its_message_and_starts_nothing(self):
        def worktree_gone():
            self.add_lane()
            self.worktree.rmdir()

        def no_session_id():
            self.add_lane(session_id="")

        def live_agent():
            self.add_lane()
            self.set_agents([agent("p7", self.worktree / "src", "idle")])

        def open_workspace():
            self.add_lane()
            self.set_workspaces([workspace("wOpen", self.worktree)])

        cases = [
            ("no entry", lambda: None, f"no lane named {NAME}"),
            ("worktree gone", worktree_gone, f"worktree gone; run herdr-lane-resume --close {NAME}"),
            ("no session id", no_session_id, "the lane never reported a session id"),
            ("live agent", live_agent, "lane is live in pane p7"),
            ("open workspace", open_workspace, "workspace wOpen is already open on it; close it, then rerun"),
        ]
        for label, arrange, message in cases:
            with self.subTest(label):
                shutil.rmtree(self.state_home, ignore_errors=True)
                self.worktree.mkdir(exist_ok=True)
                self.set_agents([])
                self.set_workspaces([])
                arrange()

                result = self.run_script(NAME)

                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(message, result.stderr)
                self.assertEqual(self.recorded_events(), [])
                expected_lanes = [] if label == "no entry" else [NAME]
                self.assertEqual(self.lane_names(), expected_lanes)

    def test_label_only_workspace_blocks_resume_under_tuios_only(self):
        self.add_lane()
        self.set_workspaces([{"workspace_id": "wLabel", "label": NAME}])

        blocked = self.run_script(NAME, tuios=True)
        self.assertEqual(blocked.returncode, 1)
        self.assertIn("workspace wLabel is already open on it", blocked.stderr)

        allowed = self.run_script(NAME)
        self.assertEqual(allowed.returncode, 0, allowed.stderr)

    def test_failed_agent_list_stops_resume_and_changes_nothing(self):
        self.add_lane()
        (self.state_dir / "agent-list-fails").write_text("")

        result = self.run_script(NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn("herdr-api agent list failed", result.stderr)
        self.assertEqual(self.recorded_events(), [])
        self.assertEqual(self.lane_names(), [NAME])

    def test_agent_in_a_sibling_folder_with_a_shared_prefix_does_not_block_resume(self):
        self.add_lane()
        sibling = self.root / f"{NAME}-2"
        sibling.mkdir()
        self.set_agents([agent("p9", sibling, "working")])

        result = self.run_script(NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.recorded_events()), 2)

    def test_agent_cwd_through_a_symlink_blocks_resume(self):
        self.add_lane()
        link = self.root / "link-to-worktree"
        link.symlink_to(self.worktree)
        self.set_agents([agent("p8", link, "idle")])

        result = self.run_script(NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn("lane is live in pane p8", result.stderr)

    def test_an_agent_with_no_cwd_does_not_count_as_inside_the_lane(self):
        self.add_lane()
        self.set_agents([agent("p6", "", "idle")])

        result = self.run_script(NAME, cwd=self.worktree)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.recorded_events()), 2)

    def test_agent_with_a_null_status_still_blocks_resume(self):
        self.add_lane()
        self.set_agents([agent("p5", self.worktree, None)])

        result = self.run_script(NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn("lane is live in pane p5", result.stderr)

    def test_agent_that_is_not_claude_blocks_resume(self):
        self.add_lane()
        self.set_agents([agent("p4", self.worktree, "idle", kind="codex")])

        result = self.run_script(NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn("lane is live in pane p4", result.stderr)
        self.assertEqual(self.recorded_events(), [])

    def test_failing_lanes_cli_stops_with_its_own_message(self):
        failing_get = self.write_state_file("failing_get.py", "import sys\nsys.exit(1)\n")
        failing_list = self.write_state_file("failing_list.py", LANES_LIST_FAILS)
        cases = [
            ("get fails", failing_get, f"lanes.py get {NAME} failed"),
            ("list fails", failing_list, "lanes.py list failed"),
        ]
        for label, cli, message in cases:
            with self.subTest(label):
                result = self.run_script(NAME, extra_env={"HERDR_LANES_CLI": str(cli)})

                self.assertEqual(result.returncode, 1)
                self.assertIn(message, result.stderr)
                self.assertNotIn("no lane named", result.stderr)
                self.assertEqual(self.recorded_events(), [])

    def test_unknown_name_lists_the_known_lanes(self):
        self.add_lane()

        result = self.run_script("other")

        self.assertEqual(result.returncode, 1)
        self.assertIn(f"known lanes: {NAME}", result.stderr)


class ReownTest(HerdrLaneResumeTest):
    def register(self, name, session_id, pid=None):
        sessions = self.root / "config" / "sessions"
        sessions.mkdir(parents=True, exist_ok=True)
        row = {"pid": os.getpid() if pid is None else pid, "name": name, "sessionId": session_id}
        (sessions / f"{session_id}.json").write_text(json.dumps(row))

    def test_reown_prints_the_old_and_new_owner(self):
        self.add_lane()
        self.register("alpha", "sid-a")
        self.register("beta", "sid-b")
        first = self.run_script("--reown", NAME, "alpha")
        self.assertEqual(0, first.returncode, first.stderr)
        self.assertEqual(f"{NAME}: owner none recorded -> alpha (sid-a)\n", first.stdout)

        result = self.run_script("--reown", NAME, "sid-b")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(f"{NAME}: owner alpha -> beta (sid-b)\n", result.stdout)
        stored = self.lanes("get", NAME)
        entry = json.loads(stored.stdout)["entry"]
        self.assertEqual(("sid-b", "beta"), (entry["orchestrator"], entry["reports_to"]))

    def test_reown_from_a_dead_owner_prints_the_gone_id(self):
        self.add_lane()
        self.register("alpha", "sid-a")
        self.register("beta", "sid-b")
        self.assertEqual(0, self.run_script("--reown", NAME, "alpha").returncode)
        self.register("alpha", "sid-a", pid=10**30)

        result = self.run_script("--reown", NAME, "beta")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(f"{NAME}: owner sid-a (gone) -> beta (sid-b)\n", result.stdout)

    def test_reown_to_the_same_owner_says_so_and_exits_0(self):
        self.add_lane()
        self.register("alpha", "sid-a")
        self.run_script("--reown", NAME, "alpha")

        result = self.run_script("--reown", NAME, "alpha")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(f"{NAME}: already owned by alpha (sid-a)\n", result.stdout)

    def test_reown_of_a_renamed_owner_prints_the_old_recorded_name(self):
        self.add_lane()
        self.register("alpha", "sid-a")
        self.run_script("--reown", NAME, "alpha")
        self.register("alpha-renamed", "sid-a")

        result = self.run_script("--reown", NAME, "sid-a")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(f"{NAME}: owner alpha -> alpha-renamed (sid-a)\n", result.stdout)

    def test_reown_makes_no_herdr_call(self):
        self.add_lane()
        self.register("alpha", "sid-a")
        self.register("beta", "sid-b")
        for tuios, new_owner in ((False, "alpha"), (True, "beta")):
            with self.subTest(tuios=tuios):
                result = self.run_script("--reown", NAME, new_owner, tuios=tuios)

                self.assertEqual(0, result.returncode, result.stderr)
                self.assertIn("->", result.stdout)
                self.assertEqual([], self.recorded_events())

    def test_reown_to_a_dead_session_changes_nothing(self):
        self.add_lane()
        self.register("gone", "sid-dead", pid=10**30)
        file = self.state_home / "herdr-lanes" / f"{NAME}.json"
        before = file.read_bytes()

        result = self.run_script("--reown", NAME, "gone")

        self.assertEqual(1, result.returncode)
        self.assertIn("no live session", result.stderr)
        self.assertEqual(before, file.read_bytes())
        self.assertEqual([], self.recorded_events())

    def test_reown_with_a_held_lane_lock_exits_1_naming_the_lock(self):
        self.add_lane()
        self.register("alpha", "sid-a")
        lock_path = self.state_home / "herdr-lanes" / "lanes.lock"
        holder_code = textwrap.dedent(f"""
            import sys, time
            sys.path.insert(0, {str(toolkit_paths.LIB_DIR)!r})
            import file_lock
            with file_lock.hold_exclusive({str(lock_path)!r}, 1):
                print("held", flush=True)
                time.sleep(30)
        """)
        holder = subprocess.Popen([sys.executable, "-c", holder_code], stdout=subprocess.PIPE, text=True)
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        self.assertEqual("held", holder.stdout.readline().strip())

        result = self.run_script("--reown", NAME, "alpha")

        self.assertEqual(1, result.returncode)
        self.assertIn(f"lock {lock_path} held for 10s", result.stderr)

    def test_reown_of_an_unknown_lane_lists_the_known_lanes(self):
        self.add_lane()
        self.register("alpha", "sid-a")

        result = self.run_script("--reown", "other", "alpha")

        self.assertEqual(1, result.returncode)
        self.assertIn(f"no lane named other; known lanes: {NAME}", result.stderr)

    def test_reown_needs_exactly_a_lane_and_a_session(self):
        self.add_lane()
        for arguments in ((), (NAME,), (NAME, "a", "b"), ("", "a"), (NAME, ""), ("-x", "a"), (NAME, "-x")):
            with self.subTest(arguments=arguments):
                result = self.run_script("--reown", *arguments)

                self.assertEqual(1, result.returncode)
                self.assertIn("usage: herdr-lane-resume --reown", result.stderr)


class CloseTest(HerdrLaneResumeTest):
    def arrange_open_lane(self, status="idle"):
        self.add_lane()
        self.set_agents([agent("p1", self.worktree, status)])
        self.set_workspaces([workspace("wX", self.worktree)])

    def test_close_closes_the_workspace_then_removes_the_worktree_then_the_entry(self):
        self.arrange_open_lane()

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX", self.remove_event()])
        self.assertIn(f"removed lane entry {NAME}", result.stdout)
        self.assertEqual(self.lane_names(), [])

    def test_close_under_tuios_closes_through_herdr_api(self):
        self.arrange_open_lane()

        result = self.run_script("--close", NAME, tuios=True)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr-api workspace close wX", self.remove_event()])

    def test_label_only_workspace_is_closed_under_tuios_only(self):
        self.add_lane()
        self.set_workspaces([{"workspace_id": "wX", "label": NAME}])

        tuios_result = self.run_script("--close", NAME, tuios=True)
        self.assertEqual(tuios_result.returncode, 0, tuios_result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr-api workspace close wX", self.remove_event()])

        self.events.unlink()
        self.worktree.mkdir()
        self.add_lane()
        self.set_workspaces([{"workspace_id": "wX", "label": NAME}])
        keep = {"verdict": "keep", "code": "herdr", "reason": "herdr workspace carries this folder's name"}
        self.write_state_file("check-verdict.json", json.dumps(keep))
        plain_result = self.run_script("--close", NAME)
        self.assertEqual(plain_result.returncode, 1)
        self.assertIn("carries this folder's name", plain_result.stderr)
        self.assertEqual(self.recorded_events(), [])
        self.assertEqual(self.lane_names(), [NAME])

    def test_failed_agent_list_stops_close_and_changes_nothing(self):
        self.arrange_open_lane()
        (self.state_dir / "agent-list-fails").write_text("")

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn("herdr-api agent list failed", result.stderr)
        self.assertEqual(self.recorded_events(), [])
        self.assertEqual(self.lane_names(), [NAME])

    def test_a_failed_agent_list_that_prints_only_to_stdout_gives_that_text_in_the_stop(self):
        self.arrange_open_lane()
        real_python = toolkit_paths.REAL_PYTHON
        write_stub(
            self.bin_dir / "python3",
            f'if [ "$2" = agents-in ]; then echo "list text on stdout"; exit 1; fi\nexec {real_python} "$@"',
        )

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn("list text on stdout; nothing changed", result.stderr)
        self.assertEqual(self.recorded_events(), [])

    def test_stderr_noise_from_a_successful_agent_list_does_not_break_a_close(self):
        self.arrange_open_lane()
        real_python = toolkit_paths.REAL_PYTHON
        write_stub(
            self.bin_dir / "python3",
            f'''if [ "$2" = agents-in ]; then echo 'WARN mise is not reachable' >&2; fi
exec {real_python} "$@"''',
        )

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX", self.remove_event()])

    def test_a_failed_agent_list_still_prints_its_stderr_reason(self):
        self.arrange_open_lane()
        real_python = toolkit_paths.REAL_PYTHON
        write_stub(
            self.bin_dir / "python3",
            f'''if [ "$2" = agents-in ]; then
  echo '[]'; echo 'herdr server unreachable' >&2; exit 2
fi
exec {real_python} "$@"''',
        )

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "herdr-lane-resume: herdr server unreachable; nothing changed\n")
        self.assertEqual(self.recorded_events(), [])
        self.assertEqual(self.lane_names(), [NAME])

    def test_workspace_with_a_null_label_is_still_closed(self):
        self.add_lane()
        self.set_workspaces([{"workspace_id": "wX", "label": None, "worktree": {"checkout_path": str(self.worktree)}}])

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX", self.remove_event()])

    def test_unexpected_list_shapes_stop_the_close_before_anything_changes(self):
        shapes = [{"result": {}}, {"result": {"agents": None, "workspaces": None}}]
        for shape in shapes:
            for listing in ("agents", "workspaces"):
                with self.subTest(shape=shape, listing=listing):
                    shutil.rmtree(self.state_home, ignore_errors=True)
                    self.arrange_open_lane()
                    (self.state_dir / f"{listing}.json").write_text(json.dumps(shape))

                    result = self.run_script("--close", NAME)

                    self.assertEqual(result.returncode, 1)
                    expected = "printed no agents list" if listing == "agents" else "unexpected shape"
                    self.assertIn(expected, result.stderr)
                    self.assertEqual(self.recorded_events(), [])
                    self.assertEqual(self.lane_names(), [NAME])

    def test_failed_poll_after_the_close_keeps_the_entry(self):
        self.arrange_open_lane()
        (self.state_dir / "agent-list-fails-after-close").write_text("")

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn("the workspaces are already closed and the lane entry is kept", result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX"])
        self.assertEqual(self.lane_names(), [NAME])

    def test_working_agent_listed_before_an_idle_one_still_refuses(self):
        # Racy by nature: an awk that exits at its first match SIGPIPEs agents_in only when it exits
        # before the last printf. Many idle rows after the working one make that likely, not certain.
        self.add_lane()
        idle_agents = [agent(f"p{n}", self.worktree, "idle") for n in range(2, 12)]
        self.set_agents([agent("p1", self.worktree, "working"), *idle_agents])

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn("has a working agent in pane p1", result.stderr)

    def test_non_claude_working_agent_does_not_refuse_close(self):
        self.arrange_open_lane()
        self.set_agents([agent("p1", self.worktree, "working", kind="codex")])

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)

    def test_poll_waits_for_a_non_claude_agent_and_warns_when_it_stays(self):
        self.arrange_open_lane()
        self.set_agents([agent("p1", self.worktree, "idle", kind="codex")])
        (self.state_dir / "agents-stay").write_text("")

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"an agent still runs in {self.worktree}", result.stderr)
        self.assertNotIn("the prune will keep it", result.stderr)

    def test_a_bad_wait_value_stops_the_close_before_anything_changes(self):
        self.arrange_open_lane()

        result = self.run_script("--close", NAME, extra_env={"HERDR_LANE_CLOSE_WAIT": "abc"})

        self.assertEqual(result.returncode, 1)
        self.assertIn("must be a whole number of seconds", result.stderr)
        self.assertEqual(self.recorded_events(), [])
        self.assertEqual(self.lane_names(), [NAME])

    def test_a_wait_value_of_more_than_six_digits_stops_the_close_before_anything_changes(self):
        self.arrange_open_lane()

        for value in ("1000000", "0000010"):
            with self.subTest(value):
                result = self.run_script("--close", NAME, extra_env={"HERDR_LANE_CLOSE_WAIT": value})

                self.assertEqual(result.returncode, 1)
                self.assertIn("at most 6 digits", result.stderr)
                self.assertEqual(self.recorded_events(), [])
                self.assertEqual(self.lane_names(), [NAME])

    def test_an_agent_that_starts_working_during_the_check_refuses_the_close(self):
        self.arrange_open_lane()
        working = {"result": {"agents": [agent("p1", self.worktree, "working")]}}
        self.write_state_file("check-sets-agents", json.dumps(working))

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn(f"lane {NAME} has a working agent in pane p1", result.stderr)
        self.assertEqual(self.recorded_events(), [])
        self.assertEqual(self.lane_names(), [NAME])

    def test_gone_worktree_with_prune_runs_the_prune(self):
        self.add_lane()
        self.worktree.rmdir()

        result = self.run_script("--close", "--prune", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        events = self.recorded_events()
        self.assertTrue(any("--apply" in event for event in events))
        self.assertEqual([event for event in events if "--remove" in event], [])
        self.assertEqual(self.lane_names(), [])

    def test_working_agent_in_a_sibling_folder_with_a_shared_prefix_does_not_refuse(self):
        self.arrange_open_lane()
        sibling = self.root / f"{NAME}-2"
        sibling.mkdir()
        self.set_agents([agent("p1", sibling, "working")])

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX", self.remove_event()])

    def test_workspace_checkout_through_a_symlink_is_closed(self):
        self.add_lane()
        link = self.root / "link-to-worktree"
        link.symlink_to(self.worktree)
        self.set_workspaces([workspace("wX", link)])

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX", self.remove_event()])

    def test_a_leading_zero_wait_is_read_as_decimal(self):
        # Bash reads "09" as bad octal and ends the poll loop at once with a warning; the agents
        # leave at once, so no sleep and no stderr.
        self.arrange_open_lane()

        result = self.run_script("--close", NAME, extra_env={"HERDR_LANE_CLOSE_WAIT": "09"})

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX", self.remove_event(wait="09")])

    def test_prune_exit_code_is_the_script_exit_code(self):
        self.arrange_open_lane()
        (self.state_dir / "prune-fails").write_text("")

        result = self.run_script("--close", "--prune", NAME)

        self.assertEqual(result.returncode, 3)
        self.assertEqual(self.lane_names(), [])

    def test_gone_main_checkout_with_a_folder_present_refuses_and_changes_nothing(self):
        self.add_lane()
        self.main_checkout.rmdir()

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 1)
        message = f"main checkout {self.main_checkout} is gone, so {self.worktree} cannot be judged; nothing changed"
        self.assertIn(message, result.stderr)
        self.assertEqual(self.recorded_events(), [])
        self.assertEqual(self.lane_names(), [NAME])

    def test_gone_main_checkout_and_gone_worktree_removes_the_entry(self):
        self.add_lane()
        self.main_checkout.rmdir()
        self.worktree.rmdir()

        result = self.run_script("--close", "--prune", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"main checkout {self.main_checkout} is gone; nothing to prune", result.stderr)
        self.assertIn(f"removed lane entry {NAME}", result.stdout)
        self.assertEqual(self.recorded_events(), [])
        self.assertEqual(self.lane_names(), [])

    def test_a_gone_folder_with_a_working_agent_refuses_and_changes_nothing(self):
        self.add_lane()
        self.worktree.rmdir()
        self.set_agents([agent("p1", self.worktree, "working")])

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn(f"lane {NAME} has a working agent in pane p1", result.stderr)
        self.assertEqual(self.lane_names(), [NAME])
        self.assertEqual(self.recorded_events(), [])

    def test_working_agent_refuses_and_changes_nothing(self):
        self.arrange_open_lane(status="working")

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn(f"lane {NAME} has a working agent in pane p1; wait for it to finish, then rerun", result.stderr)
        self.assertEqual(self.recorded_events(), [])
        self.assertEqual(self.lane_names(), [NAME])

    def test_failed_workspace_close_keeps_the_entry_and_prunes_nothing(self):
        self.arrange_open_lane()
        (self.state_dir / "close-fails").write_text("")

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn("wX", result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX"])
        self.assertEqual(self.lane_names(), [NAME])

    def test_agent_that_never_leaves_warns_and_the_removal_keeps_tree_and_entry(self):
        self.arrange_open_lane()
        (self.state_dir / "agents-stay").write_text("")
        (self.state_dir / "remove-keeps").write_text("")

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn(f"an agent still runs in {self.worktree}", result.stderr)
        self.assertIn(f"the lane entry is kept; rerun herdr-lane-resume --close {NAME}", result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX", self.remove_event()])
        self.assertTrue(self.worktree.is_dir())
        self.assertEqual(self.lane_names(), [NAME])

    def test_no_entry_exits_1_and_prunes_nothing(self):
        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn(f"no lane named {NAME}", result.stderr)
        self.assertEqual(self.recorded_events(), [])

    def test_gone_worktree_still_closes_its_workspace_removes_the_entry_and_runs_no_prune(self):
        self.add_lane()
        self.set_workspaces([workspace("wX", self.worktree)])
        self.worktree.rmdir()

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("already gone", result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX"])
        self.assertEqual(self.lane_names(), [])

    def test_a_failed_entry_removal_after_the_tree_went_exits_nonzero_and_keeps_the_entry(self):
        self.add_lane()
        lanes_stub = self.root / "lanes-remove-fails.py"
        lanes_stub.write_text(
            "import subprocess, sys\n"
            "if sys.argv[1] == 'remove':\n"
            "    sys.exit(1)\n"
            f"real = [sys.executable, {str(LANES_CLI)!r}, *sys.argv[1:]]\n"
            "sys.exit(subprocess.run(real).returncode)\n"
        )

        result = self.run_script("--close", NAME, extra_env={"HERDR_LANES_CLI": str(lanes_stub)})

        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("removed lane entry", result.stdout)
        self.assertEqual(self.lane_names(), [NAME])
        self.assertFalse(self.worktree.exists())
        self.assertEqual(self.recorded_events(), [self.remove_event()])

    def test_gone_worktree_is_closed_through_a_dot_dot_path(self):
        self.add_lane()
        self.worktree.rmdir()

        result = self.run_script("--close", f"../{NAME}", cwd=self.main_checkout)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("no lane file entry", result.stderr)
        self.assertEqual(self.lane_names(), [])

    def test_the_script_finds_its_library_when_run_through_a_stow_symlink(self):
        finished = run_through_stow_symlink(HERDR_LANE_RESUME, self.root / "symlink-run")

        self.assertEqual(finished.returncode, 1)
        self.assertTrue(finished.stderr.startswith("Reopen a dead lane from its lane file"), finished.stderr)
        self.assertNotIn("toolkit-tools.bash", finished.stderr)


GIT_ENV = {
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
}


class RealRepoCase(HerdrLaneResumeTest):
    """A real bare origin, a main checkout on master and a linked worktree on `fork`, one commit ahead.

    The prune stub hands --check and --remove to the real prune script.
    """

    def setUp(self):
        super().setUp()
        self.write_state_file("real-prune", "")
        shutil.rmtree(self.main_checkout)
        shutil.rmtree(self.worktree)
        self.fake_workspaces = []

        origin = self.root / "origin.git"
        self.git(self.root, "init", "--bare", "-b", "master", str(origin))
        self.git(self.root, "init", "-b", "master", str(self.main_checkout))
        (self.main_checkout / "README").write_text("start\n")
        self.git(self.main_checkout, "add", "README")
        self.git(self.main_checkout, "commit", "-m", "start")
        self.git(self.main_checkout, "remote", "add", "origin", str(origin))
        self.git(self.main_checkout, "push", "-u", "origin", "master")
        self.git(self.main_checkout, "remote", "set-head", "origin", "master")

        self.git(self.main_checkout, "worktree", "add", str(self.worktree), "-b", "fork")
        (self.worktree / "feature").write_text("work\n")
        self.git(self.worktree, "add", "feature")
        self.git(self.worktree, "commit", "-m", "feature")

    def env(self, tuios=False):
        env = super().env(tuios)
        env.update(GIT_ENV)
        return env

    def git(self, folder, *args):
        return subprocess.run(
            ["git", "-C", str(folder), *args], env=self.env(), capture_output=True, text=True, check=True
        )

    def merge_fork(self):
        self.git(self.main_checkout, "merge", "--ff-only", "fork")
        self.git(self.main_checkout, "push", "origin", "master")

    def workspace_on(self, path, workspace_id="wX", linked=True):
        self.fake_workspaces.append(
            {
                "workspace_id": workspace_id,
                "label": pathlib.Path(path).name,
                "worktree": {"checkout_path": str(path), "is_linked_worktree": linked},
            }
        )
        self.set_workspaces(self.fake_workspaces)

    def assert_refused_changing_nothing(self, result, message):
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(message, result.stderr)
        message_lines = [line for line in result.stderr.splitlines() if message in line]
        self.assertTrue(message_lines[0].startswith("herdr-lane-resume: "), message_lines[0])
        self.assertEqual(self.recorded_events(), [])
        self.assertTrue(self.worktree.is_dir())
        self.git(self.main_checkout, "rev-parse", "--verify", "fork")
        registered = self.git(self.main_checkout, "worktree", "list", "--porcelain").stdout
        self.assertIn(f"worktree {self.worktree}", registered)

    def add_pushed_fork(self, name):
        """A linked worktree on a new branch `name` with one commit pushed to origin, and a workspace on it."""
        tree = self.root / name
        self.git(self.main_checkout, "worktree", "add", str(tree), "-b", name)
        (tree / name).write_text("work\n")
        self.git(tree, "add", name)
        self.git(tree, "commit", "-m", name)
        self.git(tree, "push", "origin", name)
        self.workspace_on(tree, f"w-{name}")
        return tree


class EntrylessCloseTest(RealRepoCase):
    def test_entryless_close_by_name_closes_the_merged_workspace_and_removes_the_tree(self):
        self.merge_fork()
        self.workspace_on(self.worktree)

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX"])
        self.assertFalse(self.worktree.exists())

    def test_close_removes_a_lane_merged_into_a_linked_integration_worktree_with_its_plan_files(self):
        integration = self.root / "integration"
        self.git(self.main_checkout, "worktree", "add", str(integration), "-b", "integration")
        self.git(integration, "merge", "--no-ff", "--no-edit", "fork")
        self.git(integration, "push", "origin", "integration")
        plan_folder = self.worktree / "docs" / "plans" / "fork"
        plan_folder.mkdir(parents=True)
        (plan_folder / "00-ticket.md").write_text("ticket\n")
        base_commit = self.git(self.main_checkout, "rev-parse", "master").stdout.strip()
        self.lanes(
            "add",
            "--name",
            NAME,
            "--worktree",
            str(self.worktree),
            "--main-checkout",
            str(self.main_checkout),
            "--branch",
            "fork",
            "--base-commit",
            base_commit,
            "--base-branch",
            "integration",
            stdin=BRIEF,
        )
        self.workspace_on(self.worktree)

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.worktree.exists(), result.stdout)
        branches = self.git(self.main_checkout, "for-each-ref", "--format=%(refname:short)", "refs/heads").stdout
        self.assertNotIn("fork", branches.split())
        self.assertTrue(integration.is_dir())

    def test_entryless_close_by_path_closes_the_merged_workspace_and_removes_the_tree(self):
        self.merge_fork()
        self.workspace_on(self.worktree)

        result = self.run_script("--close", str(self.worktree))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX"])
        self.assertFalse(self.worktree.exists())

    def test_entryless_close_of_an_unmerged_branch_refuses_before_closing(self):
        self.workspace_on(self.worktree)

        result = self.run_script("--close", NAME)

        self.assert_refused_changing_nothing(result, "(not pushed): 1 commits not on any branch of origin")

    def test_entryless_close_of_a_squash_merged_branch_refuses_before_closing(self):
        self.git(self.main_checkout, "merge", "--squash", "fork")
        self.git(self.main_checkout, "commit", "-m", "squash")
        self.git(self.main_checkout, "push", "origin", "master")
        self.workspace_on(self.worktree)

        result = self.run_script("--close", NAME)

        self.assert_refused_changing_nothing(result, "(not pushed): 1 commits not on any branch of origin")

    def test_entryless_close_of_a_merged_branch_with_a_stash_refuses_before_closing(self):
        self.merge_fork()
        self.workspace_on(self.worktree)
        (self.worktree / "scratch").write_text("stashed\n")
        self.git(self.worktree, "stash", "push", "--include-untracked")

        result = self.run_script("--close", NAME)

        self.assert_refused_changing_nothing(result, "a stash entry was made on branch fork")

    def test_entryless_close_refuses_a_caller_inside_the_worktree(self):
        self.merge_fork()
        self.workspace_on(self.worktree)

        result = self.run_script("--close", NAME, cwd=self.worktree)

        self.assert_refused_changing_nothing(result, "is inside")

    def test_entryless_close_refuses_a_working_agent(self):
        self.merge_fork()
        self.workspace_on(self.worktree)
        self.set_agents([agent("p1", self.worktree, "working")])

        result = self.run_script("--close", NAME)

        self.assert_refused_changing_nothing(result, "has a working agent in pane p1")

    def test_entryless_close_refuses_an_agent_that_starts_working_during_the_check(self):
        self.merge_fork()
        self.workspace_on(self.worktree)
        (self.state_dir / "real-prune").unlink()
        working = {"result": {"agents": [agent("p1", self.worktree, "working")]}}
        self.write_state_file("check-sets-agents", json.dumps(working))

        result = self.run_script("--close", NAME)

        self.assert_refused_changing_nothing(result, "has a working agent in pane p1")

    def test_entryless_close_closes_a_workspace_opened_during_the_check(self):
        self.merge_fork()
        self.workspace_on(self.worktree, "wX")
        (self.state_dir / "real-prune").unlink()
        workspaces = [workspace("wX", self.worktree), workspace("wY", self.worktree)]
        self.write_state_file("check-sets-workspaces", json.dumps({"result": {"workspaces": workspaces}}))

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded_events()[:2], ["herdr workspace close wX", "herdr workspace close wY"])

    def test_entryless_close_with_a_failed_removal_names_the_rerun_and_prunes_nothing(self):
        self.merge_fork()
        self.workspace_on(self.worktree)
        (self.state_dir / "real-prune").unlink()
        (self.state_dir / "remove-keeps").write_text("")

        result = self.run_script("--close", "--prune", NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn(
            f"the workspaces are closed; rerun herdr-worktree-prune --remove {self.worktree} in {self.main_checkout}",
            result.stderr,
        )
        self.assertTrue(self.worktree.is_dir())
        self.assertFalse(any("--apply" in event for event in self.recorded_events()))

    def test_entryless_close_refuses_the_main_checkout(self):
        self.merge_fork()
        self.workspace_on(self.main_checkout, linked=False)
        cases = [
            ("by name", self.main_checkout.name, "is the main checkout"),
            ("by path", str(self.main_checkout), "is not a linked worktree"),
        ]
        for label, target, message in cases:
            with self.subTest(label):
                result = self.run_script("--close", target)

                self.assert_refused_changing_nothing(result, message)

    def test_entryless_close_refuses_a_worktree_of_a_separate_git_dir_repo(self):
        separate = self.root / "separate"
        self.git(
            self.root, "init", "-b", "master", "--separate-git-dir", str(self.root / "separate.git"), str(separate)
        )
        (separate / "README").write_text("start\n")
        self.git(separate, "add", "README")
        self.git(separate, "commit", "-m", "start")
        separate_worktree = self.root / "separate-linked"
        self.git(separate, "worktree", "add", str(separate_worktree), "-b", "other")
        self.workspace_on(separate_worktree)

        result = self.run_script("--close", str(separate_worktree))

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("is bare, missing or not a work tree", result.stderr)
        self.assertEqual(self.recorded_events(), [])
        self.assertTrue(separate_worktree.is_dir())

    def test_entryless_close_with_two_matching_workspaces_lists_both(self):
        self.merge_fork()
        other = self.root / "elsewhere" / NAME
        self.workspace_on(self.worktree, "wA")
        self.workspace_on(other, "wB")

        result = self.run_script("--close", NAME)

        self.assert_refused_changing_nothing(result, str(self.worktree))
        self.assertIn(str(other), result.stderr)

    def test_entryless_close_by_name_under_tuios_refuses(self):
        self.merge_fork()
        self.workspace_on(self.worktree)

        result = self.run_script("--close", NAME, tuios=True)

        self.assert_refused_changing_nothing(result, "under tuios a name cannot be matched")
        self.assertIn("known lanes: none", result.stderr)

    def test_entryless_close_by_name_under_tuios_lists_the_known_lanes(self):
        self.merge_fork()
        self.workspace_on(self.worktree)
        self.lanes(
            "add",
            "--name",
            "other-lane",
            "--worktree",
            str(self.root / "other-lane"),
            "--main-checkout",
            str(self.main_checkout),
            "--branch",
            "other",
            stdin=BRIEF,
        )

        result = self.run_script("--close", NAME, tuios=True)

        self.assert_refused_changing_nothing(result, "under tuios a name cannot be matched")
        self.assertIn("known lanes:", result.stderr)
        self.assertIn("other-lane", result.stderr)

    def test_entryless_close_of_a_worktree_of_a_bare_repo_succeeds(self):
        project = self.root / "proj"
        bare = project / ".bare"
        project.mkdir()
        self.git(self.root, "clone", "--bare", str(self.root / "origin.git"), str(bare))
        self.git(bare, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
        self.git(bare, "fetch", "origin")
        self.git(bare, "remote", "set-head", "origin", "--auto")
        (project / ".git").write_text("gitdir: ./.bare\n")
        bare_worktree = project / "fork2"
        self.git(bare, "worktree", "add", str(bare_worktree), "-b", "fork2")
        self.workspace_on(bare_worktree)

        result = self.run_script("--close", str(bare_worktree))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(bare_worktree.exists())

    def test_entryless_failed_workspace_close_prunes_nothing(self):
        self.merge_fork()
        self.workspace_on(self.worktree)
        (self.state_dir / "close-fails").write_text("")

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 1)
        self.assertIn("could not close workspace wX; nothing was removed", result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX"])

    def test_entryless_close_of_a_merged_lane_with_an_uncommitted_file_refuses_before_closing(self):
        self.merge_fork()
        self.workspace_on(self.worktree)
        (self.worktree / "scratch").write_text("not committed\n")

        result = self.run_script("--close", NAME)

        self.assert_refused_changing_nothing(result, "uncommitted changes: 1 staged, modified or untracked entries")

    def test_entryless_prune_exit_code_is_the_script_exit_code(self):
        self.merge_fork()
        self.workspace_on(self.worktree)
        (self.state_dir / "prune-fails").write_text("")

        result = self.run_script("--close", "--prune", NAME)

        self.assertEqual(result.returncode, 3)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX", self.prune_event([])])

    def test_entryless_close_ignores_an_idle_claude_and_a_working_other_agent(self):
        cases = [
            ("idle-claude", "idle", "claude"),
            ("working-other-agent", "working", "other"),
        ]
        for label, status, kind in cases:
            with self.subTest(label):
                tree = self.add_pushed_fork(label)
                self.set_agents([agent("p1", tree, status, kind=kind)])

                result = self.run_script("--close", label)

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse(tree.exists())

    def test_entryless_close_by_path_with_no_workspace_refuses(self):
        self.merge_fork()

        result = self.run_script("--close", str(self.worktree))

        self.assert_refused_changing_nothing(result, f"no herdr workspace is open on {self.worktree}")
        self.assertIn(f"herdr-worktree-prune --remove {self.worktree} in {self.main_checkout}", result.stderr)

    def test_entryless_close_with_a_failed_poll_after_the_close_does_not_name_an_entry(self):
        self.merge_fork()
        self.workspace_on(self.worktree)
        (self.state_dir / "agent-list-fails-after-close").write_text("")

        result = self.run_script("--close", str(self.worktree))

        self.assertEqual(result.returncode, 1)
        self.assertIn("the workspaces are already closed and nothing was removed", result.stderr)
        self.assertNotIn("lane entry", result.stderr)

    def test_entryless_close_of_a_detached_head_refuses(self):
        self.merge_fork()
        self.git(self.worktree, "checkout", "--detach")
        self.workspace_on(self.worktree)

        result = self.run_script("--close", str(self.worktree))

        self.assert_refused_changing_nothing(result, "detached HEAD (also a rebase or bisect in progress)")

    def test_two_workspaces_on_one_linked_worktree_count_as_one_match_by_name(self):
        self.merge_fork()
        self.workspace_on(self.worktree, "wA")
        self.workspace_on(self.worktree, "wB")

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wA", "herdr workspace close wB"])
        self.assertFalse(self.worktree.exists())

    def test_one_linked_match_and_one_plain_match_close_only_the_linked_workspace(self):
        self.merge_fork()
        self.workspace_on(self.worktree, "wA")
        self.workspace_on(self.root / "elsewhere" / NAME, "wB", linked=False)

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wA"])

    def test_a_stale_origin_ref_is_fetched_before_the_merge_check(self):
        # Pushing to the URL, not the remote name, leaves the main checkout's origin/master stale.
        self.git(self.worktree, "push", str(self.root / "origin.git"), "fork:master")
        self.workspace_on(self.worktree)

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX"])

    def test_prune_check_refusals_change_nothing(self):
        self.merge_fork()
        self.workspace_on(self.worktree)
        # Main checkout leaves master so the worktree can switch onto the default branch.
        self.git(self.main_checkout, "checkout", "-b", "other")
        self.git(self.worktree, "checkout", "master")
        on_default = self.run_script("--close", str(self.worktree))
        self.assert_refused_changing_nothing(on_default, "checked out on the default branch master")

        self.git(self.worktree, "checkout", "fork")
        self.git(self.main_checkout, "remote", "set-url", "origin", str(self.root / "gone.git"))
        fetch_fails = self.run_script("--close", str(self.worktree))
        self.assert_refused_changing_nothing(fetch_fails, "herdr-worktree-prune --check")
        self.assertIn("git fetch origin master failed", fetch_fails.stderr)

        self.git(self.main_checkout, "remote", "set-head", "origin", "--delete")
        no_head = self.run_script("--close", str(self.worktree))
        self.assert_refused_changing_nothing(no_head, "herdr-worktree-prune --check")
        self.assertIn("origin/HEAD is not set", no_head.stderr)

    def test_a_merge_check_that_cannot_run_refuses_and_changes_nothing(self):
        self.workspace_on(self.worktree)
        # An ls-remote that exits 128 says nothing about whether the branch is on origin.
        real_git = shutil.which("git")
        write_stub(self.bin_dir / "git", f'[ "$3" = ls-remote ] && exit 128\nexec {real_git} "$@"')

        result = self.run_script("--close", str(self.worktree))

        self.assert_refused_changing_nothing(result, "(cannot check): cannot tell whether the branch is on origin")

    def test_a_path_that_is_not_a_folder_refuses(self):
        result = self.run_script("--close", str(self.root / "missing" / "x"))

        self.assert_refused_changing_nothing(result, "no lane file entry and no folder at")

    def test_a_relative_path_that_is_gone_is_named_by_its_absolute_path(self):
        result = self.run_script("--close", "missing/x", cwd=self.root)

        self.assert_refused_changing_nothing(result, f"no lane file entry and no folder at {self.root}/missing/x")

    def test_a_subfolder_of_a_lane_worktree_is_refused_as_not_the_top(self):
        self.add_lane()
        subdir = self.worktree / "subdir"
        subdir.mkdir()
        self.workspace_on(self.worktree)

        result = self.run_script("--close", str(subdir))

        self.assert_refused_changing_nothing(result, f"{subdir} is not the top of a linked worktree")
        self.assertEqual(self.lane_names(), [NAME])

    def test_close_by_path_with_an_entry_uses_the_entry(self):
        # `fork` is pushed but unmerged: only the entry path (--lane) waives its own entry.
        self.add_lane()
        self.git(self.worktree, "push", "origin", "fork")
        self.workspace_on(self.worktree)

        result = self.run_script("--close", str(self.worktree))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX"])
        self.assertFalse(self.worktree.exists())
        self.assertEqual(self.lane_names(), [])


class CloseRemovalTest(RealRepoCase):
    """`--close <name>` of a lane entry, through the real prune, on a real bare origin."""

    def setUp(self):
        super().setUp()
        self.add_lane()
        self.workspace_on(self.worktree)

    def push_fork(self):
        self.git(self.worktree, "push", "origin", "fork")

    def assert_kept(self, result, message):
        self.assert_refused_changing_nothing(result, message)
        self.assertEqual(self.lane_names(), [NAME])

    def hold_the_tree(self, seconds):
        holder = subprocess.Popen(["sleep", str(seconds)], cwd=self.worktree)
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        return holder

    def test_close_removes_a_dropped_pushed_lane_and_prints_path_branch_and_entry(self):
        self.push_fork()

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"removed {self.worktree}", result.stdout)
        self.assertIn("[fork]", result.stdout)
        self.assertIn("branch fork kept (not merged)", result.stdout)
        self.assertIn(f"removed lane entry {NAME}", result.stdout)
        self.assertFalse(self.worktree.exists())
        self.git(self.main_checkout, "rev-parse", "--verify", "fork")
        self.assertEqual(self.lane_names(), [])

    def test_close_removes_a_lane_merged_into_an_integration_branch(self):
        integration = self.root / "integration"
        self.git(self.main_checkout, "worktree", "add", str(integration), "-b", "integration")
        self.git(integration, "merge", "--no-ff", "--no-edit", "fork")
        self.git(integration, "push", "origin", "integration")

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.worktree.exists())
        self.assertTrue(integration.is_dir())
        self.assertEqual(self.lane_names(), [])

    def test_a_dirty_lane_is_kept_and_nothing_changes(self):
        self.push_fork()
        (self.worktree / "scratch").write_text("not committed\n")

        result = self.run_script("--close", NAME)

        self.assert_kept(result, "uncommitted changes")

    def test_an_unpushed_lane_is_kept_and_nothing_changes(self):
        result = self.run_script("--close", NAME)

        self.assert_kept(result, "(not pushed)")

    def test_a_lane_merged_only_into_a_local_integration_branch_is_kept_as_not_pushed(self):
        integration = self.root / "integration"
        self.git(self.main_checkout, "worktree", "add", str(integration), "-b", "integration")
        self.git(integration, "merge", "--no-ff", "--no-edit", "fork")

        result = self.run_script("--close", NAME)

        self.assert_kept(result, "(not pushed)")

    def test_a_detached_lane_is_kept_and_nothing_changes(self):
        self.push_fork()
        self.git(self.worktree, "checkout", "-q", "--detach")

        result = self.run_script("--close", NAME)

        self.assert_kept(result, "detached HEAD")

    def test_a_lane_with_a_dirty_submodule_is_kept_and_nothing_changes(self):
        add_submodule(self.git, self.worktree, self.root / "sub")
        self.push_fork()
        (self.worktree / "subm" / "dirty.txt").write_text("uncommitted\n")

        result = self.run_script("--close", NAME)

        self.assert_kept(result, "dirty submodule")

    def test_a_lane_with_an_ignored_nested_repository_is_kept_and_nothing_changes(self):
        (self.worktree / ".gitignore").write_text("vendor/\n")
        self.git(self.worktree, "add", ".gitignore")
        self.git(self.worktree, "commit", "-m", "ignore vendor")
        self.push_fork()
        self.git(self.root, "init", "-q", str(self.worktree / "vendor"))

        result = self.run_script("--close", NAME)

        self.assert_kept(result, "holds an ignored nested repository")

    def test_a_lane_with_an_untracked_nested_repository_is_kept_and_nothing_changes(self):
        self.push_fork()
        self.git(self.root, "init", "-q", str(self.worktree / "nested"))

        result = self.run_script("--close", NAME)

        self.assert_kept(result, "uncommitted changes")

    def test_a_lane_whose_remote_branch_was_deleted_is_kept(self):
        self.push_fork()
        self.git(self.main_checkout, "push", "origin", "--delete", "fork")
        self.git(self.main_checkout, "fetch", "--prune", "origin")

        result = self.run_script("--close", NAME)

        self.assert_kept(result, "(not pushed)")

    def test_another_merged_lane_is_left_alone(self):
        self.push_fork()
        other = self.add_pushed_fork("other")
        self.git(self.main_checkout, "merge", "--ff-only", "other")
        self.git(self.main_checkout, "push", "origin", "master")

        result = self.run_script("--close", NAME)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.worktree.exists())
        self.assertTrue(other.is_dir())
        self.assertEqual(self.recorded_events(), ["herdr workspace close wX"])
        self.git(self.main_checkout, "rev-parse", "--verify", "other")

    def test_prune_flag_also_removes_the_other_merged_lane(self):
        self.push_fork()
        other = self.add_pushed_fork("other")
        self.git(self.main_checkout, "merge", "--ff-only", "other")
        self.git(self.main_checkout, "push", "origin", "master")
        write_stub(self.bin_dir / "herdr-worktree-prune", 'exec "$REAL_PRUNE" "$@"')

        result = self.run_script("--close", "--prune", NAME)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.worktree.exists())
        self.assertFalse(other.exists())

    def test_a_caller_inside_the_worktree_is_refused(self):
        self.push_fork()

        result = self.run_script("--close", NAME, cwd=self.worktree)

        self.assert_kept(result, "is inside")

    def test_a_caller_below_the_worktree_is_refused_and_one_in_a_sibling_with_its_name_as_prefix_is_not(self):
        self.push_fork()
        (self.worktree / "deep").mkdir()
        sibling = self.root / f"{NAME}-2"
        sibling.mkdir()

        below = self.run_script("--close", NAME, cwd=self.worktree / "deep")
        self.assert_kept(below, "is inside")
        beside = self.run_script("--close", NAME, cwd=sibling)

        self.assertEqual(beside.returncode, 0, beside.stderr)
        self.assertFalse(self.worktree.exists())

    def test_a_pane_process_that_exits_after_the_close_does_not_keep_the_tree(self):
        self.push_fork()
        self.hold_the_tree(2)

        result = self.run_script("--close", NAME, extra_env={"HERDR_LANE_CLOSE_WAIT": "10"})

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.worktree.exists())

    def test_a_process_that_stays_keeps_tree_and_entry_exits_1_and_a_rerun_closes(self):
        self.push_fork()
        holder = self.hold_the_tree(60)

        kept = self.run_script("--close", NAME, extra_env={"HERDR_LANE_CLOSE_WAIT": "1"})

        self.assertEqual(kept.returncode, 1)
        self.assertIn("has its working directory inside", kept.stderr)
        self.assertIn(f"rerun herdr-lane-resume --close {NAME}", kept.stderr)
        self.assertTrue(self.worktree.is_dir())
        self.assertEqual(self.lane_names(), [NAME])

        holder.kill()
        holder.wait()
        rerun = self.run_script("--close", NAME)
        self.assertEqual(rerun.returncode, 0, rerun.stderr)
        self.assertFalse(self.worktree.exists())

    def test_a_second_lane_entry_on_the_path_refuses_before_any_workspace_closes(self):
        self.push_fork()
        self.lanes(
            "add",
            "--name",
            "twin",
            "--worktree",
            str(self.worktree),
            "--main-checkout",
            str(self.main_checkout),
            "--branch",
            "fork",
            stdin=BRIEF,
        )

        result = self.run_script("--close", NAME)

        self.assert_refused_changing_nothing(
            result, "lane twin also names this worktree; remove its entry (lanes.py remove twin) first"
        )
        self.assertEqual(sorted(self.lane_names()), [NAME, "twin"])

    def test_a_stashed_or_locked_lane_refuses_with_its_reason(self):
        self.push_fork()
        (self.worktree / "scratch").write_text("stashed\n")
        self.git(self.worktree, "stash", "push", "--include-untracked")
        stashed = self.run_script("--close", NAME)
        self.assert_kept(stashed, "a stash entry")

        self.git(self.worktree, "stash", "drop")
        self.git(self.main_checkout, "worktree", "lock", str(self.worktree))
        locked = self.run_script("--close", NAME)
        self.assert_kept(locked, "locked")

    def test_prune_after_the_name_or_twice_is_a_usage_error(self):
        self.push_fork()
        for label, args in [("after the name", [NAME, "--prune"]), ("twice", ["--prune", "--prune", NAME])]:
            with self.subTest(label):
                result = self.run_script("--close", *args)

                self.assert_kept(result, "usage: herdr-lane-resume --close [--prune]")

    def test_a_label_only_workspace_under_plain_herdr_refuses_and_closes_nothing(self):
        self.push_fork()
        self.set_workspaces([*self.fake_workspaces, {"workspace_id": "wLabel", "label": NAME}])

        result = self.run_script("--close", NAME)

        self.assert_kept(result, "carries this folder's name")

    def test_a_caller_in_a_removed_directory_still_closes(self):
        self.push_fork()
        gone = self.root / "gone"
        gone.mkdir()

        result = subprocess.run(
            [
                "bash",
                "-c",
                'cd "$1" && rmdir "$1" && exec bash "$2" --close "$3"',
                "bash",
                str(gone),
                str(self.script),
                NAME,
            ],
            env=self.env(),
            capture_output=True,
            text=True,
            timeout=60,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.worktree.exists())
        script_errors = [
            line for line in result.stderr.splitlines() if re.search(r"herdr-lane-resume: line [0-9]", line)
        ]
        self.assertEqual(script_errors, [])


if __name__ == "__main__":
    unittest.main()

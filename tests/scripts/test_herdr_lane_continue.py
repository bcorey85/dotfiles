"""Runs herdr-lane-continue against a stub herdr-api, its own home, state and config folders, and synthetic
transcripts."""
import json
import os
import pathlib
import subprocess
import tempfile
import unittest

from stubs import write_stub

BIN_DIR = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin"
HERDR_LANE_CONTINUE = pathlib.Path(os.environ.get("HERDR_LANE_CONTINUE", BIN_DIR / "herdr-lane-continue"))

STUB_HERDR_API = """if [ -e "$STATE_DIR/agent-list-fails" ]; then exit 1; fi
cat "$STATE_DIR/agents.json"
"""


def user_line(text):
    return json.dumps({"type": "user", "uuid": "u1", "message": {"role": "user", "content": text}})


def assistant_line(text, stop="end_turn"):
    return json.dumps({"type": "assistant", "uuid": "a1", "message": {
        "role": "assistant", "stop_reason": stop, "content": [{"type": "text", "text": text}]}})


class HerdrLaneContinueTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(os.path.realpath(scratch.name))
        self.home = self.root / "home"
        self.state = self.root / "state"
        self.config = self.root / "config"
        self.stub_dir = self.root / "stubs"
        for folder in (self.home, self.state / "herdr-lanes", self.config / "projects" / "p", self.stub_dir):
            folder.mkdir(parents=True)
        write_stub(self.stub_dir / "herdr-api", STUB_HERDR_API)
        self.agents = []
        self.env = {**os.environ, "HOME": str(self.home), "XDG_STATE_HOME": str(self.state),
                    "CLAUDE_CONFIG_DIR": str(self.config), "STATE_DIR": str(self.root),
                    "PATH": f"{self.stub_dir}:{os.environ['PATH']}"}

    def add_lane(self, name, session_id=""):
        worktree = self.root / name
        worktree.mkdir()
        lane = {"name": name, "worktree": str(worktree), "main_checkout": str(self.root), "branch": name,
                "brief": "work", "session_id": session_id, "reports_to": "",
                "started_at": "2026-11-29T08:00:00-06:00"}
        (self.state / "herdr-lanes" / f"{name}.json").write_text(json.dumps(lane))
        return worktree

    def add_agent(self, cwd, session_id, status="idle", turn=None):
        """A claude pane in `cwd` running `session_id`, whose transcript holds the `turn` lines."""
        agent = {"agent": "claude", "pane_id": f"p{len(self.agents)}", "cwd": str(cwd), "agent_status": status,
                 "agent_session": {"value": session_id}}
        self.agents.append(agent)
        (self.root / "agents.json").write_text(json.dumps({"result": {"agents": self.agents}}))
        if turn is not None:
            (self.config / "projects" / "p" / f"{session_id}.jsonl").write_text("\n".join(turn) + "\n")

    def run_command(self, *args):
        if not (self.root / "agents.json").exists():
            (self.root / "agents.json").write_text(json.dumps({"result": {"agents": []}}))
        return subprocess.run([str(HERDR_LANE_CONTINUE), *args], capture_output=True, text=True, env=self.env,
                              timeout=60)

    def listing(self):
        done = self.run_command()
        self.assertEqual(0, done.returncode, done.stderr)
        return dict(line.split(": ", 1) for line in done.stdout.splitlines())

    def test_it_lists_a_cut_off_and_a_finished_lane(self):
        cut = self.add_lane("cut", "s-cut")
        done = self.add_lane("done", "s-done")
        self.add_agent(cut, "s-cut", turn=[user_line("go"), assistant_line("Working", stop="tool_use")])
        self.add_agent(done, "s-done", turn=[user_line("go"), assistant_line("All done.")])

        self.assertEqual({"cut": "cut off", "done": "finished"}, self.listing())

    def test_lanes_are_printed_in_name_order(self):
        zeta = self.add_lane("zeta", "s-zeta")
        alpha = self.add_lane("alpha", "s-alpha")
        self.add_agent(zeta, "s-zeta", turn=[user_line("go"), assistant_line("Done.")])
        self.add_agent(alpha, "s-alpha", turn=[user_line("go"), assistant_line("Done.")])

        done = self.run_command()

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual(["alpha: finished", "zeta: finished"], done.stdout.splitlines())

    def test_a_done_pane_reads_its_transcript(self):
        worktree = self.add_lane("lane", "s-own")
        self.add_agent(worktree, "s-own", status="done", turn=[user_line("go"), assistant_line("Done.")])

        self.assertEqual({"lane": "finished"}, self.listing())

    def test_a_working_lane_is_listed_by_its_status(self):
        worktree = self.add_lane("busy", "s-busy")
        self.add_agent(worktree, "s-busy", status="working", turn=[user_line("go")])

        self.assertEqual({"busy": "working"}, self.listing())

    def test_the_session_id_match_wins_over_another_agent_in_the_worktree(self):
        worktree = self.add_lane("lane", "s-own")
        self.add_agent(worktree, "s-other", turn=[user_line("go"), assistant_line("Done.")])
        self.add_agent(worktree, "s-own", turn=[user_line("go"), assistant_line("Working", stop="tool_use")])

        self.assertEqual({"lane": "cut off"}, self.listing())

    def test_a_recorded_session_that_is_not_running_is_not_judged_beside_a_bystander(self):
        worktree = self.add_lane("lane", "s-own")
        self.add_agent(worktree, "s-bystander", turn=[user_line("go"), assistant_line("Done.")])

        self.assertEqual({"lane": "not judged (its session is not running)"}, self.listing())

    def test_an_empty_session_id_takes_the_single_agent_in_the_worktree(self):
        worktree = self.add_lane("lane")
        self.add_agent(worktree, "s-1", turn=[user_line("go"), assistant_line("Done.")])

        self.assertEqual({"lane": "finished"}, self.listing())

    def test_an_empty_session_id_with_two_agents_is_not_judged(self):
        worktree = self.add_lane("lane")
        self.add_agent(worktree, "s-1")
        self.add_agent(worktree, "s-2")

        self.assertEqual({"lane": "not judged (several sessions in the worktree)"}, self.listing())

    def test_a_lane_with_no_agent_is_not_judged(self):
        self.add_lane("lane")

        self.assertEqual({"lane": "not judged (no session)"}, self.listing())

    def test_two_panes_on_one_session_are_not_judged(self):
        worktree = self.add_lane("lane", "s-own")
        self.add_agent(worktree, "s-own")
        self.add_agent(worktree, "s-own")

        self.assertEqual({"lane": "not judged (several panes run its session)"}, self.listing())

    def test_an_idle_pane_with_no_transcript_file_is_not_judged(self):
        worktree = self.add_lane("lane", "s-own")
        self.add_agent(worktree, "s-own", turn=None)

        self.assertEqual({"lane": "not judged"}, self.listing())

    def test_a_blocked_pane_is_listed_by_its_status_and_a_status_less_pane_as_unknown(self):
        blocked = self.add_lane("blocked", "s-blocked")
        plain = self.add_lane("plain", "s-plain")
        self.add_agent(blocked, "s-blocked", status="blocked")
        self.add_agent(plain, "s-plain", status=None)

        self.assertEqual({"blocked": "blocked", "plain": "unknown"}, self.listing())

    def test_help_prints_usage_and_exits_0(self):
        for flag in ("-h", "--help"):
            with self.subTest(flag):
                done = self.run_command(flag)

                self.assertEqual(0, done.returncode, done.stderr)
                self.assertIn("Usage: herdr-lane-continue", done.stdout)

    def test_an_unknown_argument_exits_2(self):
        done = self.run_command("--now")

        self.assertEqual(2, done.returncode)
        self.assertIn("unknown argument", done.stderr)

    def test_a_failed_agent_list_or_a_bad_lane_file_exits_2(self):
        self.add_lane("lane")
        (self.root / "agent-list-fails").write_text("")
        failed_list = self.run_command()
        (self.root / "agent-list-fails").unlink()
        (self.state / "herdr-lanes" / "bad.json").write_text("{not json")
        bad_file = self.run_command()

        self.assertEqual((2, 2), (failed_list.returncode, bad_file.returncode))
        self.assertIn("herdr-api agent list", failed_list.stderr)
        self.assertIn("bad.json", bad_file.stderr)


if __name__ == "__main__":
    unittest.main()

"""Runs herdr-lane-continue against a stub herdr-api, its own home, state and config folders, and synthetic
transcripts."""

import fcntl
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

import toolkit_paths
from stubs import write_stub

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import cut_off_turn

BIN_DIR = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin"
HERDR_LANE_CONTINUE = pathlib.Path(os.environ.get("HERDR_LANE_CONTINUE", BIN_DIR / "herdr-lane-continue"))

# `herdr-api agent <verb> ...`: the second word picks the answer. The second list call can fail or answer from
# agents-second.json; a prompt can fail for one pane, or wait for the release file.
STUB_HERDR_API = """case "$2" in
list)
  echo x >> "$STATE_DIR/list-calls"
  calls=$(wc -l < "$STATE_DIR/list-calls")
  if [ -e "$STATE_DIR/agent-list-fails" ]; then exit 1; fi
  if [ "$calls" -ge 2 ] && [ -e "$STATE_DIR/relist-fails" ]; then exit 1; fi
  if [ "$calls" -ge 2 ] && [ -e "$STATE_DIR/agents-second.json" ]; then cat "$STATE_DIR/agents-second.json"; exit 0; fi
  if [ "$calls" -ge 2 ] && [ -e "$STATE_DIR/transcript-second" ]; then
    cp "$STATE_DIR/transcript-second" "$(cat "$STATE_DIR/transcript-target")"
  fi
  cat "$STATE_DIR/agents.json" ;;
read)
  if [ -e "$STATE_DIR/read-fails" ]; then exit 1; fi
  if [ -e "$STATE_DIR/screen-$3" ]; then cat "$STATE_DIR/screen-$3"; else echo '> '; fi ;;
prompt)
  if [ -e "$STATE_DIR/prompt-fails-$3" ]; then exit 1; fi
  if [ -e "$STATE_DIR/hold-prompt" ]; then
    while [ ! -e "$STATE_DIR/release" ]; do sleep 0.05; done
  fi
  printf '%s\\t%s\\n' "$3" "$4" >> "$STATE_DIR/prompts.log" ;;
esac
"""
GIT_WORDS = ("git", "commit", "amend", "push", "merge")
YES_WORDS = ("yes", "yep", "ok", "okay", "sure", "agreed", "accepted", "approved", "proceed", "go ahead")


def user_line(text):
    return json.dumps({"type": "user", "uuid": "u1", "message": {"role": "user", "content": text}})


def assistant_line(text, stop="end_turn", uuid="a1"):
    return json.dumps(
        {
            "type": "assistant",
            "uuid": uuid,
            "message": {"role": "assistant", "stop_reason": stop, "content": [{"type": "text", "text": text}]},
        }
    )


CUT_OFF_TURN = [user_line("go"), assistant_line("Working", stop="tool_use")]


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
        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "XDG_STATE_HOME": str(self.state),
            "CLAUDE_CONFIG_DIR": str(self.config),
            "STATE_DIR": str(self.root),
            "PATH": f"{self.stub_dir}:{os.environ['PATH']}",
        }
        self.env.pop("TUIOS_SOCKET", None)

    def add_lane(self, name, session_id=""):
        worktree = self.root / name
        worktree.mkdir()
        lane = {
            "name": name,
            "worktree": str(worktree),
            "main_checkout": str(self.root),
            "branch": name,
            "brief": "work",
            "session_id": session_id,
            "reports_to": "",
            "started_at": "2026-11-29T08:00:00-06:00",
        }
        (self.state / "herdr-lanes" / f"{name}.json").write_text(json.dumps(lane))
        return worktree

    def add_agent(self, cwd, session_id, status="idle", turn=None, pane_id=None):
        """A claude pane in `cwd` running `session_id`, whose transcript holds the `turn` lines."""
        if pane_id is None:
            pane_id = f"p{len(self.agents)}"
        agent = {
            "agent": "claude",
            "pane_id": pane_id,
            "cwd": str(cwd),
            "agent_status": status,
            "agent_session": {"value": session_id},
        }
        self.agents.append(agent)
        (self.root / "agents.json").write_text(json.dumps({"result": {"agents": self.agents}}))
        if turn is not None:
            self.set_turn(session_id, turn)

    def set_turn(self, session_id, turn):
        (self.config / "projects" / "p" / f"{session_id}.jsonl").write_text("\n".join(turn) + "\n")

    def add_cut_off_lane(self, name, **agent_fields):
        """A lane and a waiting pane whose session's last turn was cut off."""
        worktree = self.add_lane(name, f"s-{name}")
        self.add_agent(worktree, f"s-{name}", turn=CUT_OFF_TURN, **agent_fields)

    def run_command(self, *args):
        if not (self.root / "agents.json").exists():
            (self.root / "agents.json").write_text(json.dumps({"result": {"agents": []}}))
        return subprocess.run(
            [str(HERDR_LANE_CONTINUE), *args], capture_output=True, text=True, env=self.env, timeout=60
        )

    def listing(self):
        """The list lines of a run, by lane; the outcome lines after them are left out."""
        done = self.run_command()
        self.assertEqual(0, done.returncode, done.stderr)
        lane_count = len(list((self.state / "herdr-lanes").glob("*.json")))
        return dict(line.split(": ", 1) for line in done.stdout.splitlines()[:lane_count])

    def prompts(self):
        """The `pane<TAB>text` lines the stub received."""
        prompts_log = self.root / "prompts.log"
        if not prompts_log.exists():
            return []
        return prompts_log.read_text().splitlines()

    def prompted_state(self):
        return json.loads((self.state / "herdr-lane-continue.prompted").read_text())

    def test_only_the_cut_off_lane_is_prompted_and_the_finished_one_is_not(self):
        self.add_cut_off_lane("cut")
        done = self.add_lane("done", "s-done")
        self.add_agent(done, "s-done", turn=[user_line("go"), assistant_line("All done.")])

        finished = self.run_command()

        self.assertEqual(0, finished.returncode, finished.stderr)
        self.assertEqual(["cut: cut off", "done: finished", "cut: prompted"], finished.stdout.splitlines())
        self.assertEqual(["p0"], [line.split("\t")[0] for line in self.prompts()])
        self.assertEqual({"s-cut": "a1"}, self.prompted_state())

    def test_the_whole_list_is_printed_before_the_first_prompt(self):
        self.add_cut_off_lane("alpha")
        beta = self.add_lane("beta", "s-beta")
        self.add_agent(beta, "s-beta", turn=[user_line("go"), assistant_line("All done.")])
        (self.root / "hold-prompt").write_text("")
        release = self.root / "release"
        # A safety stop: a script that prints late would otherwise hang this test.
        timer = threading.Timer(20, release.touch)
        timer.start()
        self.addCleanup(timer.cancel)
        process = subprocess.Popen(
            [str(HERDR_LANE_CONTINUE)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env
        )
        self.addCleanup(process.kill)

        first_lines = [process.stdout.readline().rstrip("\n"), process.stdout.readline().rstrip("\n")]
        still_running = process.poll() is None
        prompts_before = self.prompts()
        release.touch()
        rest, errors = process.communicate(timeout=30)

        self.assertEqual(["alpha: cut off", "beta: finished"], first_lines)
        self.assertTrue(still_running)
        self.assertEqual([], prompts_before)
        self.assertEqual("alpha: prompted\n", rest, errors)

    def test_a_second_run_prompts_nobody(self):
        self.add_cut_off_lane("cut")
        self.run_command()
        own_prompt = self.prompts()[0].split("\t", 1)[1]

        unchanged = self.run_command()
        self.set_turn("s-cut", [*CUT_OFF_TURN, user_line(own_prompt)])
        with_own_prompt = self.run_command()

        self.assertEqual(["cut: cut off", "cut: cut off, prompted before"], unchanged.stdout.splitlines())
        self.assertEqual(["cut: not judged"], with_own_prompt.stdout.splitlines())
        self.assertEqual(1, len(self.prompts()))

    def test_a_later_crash_gets_one_more_prompt(self):
        self.add_cut_off_lane("cut")
        self.run_command()
        later_turn = [*CUT_OFF_TURN, user_line("go on"), assistant_line("More", stop="tool_use", uuid="a2")]
        self.set_turn("s-cut", later_turn)

        second = self.run_command()

        self.assertEqual(["cut: cut off", "cut: prompted"], second.stdout.splitlines())
        self.assertEqual(2, len(self.prompts()))
        self.assertEqual({"s-cut": "a2"}, self.prompted_state())

    def test_a_failed_send_records_nothing_exits_1_and_is_tried_next_run(self):
        self.add_cut_off_lane("cut")
        refusal = self.root / "prompt-fails-p0"
        refusal.write_text("")

        failed = self.run_command()
        refusal.unlink()
        retried = self.run_command()

        self.assertEqual(1, failed.returncode)
        self.assertIn("cut: not prompted (herdr refused the prompt)", failed.stdout)
        self.assertEqual(0, retried.returncode, retried.stderr)
        self.assertIn("cut: prompted", retried.stdout)
        self.assertEqual(1, len(self.prompts()))

    def test_a_failed_relist_is_not_prompted_and_exits_1(self):
        self.add_cut_off_lane("cut")
        (self.root / "relist-fails").write_text("")

        failed = self.run_command()

        self.assertEqual(1, failed.returncode)
        self.assertIn("cut: not prompted (herdr gave no agent list)", failed.stdout)
        self.assertEqual([], self.prompts())

    def test_a_missing_pane_id_is_not_prompted_and_exits_1(self):
        self.add_cut_off_lane("cut", pane_id="")

        failed = self.run_command()

        self.assertEqual(1, failed.returncode)
        self.assertIn("cut: not prompted (its agent has no pane id)", failed.stdout)
        self.assertEqual([], self.prompts())

    def test_the_run_goes_on_after_a_failed_lane(self):
        self.add_cut_off_lane("alpha")
        self.add_cut_off_lane("beta")
        (self.root / "prompt-fails-p0").write_text("")

        finished = self.run_command()

        self.assertEqual(1, finished.returncode)
        self.assertEqual(
            ["alpha: cut off", "beta: cut off", "alpha: not prompted (herdr refused the prompt)", "beta: prompted"],
            finished.stdout.splitlines(),
        )
        self.assertEqual({"s-beta": "a1"}, self.prompted_state())

    def test_a_send_keeps_the_other_sessions_in_the_state(self):
        self.add_cut_off_lane("cut")
        (self.state / "herdr-lane-continue.prompted").write_text(json.dumps({"s-old": "x9"}))

        self.run_command()

        self.assertEqual({"s-old": "x9", "s-cut": "a1"}, self.prompted_state())

    def test_a_working_or_blocked_lane_is_not_prompted(self):
        for status in ("working", "blocked"):
            with self.subTest(status):
                self.add_cut_off_lane(status, pane_id=f"p-{status}", status=status)

                done = self.run_command()

                self.assertIn(f"{status}: {status}", done.stdout)
                self.assertEqual([], self.prompts())

    def test_a_login_reset_draft_or_unreadable_screen_is_not_prompted(self):
        self.add_cut_off_lane("cut")
        holds_text = "its input line holds text or is not shown"
        screens = {
            "a login line": ("Login expired · Please run /login\n> \n", "its login expired"),
            "the reset prompt": (
                "Your usage limit has reset\nPress enter to continue\n> \n",
                "it shows the usage limit reset prompt",
            ),
            "typed text": ("> half a draft\n", holds_text),
            "no input line": ("just output\n", holds_text),
        }
        for label, (screen, reason) in screens.items():
            with self.subTest(label):
                (self.root / "screen-p0").write_text(screen)

                done = self.run_command()

                self.assertIn(f"cut: not prompted ({reason})", done.stdout, label)
                self.assertEqual(0, done.returncode, done.stderr)
                self.assertEqual([], self.prompts(), label)
        (self.root / "read-fails").write_text("")
        unreadable = self.run_command()
        self.assertIn("cut: not prompted (its screen could not be read)", unreadable.stdout)
        self.assertEqual(0, unreadable.returncode, unreadable.stderr)
        self.assertEqual([], self.prompts())

    def test_question_pending_interrupted_and_api_error_are_not_prompted(self):
        interrupted = json.dumps(
            {
                "type": "user",
                "uuid": "u2",
                "message": {"role": "user", "content": [{"type": "text", "text": "[Request interrupted by user]"}]},
            }
        )
        api_error = json.dumps(
            {
                "type": "assistant",
                "uuid": "a2",
                "isApiErrorMessage": True,
                "message": {
                    "role": "assistant",
                    "stop_reason": None,
                    "model": cut_off_turn.SYNTHETIC_MODEL,
                    "content": [{"type": "text", "text": "API Error: overloaded"}],
                },
            }
        )
        turns = {
            "question pending": [user_line("go"), assistant_line("Which one?")],
            "interrupted": [user_line("go"), assistant_line("Working", stop="tool_use"), interrupted],
            "api error": [user_line("go"), api_error],
        }
        self.add_cut_off_lane("cut")
        for kind, turn in turns.items():
            with self.subTest(kind):
                self.set_turn("s-cut", turn)

                done = self.run_command()

                self.assertEqual([f"cut: {kind}"], done.stdout.splitlines())
                self.assertEqual([], self.prompts())

    def test_a_lane_that_changes_between_the_list_and_the_send_is_not_prompted(self):
        self.add_cut_off_lane("cut")
        working = {**self.agents[0], "agent_status": "working"}
        (self.root / "agents-second.json").write_text(json.dumps({"result": {"agents": [working]}}))

        done = self.run_command()

        self.assertIn("cut: not prompted (it changed since the list)", done.stdout)
        self.assertEqual(0, done.returncode)
        self.assertEqual([], self.prompts())

    def test_a_bystander_session_in_the_worktree_is_not_prompted(self):
        worktree = self.add_lane("lane", "s-own")
        self.add_agent(worktree, "s-bystander", turn=CUT_OFF_TURN)

        done = self.run_command()

        self.assertEqual(["lane: not judged (its session is not running)"], done.stdout.splitlines())
        self.assertEqual([], self.prompts())

    def test_tuios_prompts_nothing_says_so_and_reads_no_state(self):
        self.add_cut_off_lane("cut")
        (self.state / "herdr-lane-continue.prompted").write_text("{not json")
        self.env["TUIOS_SOCKET"] = str(self.root / "tuios.sock")

        done = self.run_command()

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual(
            ["cut: cut off", "herdr-lane-continue: under tuios nothing is prompted"], done.stdout.splitlines()
        )
        self.assertEqual([], self.prompts())

    def test_a_held_lock_exits_2_and_prompts_nothing(self):
        self.add_cut_off_lane("cut")
        with open(self.state / "herdr-lane-continue.lock", "a", encoding="utf-8") as lock_file:
            fcntl.flock(lock_file, fcntl.LOCK_EX)

            done = self.run_command()

        self.assertEqual(2, done.returncode)
        self.assertIn("herdr-lane-continue.lock", done.stderr)
        self.assertEqual("", done.stdout)
        self.assertEqual([], self.prompts())

    def test_a_corrupt_state_file_prints_the_list_exits_2_and_prompts_nothing(self):
        self.add_cut_off_lane("cut")
        state_file = self.state / "herdr-lane-continue.prompted"
        contents = {
            "not json": b"{nope",
            "a list": b"[]",
            "a non-text value": b'{"s-cut": 3}',
            "not UTF-8": b'{"a": "\xff"}',
        }
        for label, content in contents.items():
            with self.subTest(label):
                state_file.write_bytes(content)

                done = self.run_command()

                self.assertEqual(2, done.returncode)
                self.assertEqual(["cut: cut off"], done.stdout.splitlines())
                self.assertIn("herdr-lane-continue.prompted", done.stderr)
                self.assertEqual([], self.prompts())
        with self.subTest("a state path that cannot be read"):
            state_file.unlink()
            state_file.mkdir()
            try:
                done = self.run_command()
            finally:
                state_file.rmdir()

            self.assertEqual(2, done.returncode)
            self.assertEqual(["cut: cut off"], done.stdout.splitlines())
            self.assertIn("cannot be read", done.stderr)
            self.assertEqual([], self.prompts())

    def test_a_lane_reopened_in_another_pane_is_prompted_at_the_new_pane(self):
        self.add_cut_off_lane("cut")
        moved = {**self.agents[0], "pane_id": "p-new"}
        (self.root / "agents-second.json").write_text(json.dumps({"result": {"agents": [moved]}}))

        done = self.run_command()

        self.assertEqual(["cut: cut off", "cut: prompted"], done.stdout.splitlines())
        self.assertEqual(["p-new"], [line.split("\t")[0] for line in self.prompts()])

    def test_a_session_whose_last_turn_changes_between_the_list_and_the_send_is_not_prompted(self):
        self.add_cut_off_lane("cut")
        later_turn = [*CUT_OFF_TURN, user_line("go on"), assistant_line("More", stop="tool_use", uuid="a2")]
        transcript = self.config / "projects" / "p" / "s-cut.jsonl"
        (self.root / "transcript-second").write_text("\n".join(later_turn) + "\n")
        (self.root / "transcript-target").write_text(str(transcript))

        done = self.run_command()

        self.assertIn("cut: not prompted (it changed since the list)", done.stdout)
        self.assertEqual([], self.prompts())

    def test_a_lane_with_no_session_id_whose_worktree_session_is_swapped_is_not_prompted(self):
        worktree = self.add_lane("cut")
        self.add_agent(worktree, "s-1", turn=CUT_OFF_TURN)
        self.set_turn("s-2", CUT_OFF_TURN)
        swapped = {**self.agents[0], "agent_session": {"value": "s-2"}}
        (self.root / "agents-second.json").write_text(json.dumps({"result": {"agents": [swapped]}}))

        done = self.run_command()

        self.assertIn("cut: not prompted (it changed since the list)", done.stdout)
        self.assertEqual([], self.prompts())

    def test_a_failed_state_write_stops_further_sends(self):
        self.add_cut_off_lane("alpha")
        self.add_cut_off_lane("beta")
        (self.state / "herdr-lane-continue.lock").write_text("")
        self.state.chmod(0o500)
        self.addCleanup(self.state.chmod, 0o700)

        done = self.run_command()

        self.assertEqual(2, done.returncode)
        self.assertIn("alpha: prompted", done.stdout)
        self.assertNotIn("beta", done.stdout.split("\n", 2)[2])
        self.assertIn("could not write", done.stderr)
        self.assertIn("alpha", done.stderr)
        self.assertNotIn("lock", done.stderr)
        self.assertEqual(1, len(self.prompts()))

    def test_the_state_is_saved_before_the_outcome_line_is_printed(self):
        self.add_cut_off_lane("cut")
        (self.root / "hold-prompt").write_text("")
        release = self.root / "release"
        timer = threading.Timer(20, release.touch)
        timer.start()
        self.addCleanup(timer.cancel)
        process = subprocess.Popen(
            [str(HERDR_LANE_CONTINUE)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env
        )
        self.addCleanup(process.kill)

        process.stdout.readline()
        lock_path = self.state / "herdr-lane-continue.lock"
        with open(lock_path, "a", encoding="utf-8") as lock_file, self.assertRaises(BlockingIOError):
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        process.stdout.close()
        release.touch()
        try:
            process.wait(timeout=30)
        finally:
            process.stderr.read()
            process.stderr.close()

        self.assertEqual(1, len(self.prompts()))
        self.assertEqual({"s-cut": "a1"}, self.prompted_state())

    def sent_prompt_text(self):
        self.add_cut_off_lane("cut")
        self.run_command()
        return self.prompts()[0].split("\t", 1)[1]

    def test_the_prompt_names_itself_automatic_and_approves_nothing(self):
        text = self.sent_prompt_text()

        self.assertEqual(
            cut_off_turn.PROMPT_MARKER + " The herdr server restarted and your last turn was cut off. "
            "If work remains, go on from where it stopped. This answers no question and approves nothing.",
            text,
        )

    def test_the_prompt_holds_no_git_word_and_no_yes_word(self):
        text = self.sent_prompt_text().lower()

        for word in (*GIT_WORDS, *YES_WORDS):
            self.assertIsNone(re.search(rf"\b{re.escape(word)}\b", text), word)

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

    def test_the_session_id_match_wins_over_another_agent_in_the_worktree(self):
        worktree = self.add_lane("lane", "s-own")
        self.add_agent(worktree, "s-other", turn=[user_line("go"), assistant_line("Done.")])
        self.add_agent(worktree, "s-own", turn=[user_line("go"), assistant_line("Working", stop="tool_use")])

        self.assertEqual({"lane": "cut off"}, self.listing())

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

    def test_a_missing_state_folder_is_made_and_the_run_is_silent_on_stderr(self):
        shutil.rmtree(self.state)

        done = self.run_command()

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual("", done.stderr)

    def test_the_agents_are_listed_once_when_no_lane_is_cut_off(self):
        for name in ("one", "two"):
            worktree = self.add_lane(name, f"s-{name}")
            self.add_agent(worktree, f"s-{name}", turn=[user_line("go"), assistant_line("Done.")])

        self.run_command()

        self.assertEqual(1, len((self.root / "list-calls").read_text().splitlines()))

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

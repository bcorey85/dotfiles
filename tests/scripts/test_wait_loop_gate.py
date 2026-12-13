"""Checks for wait_loop_gate.py, the PreToolUse hook that denies unbounded waits in subagent Bash calls.

Set WAIT_LOOP_GATE_SCRIPT to run against another copy, such as a staged one."""

import json
import os
import pathlib
import subprocess
import sys
import unittest

import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("WAIT_LOOP_GATE_SCRIPT") or toolkit_paths.GATES_DIR / "wait_loop_gate.py")

sys.path.insert(0, str(SCRIPT.parent.parent / "lib"))
sys.path.insert(0, str(SCRIPT.parent))
from agent_names import FORK_AGENT_TYPE, REVIEW_LOOP_AGENT_TYPE
from harness_limits import BACKGROUND_AFTER_SECONDS
from wait_loop_gate import BACKGROUND_REASON, CODE_FORK_BACKGROUND_REASON, LOOP_REASON

TAG = "[wait-loop-gate] "


def run_hook(stdin):
    return subprocess.run([sys.executable, str(SCRIPT)], input=stdin, capture_output=True, text=True)


def run_command(command, subagent=True, agent_type="coder", in_background=False):
    payload = {"tool_name": "Bash", "tool_input": {"command": command}}
    if in_background:
        payload["tool_input"]["run_in_background"] = True
    if subagent:
        payload["agent_type"] = agent_type
        payload["agent_id"] = "abc123"
    return run_hook(json.dumps(payload))


class WaitLoopGateTest(unittest.TestCase):
    def assert_denied(self, command, subagent=True):
        finished = run_command(command, subagent)
        self.assertEqual(finished.returncode, 0)
        decision = json.loads(finished.stdout)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertTrue(decision["permissionDecisionReason"].startswith("[wait-loop-gate] "))
        return decision["permissionDecisionReason"]

    def assert_passes(self, command, subagent=True):
        finished = run_command(command, subagent)
        self.assertEqual(finished.returncode, 0)
        self.assertEqual(finished.stdout, "")

    def test_until_loop_denied(self):
        reason = self.assert_denied("until curl -sf localhost:3000; do sleep 2; done")
        self.assertIn("seq 30", reason)

    def test_while_loop_denied(self):
        self.assert_denied("while ! docker ps | grep -q db; do\n  sleep 5\ndone")

    def test_loop_commands_pass_as_main_session(self):
        for command in (
            "until curl -sf localhost:3000; do sleep 2; done",
            "tail -f app.log",
            "sleep 300",
            "for i in $(seq 100); do sleep 5; done",
        ):
            self.assert_passes(command, subagent=False)

    def test_agent_id_alone_marks_subagent(self):
        payload = {"agent_id": "x", "tool_input": {"command": "sleep 300"}}
        self.assertIn("deny", run_hook(json.dumps(payload)).stdout)

    def test_a_for_loop_with_a_sleep_passes_only_when_its_count_is_known_and_short(self):
        passing = (
            "for i in $(seq 30); do curl -sf localhost:3000 && break; sleep 3; done",
            "for i in {1..20}; do check && break; sleep 5; done",
            "for i in a b c; do check && break; sleep 10; done",
            "for f in a.txt b.txt; do cat $f; done",
        )
        denied = (
            "for i in $(seq 100); do curl -sf localhost:3000 && break; sleep 5; done",
            "for i in $(ls); do sleep 1; done",
            "for i in $COUNT; do sleep 1; done",
        )
        for command in passing:
            with self.subTest(command=command):
                self.assert_passes(command)
        for command in denied:
            with self.subTest(command=command):
                self.assert_denied(command)

    def test_follow_modes_denied(self):
        for command in (
            "tail -f app.log",
            "tail -F app.log",
            "tail --follow app.log",
            "docker logs -f web",
            "docker logs --follow web",
            "docker compose logs -f web",
            "docker compose -f dc.yml -p demo logs --follow web",
            "kubectl logs -f pod/x",
            "journalctl -f -u svc",
            "watch ls",
            "docker logs -f web | grep ready",
        ):
            with self.subTest(command=command):
                self.assert_denied(command)

    def test_follow_bounded_by_timeout_passes(self):
        self.assert_passes("timeout 90 docker logs -f x")
        self.assert_passes("timeout -s KILL 120 tail -f x")

    def test_follow_with_long_timeout_denied(self):
        self.assert_denied("timeout 900 tail -f x")

    def test_standalone_sleep(self):
        self.assert_passes("sleep 5")
        self.assert_passes("sleep 30")
        self.assert_denied("sleep 120")
        self.assert_denied("sleep 1m")

    def test_ordinary_commands_pass(self):
        for command in (
            "docker logs --tail 200 x",
            "docker logs --since 2m x",
            "make test",
            "tail -n 50 app.log",
            "docker compose -f dc.yml logs --tail 50",
            "git log --until=2026-01-01",
        ):
            with self.subTest(command=command):
                self.assert_passes(command)

    def test_heredoc_text_with_loop_words_passes(self):
        self.assert_passes(
            "cat > notes.md <<'EOF'\nuntil the build is green, sleep 600 and tail -f the log\n"
            "while true; do sleep 1; done\nEOF\nls"
        )

    def test_heredoc_with_an_escaped_or_hyphenated_delimiter_hides_its_follow_words(self):
        for opener, delimiter in (("<<\\EOF", "EOF"), ("<<'END-DATA'", "END-DATA"), ("<<-RULE.TXT", "RULE.TXT")):
            with self.subTest(opener=opener):
                self.assert_passes(f"cat > rule.txt {opener}\nwatch x\ntail -f app.log\n{delimiter}\nls")
                self.assert_denied(f"cat > rule.txt {opener}\nfixture\n{delimiter}\nwatch x")

    def test_quoted_text_passes(self):
        self.assert_passes('echo "until ready; do sleep 60; done"')

    def test_review_loop_background_call_denied(self):
        finished = run_command("make test", agent_type=REVIEW_LOOP_AGENT_TYPE, in_background=True)
        decision = json.loads(finished.stdout)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertEqual(decision["permissionDecisionReason"], TAG + BACKGROUND_REASON)
        self.assertNotIn("600000", decision["permissionDecisionReason"])
        self.assertIn(str(BACKGROUND_AFTER_SECONDS), decision["permissionDecisionReason"])
        self.assertIn("in the foreground", decision["permissionDecisionReason"])

    def test_review_loop_background_flag_as_the_string_true_denied(self):
        payload = {
            "tool_name": "Bash",
            "agent_type": REVIEW_LOOP_AGENT_TYPE,
            "agent_id": "abc123",
            "tool_input": {"command": "make test", "run_in_background": "true"},
        }
        decision = json.loads(run_hook(json.dumps(payload)).stdout)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertEqual(decision["permissionDecisionReason"], TAG + BACKGROUND_REASON)

    def test_review_loop_shell_background_denied(self):
        for command in (
            "make test > test.log 2>&1 &",
            "npm run dev & sleep 5; curl localhost:3000",
            "nohup make test > test.log",
            "setsid pytest -q",
            "detach pytest -q",
            "~/.local/bin/detach pytest -q",
            "/usr/bin/setsid pytest -q",
            "make test & disown",
            "env A=1 detach pytest -q",
            "nice nohup make test",
        ):
            with self.subTest(command=command):
                finished = run_command(command, agent_type=REVIEW_LOOP_AGENT_TYPE)
                self.assertIn("deny", finished.stdout)

    def test_review_loop_foreground_call_passes(self):
        for command in (
            "make test",
            "make lint && make test 2>&1 | tail -40",
            "pytest -q &> test.log",
            "make test |& tail",
            'echo "a & b"',
            "cat <<'EOF'\nrun it &\nEOF",
        ):
            with self.subTest(command=command):
                finished = run_command(command, agent_type=REVIEW_LOOP_AGENT_TYPE)
                self.assertEqual(finished.stdout, "")

    def test_code_fork_background_call_denied_with_the_foreground_form(self):
        finished = run_command("make test", agent_type=FORK_AGENT_TYPE, in_background=True)
        decision = json.loads(finished.stdout)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        reason = decision["permissionDecisionReason"]
        self.assertEqual(reason, TAG + CODE_FORK_BACKGROUND_REASON)
        self.assertIn(str(BACKGROUND_AFTER_SECONDS), reason)
        self.assertIn("foreground", reason)
        self.assertNotIn("600000", reason)

    def test_code_fork_shell_background_denied(self):
        finished = run_command("make test &", agent_type=FORK_AGENT_TYPE)
        decision = json.loads(finished.stdout)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertEqual(decision["permissionDecisionReason"], TAG + CODE_FORK_BACKGROUND_REASON)

    def test_code_fork_detach_words_denied(self):
        for command in ("nohup make test", "setsid pytest -q", "detach pytest -q", "make test & disown"):
            with self.subTest(command=command):
                finished = run_command(command, agent_type=FORK_AGENT_TYPE)
                reason = json.loads(finished.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
                self.assertEqual(reason, TAG + CODE_FORK_BACKGROUND_REASON)

    def test_review_loop_background_call_gets_its_own_reason_not_the_forks(self):
        finished = run_command("make test", agent_type=REVIEW_LOOP_AGENT_TYPE, in_background=True)
        reason = json.loads(finished.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertEqual(reason, TAG + BACKGROUND_REASON)
        self.assertNotEqual(BACKGROUND_REASON, CODE_FORK_BACKGROUND_REASON)

    def test_a_foreground_code_fork_unbounded_loop_still_gets_the_loop_reason(self):
        finished = run_command("until make ready; do sleep 5; done", agent_type=FORK_AGENT_TYPE)
        reason = json.loads(finished.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertEqual(reason, TAG + LOOP_REASON)

    def test_code_fork_seat_without_an_agent_id_passes(self):
        payload = {"agent_type": FORK_AGENT_TYPE, "tool_input": {"command": "make test &"}}
        self.assertEqual(run_hook(json.dumps(payload)).stdout, "")

    def test_background_commands_pass_for_a_coder_and_the_main_session(self):
        for command in ("make test &", "nohup make test"):
            with self.subTest(command=command):
                self.assertEqual(run_command(command, agent_type="coder").stdout, "")
                self.assertEqual(run_command(command, subagent=False).stdout, "")

    def test_background_call_passes_for_other_agents_and_main_session(self):
        for finished in (
            run_command("make test", in_background=True),
            run_command("make test", subagent=False, in_background=True),
        ):
            with self.subTest(stdout=finished.stdout):
                self.assertEqual(finished.stdout, "")

    def test_subagent_kill_by_pattern_or_job_spec_denied(self):
        for command in (
            'pkill -xf "sleep 30"',
            "killall node",
            "/usr/bin/pkill -f vite",
            "kill %1",
            "kill -9 %+",
            "kill $(pgrep -f sleep)",
            "sudo kill -9 `pgrep node`",
            "kill -9 $PID",
            "kill 0",
            "kill -TERM -- -4242",
            "pgrep -f sleep | xargs kill",
            "make test && pkill -f pytest",
            "timeout 5 killall -q node",
        ):
            with self.subTest(command=command):
                reason = self.assert_denied(command)
                self.assertIn("pid you started", reason)

    def test_subagent_kill_by_literal_pid_passes(self):
        for command in (
            "kill 4242",
            "kill -9 4242 4243",
            "kill -s TERM 4242",
            "kill -KILL -- 4242",
            "kill $!",
            "kill -l",
            "pgrep -f sleep",
            "echo pkill -f sleep",
            "skill-check run",
        ):
            with self.subTest(command=command):
                self.assert_passes(command)

    def test_kill_by_pattern_passes_in_main_session_and_agent_seat(self):
        self.assert_passes('pkill -xf "sleep 30"', subagent=False)
        seat = {"agent_type": "claude", "tool_input": {"command": "killall node"}}
        self.assertEqual(run_hook(json.dumps(seat)).stdout, "")

    def test_self_matching_pgrep_wait_loop_denied_in_main_and_subagent(self):
        for command in (
            'until grep -q . LOG && ! pgrep -f "run_round3.sh" >/dev/null; do sleep 10; done',
            "until ! pgrep -f 'drive2.py round2'; do sleep 20; done &",
        ):
            for subagent in (False, True):
                with self.subTest(command=command, subagent=subagent):
                    reason = self.assert_denied(command, subagent=subagent)
                    self.assertIn("kill -0", reason)
        self.assert_passes('until ! pgrep -f "[r]un_round3.sh"; do sleep 10; done', subagent=False)
        self.assert_passes('pgrep -f "run_round3.sh"', subagent=False)

    def test_garbage_stdin_passes(self):
        for stdin in (
            "",
            "not json",
            "[1, 2]",
            '{"agent_id": "x", "tool_input": null}',
            '{"agent_id": "x", "tool_input": {"command": 5}}',
        ):
            with self.subTest(stdin=stdin):
                finished = run_hook(stdin)
                self.assertEqual(finished.returncode, 0)
                self.assertEqual(finished.stdout, "")


if __name__ == "__main__":
    unittest.main()

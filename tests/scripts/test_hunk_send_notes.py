"""Runs claude-review's `S` command against a stub herdr-api.

Checks that `S` sends /cc to the Claude pane of hunk's own herdr workspace; in the popup it then quits hunk, writing
the `claude` handoff target when a wrapper set one; in the review pane (HUNK_REVIEW_PANE set) it keeps hunk open.
Outside herdr, with no saved note, or with no Claude pane to send to, it shows a toast and leaves hunk open.
"""

import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

import toolkit_paths  # noqa: F401  (guards the real review row files for every test process)
from stubs import write_stub

EXTENSION = pathlib.Path(__file__).resolve().parents[2] / "hunk/.config/hunk/extensions/claude-review.ts"

# Loads the extension, presses S once, and prints what it did as JSON. process.kill is replaced so the
# SIGTERM that quits hunk is recorded instead of ending this process.
PRESS_S = r"""
const { default: activate } = await import(process.argv[1]);
const commands = new Map();
activate({
  registerFileView() {}, transformChangeset() {}, on() {}, log() {},
  registerCommand: (command, handler) => commands.set(command.key, handler),
});
const notices = [];
const signals = [];
process.kill = (pid, signal) => { signals.push({ own: pid === process.pid, signal }); return true; };
await commands.get('S')({
  cwd: process.cwd(),
  notify: (message, type) => notices.push({ message, type: type ?? 'info' }),
});
console.log(JSON.stringify({ notices, signals }));
"""


def node_with_type_stripping():
    node = shutil.which("node")
    if node is None:
        return None
    version = subprocess.check_output([node, "--version"], text=True, timeout=10)
    if tuple(map(int, version[1:].split(".")[:2])) < (22, 7):
        return None
    return node


class SendNotesToClaudeTest(unittest.TestCase):
    def setUp(self):
        node = node_with_type_stripping()
        if node is None:
            self.skipTest("Node 22.7+ is needed to load the TypeScript extension")
        self.node: str = node
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(os.path.realpath(scratch.name))
        self.repo = self.root / "repo"
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True, timeout=10)
        self.state = self.root / "state"
        self.stub_dir = self.root / "stubs"
        self.stub_dir.mkdir()
        self.herdr_log = self.root / "herdr-args"
        self.handoff = self.root / "handoff"
        self.agents = []
        self.env = {
            "PATH": f"{self.stub_dir}:{os.environ['PATH']}",
            "HOME": str(self.root),
            "XDG_STATE_HOME": str(self.state),
            "HERDR_ENV": "1",
            "HERDR_WORKSPACE_ID": "wA",
        }

    def save_note(self):
        """Mirror one note the way hunk's note_created event does."""
        script = r"""
const { default: activate } = await import(process.argv[1]);
const handlers = new Map();
activate({
  registerFileView() {}, registerCommand() {}, transformChangeset() {}, log() {},
  on: (event, handler) => handlers.set(event, handler),
});
handlers.get('note_created')({
  note: { id: 'n1', filePath: 'a.txt', hunkIndex: 0, side: 'new', line: 1, body: 'fix', draft: false },
}, { cwd: process.cwd() });
"""
        self.run_node(script)

    def stub_herdr(self, prompt_exit=0):
        agents = json.dumps({"result": {"agents": self.agents}})
        current = json.dumps({"result": {"pane": {"workspace_id": "wA", "tab_id": "wA:t1"}}})
        write_stub(
            self.stub_dir / "herdr-api",
            f'printf "%s\\n" "$*" >> {self.herdr_log}\n'
            'case "$1 $2" in\n'
            f"  'agent list') echo '{agents}' ;;\n"
            f"  'pane current') echo '{current}' ;;\n"
            f"  'agent prompt') echo 'agent_blocked' >&2; exit {prompt_exit} ;;\n"
            "esac",
        )

    def claude_pane(self, pane_id, workspace_id="wA", cwd=None, focused=False, status="idle", tab_id="wA:t2"):
        self.agents.append(
            {
                "agent": "claude",
                "pane_id": pane_id,
                "workspace_id": workspace_id,
                "cwd": cwd or str(self.repo),
                "focused": focused,
                "tab_id": tab_id,
                "agent_status": status,
            }
        )

    def run_node(self, script, **extra_env):
        result = subprocess.run(
            [self.node, "--experimental-strip-types", "--input-type=module", "-e", script, EXTENSION.as_uri()],
            cwd=self.repo,
            env={**self.env, **extra_env},
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def press_s(self, **extra_env):
        return json.loads(self.run_node(PRESS_S, **extra_env).splitlines()[-1])

    def herdr_calls(self):
        return self.herdr_log.read_text().splitlines() if self.herdr_log.exists() else []

    def assert_stays_open(self, outcome, notice_text):
        self.assertEqual(outcome["signals"], [])
        self.assertEqual(len(outcome["notices"]), 1, outcome)
        self.assertIn(notice_text, outcome["notices"][0]["message"])
        self.assertNotEqual(outcome["notices"][0]["type"], "info")

    def test_s_sends_cc_to_the_workspace_claude_pane_and_quits(self):
        self.save_note()
        self.claude_pane("wB:p1", workspace_id="wB")
        self.claude_pane("wA:p2")
        self.stub_herdr()
        outcome = self.press_s(HUNK_REVIEW_HANDOFF=str(self.handoff))
        self.assertIn("agent prompt wA:p2 /cc", self.herdr_calls())
        self.assertEqual(outcome["signals"], [{"own": True, "signal": "SIGTERM"}])
        self.assertEqual(self.handoff.read_text(), "claude\n")

    def test_s_quits_without_a_wrapper(self):
        self.save_note()
        self.claude_pane("wA:p2")
        self.stub_herdr()
        outcome = self.press_s()
        self.assertEqual(outcome["signals"], [{"own": True, "signal": "SIGTERM"}])
        self.assertFalse(self.handoff.exists())

    def test_the_claude_pane_in_the_repo_wins_over_another_in_the_workspace(self):
        self.save_note()
        self.claude_pane("wA:p1", cwd=str(self.root / "elsewhere"), focused=True)
        self.claude_pane("wA:p2")
        self.stub_herdr()
        self.press_s()
        self.assertIn("agent prompt wA:p2 /cc", self.herdr_calls())

    def test_the_focused_claude_pane_wins_among_several_in_the_repo(self):
        self.save_note()
        self.claude_pane("wA:p1", focused=True)
        self.claude_pane("wA:p2")
        self.stub_herdr()
        outcome = self.press_s()
        self.assertIn("agent prompt wA:p1 /cc", self.herdr_calls())
        self.assertEqual(outcome["signals"], [{"own": True, "signal": "SIGTERM"}])

    def test_the_claude_pane_in_hunks_tab_wins_among_several_unfocused(self):
        self.save_note()
        self.claude_pane("wA:p1", tab_id="wA:t2")
        self.claude_pane("wA:p2", tab_id="wA:t1")
        self.stub_herdr()
        outcome = self.press_s()
        self.assertIn("agent prompt wA:p2 /cc", self.herdr_calls())
        self.assertEqual(outcome["signals"], [{"own": True, "signal": "SIGTERM"}])

    def test_hunks_tab_wins_over_a_focused_claude_pane_in_another_tab(self):
        self.save_note()
        self.claude_pane("wA:p1", tab_id="wA:t2", focused=True)
        self.claude_pane("wA:p2", tab_id="wA:t1")
        self.stub_herdr()
        outcome = self.press_s()
        self.assertIn("agent prompt wA:p2 /cc", self.herdr_calls())
        self.assertEqual(outcome["signals"], [{"own": True, "signal": "SIGTERM"}])

    def test_a_claude_pane_outside_the_repo_toasts_and_stays_open(self):
        self.save_note()
        self.claude_pane("wA:p1", cwd=str(self.root / "elsewhere"))
        self.stub_herdr()
        outcome = self.press_s(HUNK_REVIEW_HANDOFF=str(self.handoff))
        self.assert_stays_open(outcome, "no Claude pane in this repo")
        self.assertFalse(any(call.startswith("agent prompt") for call in self.herdr_calls()))
        self.assertFalse(self.handoff.exists())

    def test_two_unfocused_claude_panes_outside_hunks_tab_toast_and_stay_open(self):
        self.save_note()
        self.claude_pane("wA:p1", tab_id="wA:t2")
        self.claude_pane("wA:p2", tab_id="wA:t3")
        self.stub_herdr()
        outcome = self.press_s()
        self.assert_stays_open(outcome, "2 Claude panes")
        self.assertIn("quit and run /cc", outcome["notices"][0]["message"])
        self.assertFalse(any(call.startswith("agent prompt") for call in self.herdr_calls()))

    def test_no_claude_pane_in_the_workspace_toasts_and_stays_open(self):
        self.save_note()
        self.claude_pane("wB:p1", workspace_id="wB")
        self.stub_herdr()
        outcome = self.press_s(HUNK_REVIEW_HANDOFF=str(self.handoff))
        self.assert_stays_open(outcome, "no Claude pane")
        self.assertFalse(self.handoff.exists())

    def test_outside_herdr_toasts_and_calls_no_herdr(self):
        self.save_note()
        self.claude_pane("wA:p2")
        self.stub_herdr()
        env = dict(self.env)
        del env["HERDR_ENV"]
        self.env = env
        outcome = self.press_s()
        self.assert_stays_open(outcome, "not inside herdr")
        self.assertEqual(self.herdr_calls(), [])

    def test_no_saved_note_toasts_and_calls_no_herdr(self):
        self.claude_pane("wA:p2")
        self.stub_herdr()
        outcome = self.press_s()
        self.assert_stays_open(outcome, "no notes to send")
        self.assertEqual(self.herdr_calls(), [])

    def test_in_the_review_pane_s_sends_cc_and_keeps_hunk_open(self):
        self.save_note()
        self.claude_pane("wA:p2")
        self.stub_herdr()
        outcome = self.press_s(HUNK_REVIEW_PANE="1", HUNK_REVIEW_HANDOFF=str(self.handoff))
        self.assertIn("agent prompt wA:p2 /cc", self.herdr_calls())
        self.assertEqual(outcome["signals"], [])
        self.assertFalse(self.handoff.exists())
        self.assertEqual(outcome["notices"], [{"message": "sent /cc to Claude", "type": "info"}])

    def test_a_blocked_claude_pane_gets_no_prompt_and_hunk_stays_open(self):
        for pane_env in ({}, {"HUNK_REVIEW_PANE": "1"}):
            with self.subTest(**pane_env):
                self.herdr_log.unlink(missing_ok=True)
                self.agents = []
                self.save_note()
                self.claude_pane("wA:p2", status="blocked")
                self.stub_herdr()
                outcome = self.press_s(HUNK_REVIEW_HANDOFF=str(self.handoff), **pane_env)
                self.assert_stays_open(outcome, "waiting on your answer")
                self.assertFalse(any(call.startswith("agent prompt") for call in self.herdr_calls()))
                self.assertFalse(self.handoff.exists())

    def test_a_working_claude_pane_still_gets_the_prompt(self):
        self.save_note()
        self.claude_pane("wA:p2", status="working")
        self.stub_herdr()
        outcome = self.press_s(HUNK_REVIEW_HANDOFF=str(self.handoff))
        self.assertIn("agent prompt wA:p2 /cc", self.herdr_calls())
        self.assertEqual(outcome["signals"], [{"own": True, "signal": "SIGTERM"}])

    def test_a_refused_prompt_toasts_its_reason_and_stays_open(self):
        self.save_note()
        self.claude_pane("wA:p2")
        self.stub_herdr(prompt_exit=1)
        outcome = self.press_s(HUNK_REVIEW_HANDOFF=str(self.handoff))
        self.assert_stays_open(outcome, "agent_blocked")
        self.assertFalse(self.handoff.exists())


if __name__ == "__main__":
    unittest.main()

"""Test how herdr-dev starts Claude in a worktree."""

import os
import pathlib
import re
import shlex
import subprocess
import tempfile
import unittest

from herdr_worktree_fixture import (
    HERDR_DEV,
)
from stubs import write_stub


class HerdrDevTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(os.path.realpath(scratch.name))
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.herdr_calls = self.root / "herdr-calls"
        write_stub(
            self.bin_dir / "herdr-api",
            f"""printf '%s\\n' "$*" >> {self.herdr_calls}
case "$1 $2" in
    "workspace get") echo '{{"result":{{"workspace":{{"active_tab_id":"w1:t1"}}}}}}' ;;
    "pane list") echo '{{"result":{{"panes":[{{"tab_id":"w1:t1","pane_id":"w1:p1"}}]}}}}' ;;
    "pane split") echo '{{"result":{{"pane":{{"pane_id":"w1:p2"}}}}}}' ;;
    "tab create") echo '{{"result":{{"tab":{{"tab_id":"w1:t2"}},"root_pane":{{"pane_id":"w1:p3"}}}}}}' ;;
esac""",
        )

    def run_herdr_dev(self, *args, directory=None):
        env = {key: value for key, value in os.environ.items() if key != "TUIOS_SOCKET"}
        env["HOME"] = str(self.root)
        env["PATH"] = f"{self.bin_dir}:{env['PATH']}"
        return subprocess.run(
            [str(HERDR_DEV), str(directory or self.root), "w1", *args], env=env, capture_output=True, text=True
        )

    def test_the_claude_command_is_typed_after_the_shell_prompt_shows_and_the_input_line_is_cleared(self):
        finished = self.run_herdr_dev("s1", "Fix it.")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        claude_pane_calls = [call for call in self.herdr_calls.read_text().splitlines() if " w1:p1" in call]
        typed = next(index for index, call in enumerate(claude_pane_calls) if call.startswith("pane send-text"))
        self.assertTrue(claude_pane_calls[typed - 2].startswith("pane wait-output"), claude_pane_calls)
        self.assertEqual(claude_pane_calls[typed - 1], "pane send-keys w1:p1 ctrl+u")

    def test_the_prompt_file_is_removed_only_after_claude_succeeds_and_both_go_to_stdout(self):
        finished = self.run_herdr_dev("s1", "Fix it.")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        claude_pane, claude_command = finished.stdout.splitlines()
        self.assertEqual(claude_pane, "w1:p1")
        prompt_match = re.search(r"cat '([^']+)'", claude_command)
        self.assertIsNotNone(prompt_match, claude_command)
        prompt_file = prompt_match.group(1)
        self.addCleanup(os.remove, prompt_file)
        self.assertEqual(pathlib.Path(prompt_file).read_text(), "Fix it.")
        self.assertTrue(claude_command.endswith(f"&& rm -f '{prompt_file}'"), claude_command)

    def test_the_fork_is_named_for_its_worktree_so_peers_can_tell_it_from_its_parent(self):
        finished = self.run_herdr_dev("s1", "Fix it.")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        claude_command = finished.stdout.splitlines()[1]
        prompt_match = re.search(r"cat '([^']+)'", claude_command)
        self.assertIsNotNone(prompt_match, claude_command)
        prompt_file = prompt_match.group(1)
        self.addCleanup(os.remove, prompt_file)
        expected_start = f"CLAUDE_CODE_DISABLE_CRON=1 claude --resume s1 --fork-session --name {self.root.name} -- "
        self.assertTrue(claude_command.startswith(expected_start), claude_command)

    def test_a_worktree_folder_with_shell_special_characters_is_typed_as_one_name_argument(self):
        folder_name = "my repo $x's"
        worktree = self.root / folder_name
        worktree.mkdir()

        finished = self.run_herdr_dev("s1", "Fix it.", directory=worktree)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        claude_command = finished.stdout.splitlines()[1]
        prompt_match = re.search(r"cat '([^']+)'", claude_command)
        self.assertIsNotNone(prompt_match, claude_command)
        prompt_file = prompt_match.group(1)
        self.addCleanup(os.remove, prompt_file)
        typed_words = shlex.split(claude_command)
        self.assertEqual(typed_words[typed_words.index("--name") + 1], folder_name)


if __name__ == "__main__":
    unittest.main()

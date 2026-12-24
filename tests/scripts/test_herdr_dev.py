"""Runs herdr-dev against a stub herdr-api and checks the command typed into the claude pane.

A leading --resume resumes the session itself; the positional form still forks it. --headless leaves out the hunk
pane and the console tab; without it the layout splits the claude pane and starts hunk-review-pane.
"""

import os
import pathlib
import re
import shlex
import subprocess
import tempfile
import unittest

from stubs import run_through_stow_symlink, write_stub

BIN_DIR = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin"
HERDR_DEV = pathlib.Path(os.environ.get("HERDR_DEV", BIN_DIR / "herdr-dev"))
# A lane starts with the cron scheduler off so it never fires the parent session's jobs.
NO_CRON = "CLAUDE_CODE_DISABLE_CRON=1"
HEADLESS = "HERDR_HEADLESS=1"
# The herdr-api log prefix of a command typed into the claude pane.
CLAUDE_PANE_PREFIX = "pane send-text p1 "

# herdr-dev runs under set -e, so every verb it calls answers {} with exit 0 unless it reads the reply.
HERDR_API_BODY = """printf '%s\\n' "$*" >> "$HERDR_API_LOG"
case "$1 $2" in
    "workspace get") echo '{"result":{"workspace":{"active_tab_id":"t1"}}}' ;;
    "pane list") echo '{"result":{"panes":[{"tab_id":"t1","pane_id":"p1"}]}}' ;;
    "pane split") echo '{"result":{"pane":{"pane_id":"p2"}}}' ;;
    "pane wait-output") echo '{"result":{}}' ;;
    *) echo '{}' ;;
esac
exit 0"""

# The hcom session that starts the lane, as `hcom list --json` shows it.
HCOM_PARENT = (
    '[{"name":"dume","session_id":"sid","launch_context":{"process_id":"proc-1"},'
    '"hooks_bound":true,"process_bound":true,"status":"active"}]'
)


class HerdrDevTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(os.path.realpath(scratch.name))
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        write_stub(self.bin_dir / "herdr-api", HERDR_API_BODY)
        self.worktree = self.root / "my-lane"
        self.worktree.mkdir()

    def run_dev(self, *args, extra_env=None):
        env = {key: value for key, value in os.environ.items() if key != "TUIOS_SOCKET"}
        env.update(extra_env or {})
        if "TUIOS_SOCKET" in env:
            write_stub(
                self.bin_dir / "tuios",
                """case "$1" in
    ls) echo '[]' ;;
    split-window) echo '{"window_id":"win2"}' ;;
esac""",
            )
        env["HOME"] = str(self.root)
        env["PATH"] = f"{self.bin_dir}:{env['PATH']}"
        env["HERDR_API_LOG"] = str(self.root / "api-log")
        env["TMPDIR"] = str(self.root)
        return subprocess.run(["bash", str(HERDR_DEV), *args], env=env, capture_output=True, text=True, timeout=60)

    def typed_into_claude_pane(self):
        """The commands sent to pane p1, the claude pane."""
        lines = (self.root / "api-log").read_text().splitlines()
        prefix = CLAUDE_PANE_PREFIX
        return [line[len(prefix) :] for line in lines if line.startswith(prefix)]

    def prompt_file_of(self, command):
        prompt_file = re.search(r"cat '([^']+)'", command)
        if prompt_file is None:
            self.fail(f"no prompt file in: {command}")
        return pathlib.Path(prompt_file.group(1))

    def test_resume_types_resume_without_fork(self):
        result = self.run_dev("--resume", str(self.worktree), "w1", "s1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.typed_into_claude_pane(), [f"{NO_CRON} claude --resume s1 --name my-lane"])
        self.assertEqual(result.stdout.splitlines(), ["p1", f"{NO_CRON} claude --resume s1 --name my-lane"])

    def test_resume_with_a_brief_types_it_after_the_double_dash(self):
        result = self.run_dev("--resume", str(self.worktree), "w1", "s1", "go on")

        self.assertEqual(result.returncode, 0, result.stderr)
        typed = self.typed_into_claude_pane()[0]
        self.assertTrue(typed.startswith(f"{NO_CRON} claude --resume s1 --name my-lane -- "), typed)
        self.assertNotIn("--fork-session", typed)
        self.assertEqual(self.prompt_file_of(typed).read_text(), "go on")

    def test_positional_form_still_forks(self):
        result = self.run_dev(str(self.worktree), "w1", "s1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.typed_into_claude_pane(), [f"{NO_CRON} claude --resume s1 --fork-session --name my-lane"])

    def test_a_start_with_no_session_types_plain_claude(self):
        result = self.run_dev(str(self.worktree), "w1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.typed_into_claude_pane(), ["claude"])

    def test_a_prompt_with_no_session_starts_a_fresh_named_claude_with_no_resume(self):
        result = self.run_dev(str(self.worktree), "w1", "", "Fix it.")

        self.assertEqual(result.returncode, 0, result.stderr)
        typed = self.typed_into_claude_pane()[0]
        self.assertTrue(typed.startswith(f"{NO_CRON} claude --name my-lane -- "), typed)
        self.assertNotIn("--resume", typed)
        self.assertEqual(self.prompt_file_of(typed).read_text(), "Fix it.")

    def test_pi_and_agy_take_their_own_session_flags(self):
        cases = (
            ("pi", [], "", "pi"),
            ("pi", [], "s1", "pi --session-id s1"),
            ("pi", ["--resume"], "s1", "pi --session s1"),
            ("agy", [], "", "agy"),
            ("agy", [], "s1", "agy --resume s1"),
            ("agy", ["--resume"], "s1", "agy --resume s1"),
        )
        for harness, flags, session, typed in cases:
            with self.subTest(harness=harness, flags=flags, session=session):
                result = self.run_dev(*flags, "--harness", harness, str(self.worktree), "w1", session)

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.typed_into_claude_pane()[-1], typed)

    def run_with_hcom(self, sessions):
        write_stub(self.bin_dir / "hcom", f"echo '{sessions}'")
        extra_env = {"HCOM_PROCESS_ID": "proc-1", "HCOM_DIR": "/hcom-store"}
        result = self.run_dev("--hcom", str(self.worktree), "w1", "", "Fix it.", extra_env=extra_env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.typed_into_claude_pane()[0], result.stderr

    def test_hcom_launches_the_lane_through_hcom_and_names_the_parent_in_the_brief(self):
        typed, _ = self.run_with_hcom(HCOM_PARENT)

        self.assertTrue(typed.startswith(f"HCOM_DIR=/hcom-store {NO_CRON} hcom claude --name my-lane -- "), typed)
        self.assertIn("hcom send @dume", self.prompt_file_of(typed).read_text())

    def test_hcom_with_no_matching_parent_starts_normally_and_says_so(self):
        typed, errors = self.run_with_hcom("[]")

        self.assertTrue(typed.startswith(f"{NO_CRON} claude --name my-lane -- "), typed)
        self.assertEqual(self.prompt_file_of(typed).read_text(), "Fix it.")
        self.assertIn("hcom unavailable", errors)

    def test_the_claude_command_is_typed_after_the_shell_prompt_shows_and_the_input_line_is_cleared(self):
        result = self.run_dev(str(self.worktree), "w1", "s1", "Fix it.")

        self.assertEqual(result.returncode, 0, result.stderr)
        calls = (self.root / "api-log").read_text().splitlines()
        claude_pane_calls = [call for call in calls if " p1" in call]
        typed = next(index for index, call in enumerate(claude_pane_calls) if call.startswith("pane send-text"))
        self.assertTrue(claude_pane_calls[typed - 2].startswith("pane wait-output"), claude_pane_calls)
        self.assertEqual(claude_pane_calls[typed - 1], "pane send-keys p1 ctrl+u")

    def test_the_prompt_file_is_removed_only_after_claude_succeeds_and_both_go_to_stdout(self):
        result = self.run_dev(str(self.worktree), "w1", "s1", "Fix it.")

        self.assertEqual(result.returncode, 0, result.stderr)
        claude_pane, claude_command = result.stdout.splitlines()
        self.assertEqual(claude_pane, "p1")
        prompt_file = self.prompt_file_of(claude_command)
        self.assertEqual(prompt_file.read_text(), "Fix it.")
        self.assertTrue(claude_command.endswith(f"&& rm -f '{prompt_file}'"), claude_command)

    def test_a_worktree_folder_with_shell_special_characters_is_typed_as_one_name_argument(self):
        folder_name = "my repo $x's"
        worktree = self.root / folder_name
        worktree.mkdir()

        result = self.run_dev(str(worktree), "w1", "s1", "Fix it.")

        self.assertEqual(result.returncode, 0, result.stderr)
        typed_words = shlex.split(result.stdout.splitlines()[1])
        self.assertEqual(typed_words[typed_words.index("--name") + 1], folder_name)

    def test_a_lane_in_a_bare_layout_is_named_for_repo_and_folder(self):
        layout = self.root / "shop"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(layout / ".bare")], check=True)
        (layout / ".git").write_text("gitdir: ./.bare\n")
        worktree = layout / "fix-cart"
        subprocess.run(["git", "-C", str(layout), "worktree", "add", "-q", "--orphan", "-b", "x", worktree], check=True)

        result = self.run_dev("--resume", str(worktree), "w1", "s1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.typed_into_claude_pane(), [f"{NO_CRON} claude --resume s1 --name shop-fix-cart"])

    def test_the_script_finds_its_library_when_run_through_a_stow_symlink(self):
        finished = run_through_stow_symlink(HERDR_DEV, self.root / "symlink-run", "/nonexistent")

        self.assertEqual(finished.returncode, 1)
        self.assertIn("herdr-dev: no such directory: /nonexistent", finished.stderr)
        self.assertNotIn("toolkit-tools.bash", finished.stderr)

    def layout_calls(self):
        """Every herdr-api call the run made, minus the commands typed into the claude pane."""
        lines = (self.root / "api-log").read_text().splitlines()
        return [line for line in lines if not line.startswith(CLAUDE_PANE_PREFIX)]

    def test_default_splits_the_claude_pane_and_starts_hunk(self):
        result = self.run_dev(str(self.worktree), "w1", "s1")

        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.layout_calls()
        self.assertIn(f"pane split p1 --direction right --ratio 0.4 --cwd {self.worktree} --no-focus", calls)
        self.assertIn("pane send-text p2 hunk-review-pane", calls)
        self.assertIn("pane focus --direction right --pane p1", calls)

    def test_only_headless_launches_mark_the_agent_command(self):
        for harness in ("claude", "pi", "agy"):
            for flags in ([], ["--headless"]):
                with self.subTest(harness=harness, flags=flags):
                    result = self.run_dev(*flags, "--harness", harness, str(self.worktree), "w1", "", "Fix it.")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(self.typed_into_claude_pane()[-1].startswith(HEADLESS + " "), bool(flags))

    def test_headless_leaves_out_the_hunk_pane(self):
        result = self.run_dev("--headless", str(self.worktree), "w1", "s1")

        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.layout_calls()
        self.assertFalse([call for call in calls if call.startswith("pane split p1 ")], calls)
        self.assertFalse([call for call in calls if "hunk-review-pane" in call], calls)
        self.assertNotIn("pane focus --direction right --pane p1", calls)
        self.assertIn("tab focus t1", calls)
        expected_command = f"{HEADLESS} {NO_CRON} claude --resume s1 --fork-session --name my-lane"
        self.assertEqual(result.stdout.splitlines(), ["p1", expected_command])

    def test_headless_under_tuios_does_not_resize_a_missing_editor_pane(self):
        result = self.run_dev("--headless", str(self.worktree), "w1", "s1", extra_env={"TUIOS_SOCKET": "/tmp/x"})

        self.assertEqual(result.returncode, 0, result.stderr)
        resizes = [call for call in self.layout_calls() if call.startswith("pane resize") and "--amount 0.1 " in call]
        self.assertFalse(resizes, resizes)
        console_resizes = [call for call in self.layout_calls() if "--amount 0.1667" in call]
        self.assertFalse(console_resizes, console_resizes)

    def test_default_under_tuios_narrows_the_claude_pane_to_forty_percent(self):
        result = self.run_dev(str(self.worktree), "w1", "s1", extra_env={"TUIOS_SOCKET": "/tmp/x"})

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("pane resize --direction left --amount 0.1 --pane p2", self.layout_calls())

    def test_default_builds_the_console_tab(self):
        result = self.run_dev(str(self.worktree), "w1", "s1")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            f"tab create --workspace w1 --label console --cwd {self.worktree} --no-focus", self.layout_calls()
        )

    def test_headless_builds_no_console_tab(self):
        result = self.run_dev("--headless", str(self.worktree), "w1", "s1")

        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.layout_calls()
        self.assertFalse([call for call in calls if call.startswith("tab create")], calls)
        self.assertFalse([call for call in calls if call.startswith("pane split")], calls)
        self.assertIn("tab focus t1", calls)

    def test_headless_and_resume_combine_in_either_order(self):
        for flags in (("--headless", "--resume"), ("--resume", "--headless")):
            with self.subTest(flags=flags):
                (self.root / "api-log").unlink(missing_ok=True)

                result = self.run_dev(*flags, str(self.worktree), "w1", "s1")

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    self.typed_into_claude_pane(), [f"{HEADLESS} {NO_CRON} claude --resume s1 --name my-lane"]
                )
                self.assertFalse([call for call in self.layout_calls() if "hunk-review-pane" in call])


if __name__ == "__main__":
    unittest.main()

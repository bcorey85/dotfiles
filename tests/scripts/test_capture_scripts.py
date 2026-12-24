"""Tests for note, bookmark and research capture commands."""

import os
import pathlib
import shutil
import subprocess
import tempfile
import time
import unittest

from stubs import copy_script_lib_modules, write_stub

DEFAULT_BIN_DIR = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin"
BIN_DIR = pathlib.Path(os.environ.get("CAPTURE_SCRIPTS_BIN_DIR", DEFAULT_BIN_DIR))
RUN_TIMEOUT_SECONDS = 20

CASES = (
    ("bookmark", ["https://example.com/page"], "bookmarks.org", "bookmark: logged to bookmarks.org, no source stub:"),
    (
        "research",
        ["why", "is", "the", "sky", "blue"],
        "questions.org",
        "research: logged to questions.org, no answer stub:",
    ),
)


class NoteTest(unittest.TestCase):
    def test_help_prints_usage_without_creating_a_journal(self):
        with tempfile.TemporaryDirectory() as vault:
            for flag in ("-h", "--help"):
                result = subprocess.run(
                    [BIN_DIR / "note", flag],
                    env=dict(os.environ, VAULT_DIR=vault),
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=RUN_TIMEOUT_SECONDS,
                )
                self.assertRegex(result.stdout, r"(?i)usage:\s+note\s+\S+")
                self.assertEqual(os.listdir(vault), [])


class CaptureTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(os.path.realpath(scratch.name))
        self.script_dir = self.root / "bin"
        self.script_dir.mkdir()
        copy_script_lib_modules(self.root, "vault-capture.bash", "vault-dir.bash", "claude-bg-log.bash")
        self.stub_dir = self.root / "stubs"
        self.stub_dir.mkdir()
        self.claude_ran = self.root / "claude-ran"
        write_stub(self.stub_dir / "claude", f"echo ran >> {self.claude_ran}")
        write_stub(self.stub_dir / "sleep", "exit 0")
        self.vault = self.root / "vault"
        # The scripts list notes/ under pipefail, so the folder has to exist.
        (self.vault / "notes").mkdir(parents=True)
        self.env = {
            **os.environ,
            "PATH": f"{self.stub_dir}{os.pathsep}{os.environ['PATH']}",
            "VAULT_DIR": str(self.vault),
            "HOME": str(self.root),
            "XDG_STATE_HOME": str(self.root / "state"),
        }

    def test_a_missing_detach_fails_naming_the_kept_capture_and_starts_no_runner(self):
        for name, args, org_file, message in CASES:
            with self.subTest(script=name):
                shutil.copy(BIN_DIR / name, self.script_dir / name)

                finished = subprocess.run(
                    [str(self.script_dir / name), *args],
                    env=self.env,
                    capture_output=True,
                    text=True,
                    timeout=RUN_TIMEOUT_SECONDS,
                )

                self.assertNotEqual(finished.returncode, 0)
                self.assertIn(message, finished.stderr)
                self.assertIn("detach missing; run install/stow", finished.stderr)
                self.assertTrue((self.vault / "org" / org_file).read_text().strip())
                self.assertFalse(self.claude_ran.exists())

    def test_the_background_claude_gets_the_prompt_in_the_vault_with_scoped_tools(self):
        shutil.copy(BIN_DIR / "detach", self.script_dir / "detach")
        args_file, cwd_file, stdin_file = (self.root / name for name in ("args", "cwd", "stdin"))
        done_file = self.root / "done"
        write_stub(
            self.stub_dir / "claude",
            f'printf "%s\\n" "$@" > {args_file}\npwd > {cwd_file}\ncat > {stdin_file}\ntouch {done_file}',
        )
        cases = (
            ("bookmark", ["https://example.com/page"], "https://example.com/page", ["WebFetch", "Write(notes/**)"]),
            ("research", ["why", "is", "it"], "why is it", ["WebFetch", "WebSearch", "Write(notes/**)"]),
        )

        for name, args, subject, tools in cases:
            with self.subTest(script=name):
                done_file.unlink(missing_ok=True)
                shutil.copy(BIN_DIR / name, self.script_dir / name)

                subprocess.run(
                    [str(self.script_dir / name), *args],
                    env=self.env,
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=RUN_TIMEOUT_SECONDS,
                )

                deadline = time.monotonic() + RUN_TIMEOUT_SECONDS
                while not done_file.exists() and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertTrue(done_file.exists(), "the background claude never finished")
                self.assertEqual(cwd_file.read_text().strip(), str(self.vault))
                self.assertIn(subject, stdin_file.read_text())
                claude_args = args_file.read_text().splitlines()
                self.assertEqual(claude_args[claude_args.index("--allowedTools") + 1 :], tools)


if __name__ == "__main__":
    unittest.main()

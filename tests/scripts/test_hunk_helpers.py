"""Tests for hunk-notes, hunk-untracked-flag and hunk-theme-leaks."""

import os
import pathlib
import subprocess
import tempfile
import unittest

from stubs import write_stub

BIN_DIR = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin"
HUNK_NOTES = BIN_DIR / "hunk-notes"
HUNK_UNTRACKED_FLAG = BIN_DIR / "hunk-untracked-flag"
HUNK_THEME_LEAKS = BIN_DIR / "hunk-theme-leaks"


class HunkHelpersTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(os.path.realpath(scratch.name))
        self.stub_dir = self.root / "stubs"
        self.stub_dir.mkdir()

    def test_hunk_notes_rejects_unknown_flag_before_clearing_comments(self):
        hunk_log = self.root / "hunk.log"
        write_stub(self.stub_dir / "hunk", f'echo "$*" >> "{hunk_log}"\nexit 0')
        env = {
            "HOME": str(self.root),
            "PATH": f"{self.stub_dir}:{BIN_DIR}:{os.environ['PATH']}",
        }
        result = subprocess.run(
            [str(HUNK_NOTES), "--help"],
            env=env,
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 2)
        self.assertFalse(hunk_log.exists())

    def test_hunk_untracked_flag_counts_from_repo_root(self):
        repo = self.root / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subdir = repo / "nested"
        subdir.mkdir()
        for i in range(205):
            (repo / f"untracked_{i}.txt").write_text("")

        result = subprocess.run(
            [str(HUNK_UNTRACKED_FLAG)],
            cwd=subdir,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "--exclude-untracked")

    def test_hunk_theme_leaks_handles_trailing_quote_paren_on_same_line(self):
        main_js = self.root / "main.js"
        main_js.write_text(
            'var a = JSON.parse(\'{"name":"test-base","tokenColors":'
            '[{"scope":"keyword.control.flow","settings":{"foreground":"#ff0000"}}]}\'); '
            "console.log('trailing)');\n"
        )
        block = '[custom_theme.syntax_scopes]\n"keyword.control" = "#00ff00"\n'
        result = subprocess.run(
            [str(HUNK_THEME_LEAKS), str(main_js), "test-base"],
            input=block,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"keyword.control.flow" = "#00ff00"', result.stdout)


if __name__ == "__main__":
    unittest.main()

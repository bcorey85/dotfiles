"""Runs agy-settings-fold against a temp HOME, a temp dotfiles tree and a stub stow.

Checks that the live settings fold into the repo copy without any HOME string, and that a HOME path outside
the permission lists stops the fold with both files untouched.
"""

import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from stubs import write_stub

AGY_SETTINGS_FOLD = pathlib.Path(
    os.environ.get(
        "AGY_SETTINGS_FOLD",
        pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin" / "agy-settings-fold",
    )
)

SETTINGS_PATH = pathlib.Path(".gemini") / "antigravity-cli" / "settings.json"


class AgySettingsFoldTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = self.tmp / "home"
        self.dotfiles = self.tmp / "dotfiles"
        self.bin_dir = self.tmp / "stubs"
        self.stow_log = self.tmp / "stow.log"
        self.live_file = self.home / SETTINGS_PATH
        self.repo_file = self.dotfiles / "gemini" / SETTINGS_PATH
        script_dir = self.dotfiles / "scripts" / ".local" / "bin"
        for folder in (self.live_file.parent, self.repo_file.parent, script_dir, self.bin_dir):
            folder.mkdir(parents=True)
        self.script = script_dir / "agy-settings-fold"
        shutil.copy(AGY_SETTINGS_FOLD, self.script)
        write_stub(self.bin_dir / "stow", f'echo "$@" >> "{self.stow_log}"')

    def run_fold(self):
        env = dict(os.environ, HOME=str(self.home), PATH=f"{self.bin_dir}:{os.environ['PATH']}")
        return subprocess.run([str(self.script)], env=env, capture_output=True, text=True)

    def test_fold_merges_and_drops_home_entries(self):
        self.repo_file.write_text(json.dumps({"permissions": {"allow": ["a"]}}))
        live = {
            "permissions": {"allow": ["b", f"{self.home}/x rule"]},
            "trustedWorkspaces": {str(self.tmp): True},
        }
        self.live_file.write_text(json.dumps(live))

        result = self.run_fold()

        self.assertEqual(result.returncode, 0, result.stderr)
        repo_text = self.repo_file.read_text()
        folded = json.loads(repo_text)
        self.assertEqual(folded["permissions"]["allow"], ["a", "b"])
        self.assertNotIn("trustedWorkspaces", folded)
        self.assertNotIn(str(self.home), repo_text)
        self.assertFalse(self.live_file.exists())
        backups = list(self.live_file.parent.glob("settings.json.backup.*"))
        self.assertEqual(len(backups), 1)
        self.assertIn("-R gemini", self.stow_log.read_text())

    def test_home_path_outside_permissions_stops_the_fold(self):
        self.repo_file.write_text(json.dumps({"permissions": {"allow": ["a"]}}))
        before = self.repo_file.read_bytes()
        live = {"statusLine": {"command": f"bash {self.home}/.gemini/statusline.sh"}}
        self.live_file.write_text(json.dumps(live))

        result = self.run_fold()

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.repo_file.read_bytes(), before)
        self.assertTrue(self.live_file.is_file())
        self.assertFalse(self.stow_log.exists())


if __name__ == "__main__":
    unittest.main()

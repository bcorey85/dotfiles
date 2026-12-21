"""Tests for theme-mode, hunk-notes, hunk-untracked-flag, and hunk-theme-leaks."""

import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from stubs import write_stub

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
BIN_DIR = REPO_ROOT / "scripts" / ".local" / "bin"
DATA_DIR = REPO_ROOT / "scripts" / ".local" / "share" / "theme-mode"
THEME_MODE = BIN_DIR / "theme-mode"
HUNK_NOTES = BIN_DIR / "hunk-notes"
HUNK_UNTRACKED_FLAG = BIN_DIR / "hunk-untracked-flag"
HUNK_THEME_LEAKS = BIN_DIR / "hunk-theme-leaks"


class ThemeModeTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(os.path.realpath(scratch.name))
        self.home = self.root / "home"
        self.home.mkdir()
        self.stub_dir = self.root / "stubs"
        self.stub_dir.mkdir()
        # Prevent pkill/herdr/tuios/hunk from touching the real host environment.
        for name in ("pkill", "herdr", "tuios", "hunk", "mise"):
            write_stub(self.stub_dir / name, "exit 1")
        self.env = {
            "HOME": str(self.home),
            "PATH": f"{self.stub_dir}:{BIN_DIR}:{os.environ['PATH']}",
        }

    def run_theme_mode(self, *args, **extra_env):
        env = {**self.env, **extra_env}
        return subprocess.run(
            [str(THEME_MODE), *args],
            env=env,
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_fresh_machine_without_cache_applies_default_and_toggles(self):
        status = self.run_theme_mode("status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertEqual(status.stdout.strip(), "dredge dark")

        toggled = self.run_theme_mode("toggle")
        self.assertEqual(toggled.returncode, 0, toggled.stderr)
        self.assertEqual(toggled.stdout.strip(), "dredge light")

    def test_preserves_claude_settings_symlink(self):
        real_dir = self.root / "stowed_claude"
        real_dir.mkdir()
        real_settings = real_dir / "settings.json"
        real_settings.write_text('{"keep": true}\n')
        (self.home / ".claude").mkdir()
        settings_link = self.home / ".claude" / "settings.json"
        settings_link.symlink_to(real_settings)

        result = self.run_theme_mode("use", "edge", "light")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(settings_link.is_symlink())
        data = json.loads(real_settings.read_text())
        self.assertEqual(data["theme"], "custom:active")
        self.assertTrue(data["keep"])

    def test_hunk_config_preserves_table_keys_and_unclosed_marker(self):
        hunk_cfg = self.home / ".config" / "hunk" / "config.toml"
        hunk_cfg.parent.mkdir(parents=True)
        hunk_cfg.write_text(
            '[vcs]\ntheme = "keep-me"\n'
            "# >>> theme-mode custom_theme (do not edit inside markers)\n"
            "[pager]\nkeep_after_unclosed = true\n"
        )

        result = self.run_theme_mode("use", "edge", "light")
        self.assertEqual(result.returncode, 0, result.stderr)
        text = hunk_cfg.read_text()
        self.assertTrue(
            text.startswith('theme = "custom"\ntransparent_background = false\n[vcs]\ntheme = "keep-me"\n'),
            text[:200],
        )
        self.assertIn("keep_after_unclosed = true", text)

    def test_rejects_regex_family_and_ignores_palette_env_vars(self):
        regex_result = self.run_theme_mode("use", ".*")
        self.assertEqual(regex_result.returncode, 2)

        leaked_env = {
            "key": "#badenv",
            "cmt": "#badcmt",
            "addWord": "#badadd",
            "remWord": "#badrem",
            "cls": "#badcls",
        }
        result = self.run_theme_mode("use", "edge", "light", **leaked_env)
        self.assertEqual(result.returncode, 0, result.stderr)
        hunk_text = (self.home / ".config" / "hunk" / "config.toml").read_text()
        for bad in leaked_env.values():
            self.assertNotIn(bad, hunk_text)

    def test_adding_one_palette_file_drives_all_nine_consumers(self):
        custom_data = self.root / "data"
        shutil.copytree(DATA_DIR / "templates", custom_data / "templates")
        (custom_data / "palettes").mkdir(parents=True)
        dredge = json.loads((DATA_DIR / "palettes" / "dredge.json").read_text())
        dredge["dark"]["ghostty"] = {
            "colors": [
                "palette = 0=#111111",
                "palette = 6=#22aaaa",
                "background = #101010",
                "foreground = #eeeeee",
                "cursor-color = #ffffff",
            ]
        }
        dredge["dark"]["quickshell"]["bg"] = "#101010"
        dredge["dark"]["starship"]["bg"] = "#101010"
        dredge["dark"]["herdr"]["accent"] = "#22aaaa"
        dredge["dark"]["hunk"]["chrome"]["bg"] = "#101010"
        dredge["dark"]["nvim"]["scheme"] = "acme-dark"
        (custom_data / "palettes" / "acme.json").write_text(json.dumps(dredge))

        write_stub(self.stub_dir / "tuios", "exit 0")
        (self.home / ".config" / "herdr").mkdir(parents=True)
        shutil.copy(
            REPO_ROOT / "herdr" / ".config" / "herdr" / "config.toml.template",
            self.home / ".config" / "herdr" / "config.toml.template",
        )
        shutil.copy(
            REPO_ROOT / "starship" / ".config" / "starship.toml.template",
            self.home / ".config" / "starship.toml.template",
        )
        (self.home / ".claude").mkdir()
        (self.home / ".claude" / "settings.json").write_text("{}\n")

        listed = self.run_theme_mode("list", THEME_MODE_DATA_DIR=str(custom_data))
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(listed.stdout.strip().splitlines(), ["acme"])

        applied = self.run_theme_mode("use", "acme", "dark", THEME_MODE_DATA_DIR=str(custom_data))
        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertEqual(applied.stdout.strip(), "acme dark")

        # 1. nvim
        nvim_data = json.loads((self.home / ".cache" / "theme-nvim.json").read_text())
        self.assertEqual(nvim_data["scheme"], "acme-dark")
        # 2. quickshell
        qs_data = json.loads((self.home / ".cache" / "theme-quickshell.json").read_text())
        self.assertEqual(qs_data["family"], "acme")
        self.assertEqual(qs_data["bg"], "#101010")
        # 3. ghostty
        ghostty_conf = (self.home / ".config" / "ghostty" / "theme-switch.conf").read_text()
        self.assertIn("config-file = ", ghostty_conf)
        # 4. tuios
        tuios_data = json.loads((self.home / ".config" / "tuios" / "themes" / "theme-mode.json").read_text())
        self.assertEqual(tuios_data["bg"], "#101010")
        # 5. claude
        claude_active = json.loads((self.home / ".claude" / "themes" / "active.json").read_text())
        self.assertEqual(claude_active["name"], "Active (acme dark)")
        # 6. herdr
        herdr_cfg = (self.home / ".config" / "herdr" / "config.toml").read_text()
        self.assertIn('accent      = "#22aaaa"', herdr_cfg)
        # 7. starship
        starship_cfg = (self.home / ".config" / "starship.toml").read_text()
        self.assertIn('palette = "acme-dark"', starship_cfg)
        self.assertIn("[palettes.acme-dark]", starship_cfg)
        self.assertIn('bg = "#101010"', starship_cfg)
        # 8. hunk
        hunk_cfg = (self.home / ".config" / "hunk" / "config.toml").read_text()
        self.assertIn('background       = "#101010"', hunk_cfg)
        # 9. delta
        delta_cfg = (self.home / ".config" / "delta" / "theme.gitconfig").read_text()
        self.assertIn("dark = true", delta_cfg)
        self.assertIn("plus-style =", delta_cfg)

    def test_single_consumer_subcommands_render_without_switching_state(self):
        (self.home / ".cache").mkdir()
        (self.home / ".cache" / "theme-family").write_text("edge\n")
        (self.home / ".cache" / "theme-mode").write_text("light\n")
        (self.home / ".config").mkdir()
        shutil.copy(
            REPO_ROOT / "starship" / ".config" / "starship.toml.template",
            self.home / ".config" / "starship.toml.template",
        )
        for subcmd in ("starship", "nvim", "quickshell"):
            res = self.run_theme_mode(subcmd)
            self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn('palette = "edge-light"', (self.home / ".config" / "starship.toml").read_text())
        self.assertEqual(json.loads((self.home / ".cache" / "theme-nvim.json").read_text())["family"], "edge")
        self.assertEqual(json.loads((self.home / ".cache" / "theme-quickshell.json").read_text())["mode"], "light")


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

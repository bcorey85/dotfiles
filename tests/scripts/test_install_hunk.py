"""Checks for install/hunk's extension step: hunk loads the repo's extensions through [extensions] paths in
~/.config/hunk/config.toml, never through a stowed symlink."""

import os
import pathlib
import subprocess
import tempfile
import unittest

import toolkit_paths  # noqa: F401  (guards the real review row files for every test process)

DOTFILES_DIR = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = DOTFILES_DIR / "install" / "hunk"
EXTENSIONS_DIR = (DOTFILES_DIR / "hunk" / ".config" / "hunk" / "extensions").resolve()
OTHER_ENTRY = "/somewhere/else"
FAKE_MISE = "#!/bin/sh\nexit 0\n"


class InstallHunkExtensionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name).resolve()
        self.home = root / "home"
        self.config_dir = self.home / ".config" / "hunk"
        self.config_file = self.config_dir / "config.toml"
        self.link = self.config_dir / "extensions"
        self.home.mkdir()
        bin_dir = root / "bin"
        bin_dir.mkdir()
        fake_mise = bin_dir / "mise"
        fake_mise.write_text(FAKE_MISE)
        fake_mise.chmod(0o755)
        self.path = f"{bin_dir}:{os.environ['PATH']}"
        self.root = root

    def run_install(self):
        environment = {"PATH": self.path, "HOME": str(self.home)}
        finished = subprocess.run([str(SCRIPT)], capture_output=True, text=True, env=environment)
        self.assertEqual(finished.returncode, 0, finished.stdout + finished.stderr)
        return finished

    def write_config(self, text):
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.config_file.write_text(text)

    def config_text(self):
        return self.config_file.read_text()

    def test_missing_config_is_created(self):
        self.run_install()

        self.assertEqual(self.config_text(), f'[extensions]\npaths = ["{EXTENSIONS_DIR}"]\n')

    def test_table_is_added_after_other_tables(self):
        self.write_config('theme = "x"\n\n[custom_theme]\nbg = "#000"\n')

        self.run_install()

        expected = f'theme = "x"\n\n[custom_theme]\nbg = "#000"\n\n[extensions]\npaths = ["{EXTENSIONS_DIR}"]\n'
        self.assertEqual(self.config_text(), expected)

    def test_existing_table_without_paths_gets_paths(self):
        self.write_config("[extensions]\nenabled = true\n\n[other]\na = 1\n")

        self.run_install()

        expected = f'[extensions]\npaths = ["{EXTENSIONS_DIR}"]\nenabled = true\n\n[other]\na = 1\n'
        self.assertEqual(self.config_text(), expected)

    def test_existing_paths_keep_other_entries(self):
        self.write_config(f'[extensions]\npaths = ["{OTHER_ENTRY}"] # mine\n')

        self.run_install()

        expected = f'[extensions]\npaths = ["{OTHER_ENTRY}", "{EXTENSIONS_DIR}"] # mine\n'
        self.assertEqual(self.config_text(), expected)

    def test_stale_checkout_entry_is_replaced(self):
        stale = "/old/place/hunk/.config/hunk/extensions"
        self.write_config(f"[extensions]\npaths = ['{OTHER_ENTRY}', \"{stale}\"]\n")

        self.run_install()

        expected = f"[extensions]\npaths = ['{OTHER_ENTRY}', \"{EXTENSIONS_DIR}\"]\n"
        self.assertEqual(self.config_text(), expected)

    def test_second_run_changes_nothing(self):
        self.write_config("[a]\nb = 1\n")
        self.run_install()
        first = self.config_text()

        self.run_install()

        self.assertEqual(self.config_text(), first)
        self.assertEqual(first.count("[extensions]"), 1)

    def test_unsafe_shape_is_left_untouched(self):
        unsafe_shapes = {
            "multi-line paths": f'[extensions]\npaths = [\n  "{OTHER_ENTRY}",\n]\n',
            "two extensions tables": "[extensions]\na = 1\n\n[extensions]\nb = 2\n",
            "quoted header": '["extensions"]\na = 1\n',
            "dotted top-level key": 'extensions.paths = ["/x"]\n',
            "duplicate paths keys": '[extensions]\npaths = ["/x"]\npaths = ["/y"]\n',
        }
        for label, original in unsafe_shapes.items():
            with self.subTest(label):
                self.write_config(original)

                finished = self.run_install()

                self.assertEqual(self.config_text(), original)
                self.assertIn("not configured", finished.stdout)

    def test_folded_config_dir_link_becomes_a_real_directory(self):
        repo_config_dir = EXTENSIONS_DIR.parent
        config_in_repo = repo_config_dir / "config.toml"
        self.assertFalse(config_in_repo.exists())
        self.config_dir.parent.mkdir(parents=True)
        self.config_dir.symlink_to(repo_config_dir)

        self.run_install()

        self.assertFalse(self.config_dir.is_symlink())
        self.assertTrue(self.config_file.exists())
        self.assertFalse(config_in_repo.exists())

    def test_link_into_the_repo_is_removed(self):
        self.config_dir.mkdir(parents=True)
        self.link.symlink_to(os.path.relpath(EXTENSIONS_DIR, self.config_dir))

        self.run_install()

        self.assertFalse(self.link.is_symlink())
        self.assertFalse(self.link.exists())

    def test_real_directory_is_untouched(self):
        self.link.mkdir(parents=True)
        (self.link / "mine.ts").write_text("x")

        self.run_install()

        self.assertTrue((self.link / "mine.ts").exists())

    def test_foreign_link_is_untouched(self):
        foreign = self.root / "foreign"
        foreign.mkdir()
        self.config_dir.mkdir(parents=True)
        self.link.symlink_to(foreign)

        self.run_install()

        self.assertTrue(self.link.is_symlink())


if __name__ == "__main__":
    unittest.main()

"""Checks for lib/hunk_keybindings.py: a hunk key set on one machine reaches the others through the repo."""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

import toolkit_paths  # noqa: F401  (guards the real review row files for every test process)

DOTFILES_DIR = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = DOTFILES_DIR / "scripts" / ".local" / "lib" / "hunk_keybindings.py"
SHARED_TEXT = '# shared\n[keybindings]\n"a.one" = "f"\n"b.two" = ["g", "-"]\n'
SHARED_KEYS = {"a.one": "f", "b.two": ["g", "-"]}
THEME_BLOCK = '# >>> theme-mode custom_theme\n[custom_theme]\nbase = "dark"\n# <<< theme-mode custom_theme\n'


class Machine:
    """One machine: its own copy of the shared file, its config and its state."""

    def __init__(self, root, config_text=""):
        self.home = root
        self.shared = root / "keybindings.toml"
        self.config = root / ".config" / "hunk" / "config.toml"
        self.config.parent.mkdir(parents=True)
        self.shared.write_text(SHARED_TEXT)
        self.config.write_text(config_text)

    def sync(self):
        environment = {"PATH": os.environ["PATH"], "HOME": str(self.home)}
        command = [sys.executable, str(SCRIPT), "--shared", str(self.shared)]
        return subprocess.run(command, capture_output=True, text=True, env=environment)

    def local_keys(self):
        return tomllib.loads(self.config.read_text()).get("keybindings")

    def shared_keys(self):
        return tomllib.loads(self.shared.read_text())["keybindings"]


class HunkKeybindingsTest(unittest.TestCase):
    def machine(self, config_text=""):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        return Machine(pathlib.Path(scratch.name).resolve(), config_text)

    def test_a_key_added_on_one_machine_reaches_another(self):
        first, second = self.machine(), self.machine()
        first.sync()
        second.sync()
        first.config.write_text(first.config.read_text() + '"c.new" = "H"\n')

        finished = first.sync()
        shutil.copy(first.shared, second.shared)
        second.sync()

        self.assertIn("commit and push", finished.stderr)
        self.assertEqual(second.local_keys(), {**SHARED_KEYS, "c.new": "H"})

    def test_a_changed_and_a_removed_key_reach_the_shared_file(self):
        machine = self.machine()
        machine.sync()
        machine.config.write_text('[keybindings]\n"a.one" = false\n')

        machine.sync()

        self.assertEqual(machine.shared_keys(), {"a.one": False})

    def test_a_pulled_change_replaces_the_local_keys(self):
        machine = self.machine()
        machine.sync()
        machine.shared.write_text('[keybindings]\n"a.one" = "x"\n')

        machine.sync()

        self.assertEqual(machine.local_keys(), {"a.one": "x"})

    def test_a_first_run_joins_both_and_names_the_local_key_it_drops(self):
        machine = self.machine('[keybindings]\n"a.one" = "z"\n"c.new" = "h"\n')

        finished = machine.sync()

        self.assertEqual(machine.local_keys(), {**SHARED_KEYS, "c.new": "h"})
        self.assertEqual(machine.shared_keys(), machine.local_keys())
        self.assertIn('a.one: "z" here gave way to the shared "f"', finished.stderr)

    def test_a_config_that_lost_its_table_gets_it_back(self):
        machine = self.machine()
        machine.sync()
        machine.config.write_text('theme = "x"\n')

        machine.sync()

        self.assertEqual(machine.shared.read_text(), SHARED_TEXT)
        self.assertEqual(machine.local_keys(), SHARED_KEYS)

    def test_the_rest_of_the_config_stays(self):
        top = 'theme = "custom"\n\n[keybindings]\n# mine\n'
        machine = self.machine(f'{top}"a.one" = "z"\n{THEME_BLOCK}')

        machine.sync()

        self.assertEqual(machine.config.read_text(), f'{top}"a.one" = "f"\n"b.two" = ["g", "-"]\n{THEME_BLOCK}')

    def test_a_new_table_goes_above_the_theme_block(self):
        machine = self.machine(f'theme = "custom"\n{THEME_BLOCK}')

        machine.sync()

        self.assertTrue(machine.config.read_text().endswith(f'"b.two" = ["g", "-"]\n{THEME_BLOCK}'))

    def test_a_second_run_writes_and_prints_nothing(self):
        machine = self.machine()
        machine.sync()
        written = [path.stat().st_mtime_ns for path in (machine.config, machine.shared)]

        finished = machine.sync()

        self.assertEqual([path.stat().st_mtime_ns for path in (machine.config, machine.shared)], written)
        self.assertEqual((finished.returncode, finished.stderr), (0, ""))

    def test_a_config_it_cannot_edit_is_left_alone(self):
        for config_text in ("not toml [", '["keybindings"]\n"a.one" = "z"\n', '[keybindings.a]\none = "z"\n'):
            with self.subTest(config_text):
                machine = self.machine(config_text)

                finished = machine.sync()

                self.assertEqual(finished.returncode, 1)
                self.assertEqual(machine.config.read_text(), config_text)
                self.assertEqual(machine.shared.read_text(), SHARED_TEXT)


if __name__ == "__main__":
    unittest.main()

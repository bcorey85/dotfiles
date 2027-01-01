"""A zsh that ssh starts for one command finds the tools in ~/.local/bin, and finds them once."""

import shutil
import subprocess
import tempfile
import unittest

import toolkit_paths

SSH_PATH = "/usr/local/bin:/usr/bin:/bin"


@unittest.skipUnless(shutil.which("zsh"), "zsh is not installed")
class ZshenvPathTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name

    def path_of_command_shell(self, path):
        env = {"HOME": self.home, "ZDOTDIR": str(toolkit_paths.ZSHENV_DIR), "PATH": path}
        zsh = shutil.which("zsh")
        done = subprocess.run([zsh, "-c", 'print -r -- "$PATH"'], env=env, capture_output=True, text=True)
        return done.stdout.strip()

    def test_ssh_command_shell_gets_local_bin_first(self):
        self.assertEqual(self.path_of_command_shell(SSH_PATH), f"{self.home}/.local/bin:{SSH_PATH}")

    def test_path_that_has_local_bin_stays_as_it_is(self):
        path = f"{SSH_PATH}:{self.home}/.local/bin"
        self.assertEqual(self.path_of_command_shell(path), path)


if __name__ == "__main__":
    unittest.main()

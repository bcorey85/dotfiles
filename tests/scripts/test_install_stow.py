"""install/stow --uninstall removes the tests.slice link, from agent-toolkit or from the older dotfiles copy."""

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

import toolkit_paths

INSTALL = toolkit_paths.REPO_ROOT / "install"
UNIT = pathlib.Path(".config") / "systemd" / "user" / "tests.slice"
# Neither stub touches the machine: stow records its arguments, and systemctl fails as it does with no user manager.
FAKE_STOW = '#!/bin/sh\necho "$@" >> "$HOME/stow-calls"\n'
FAKE_SYSTEMCTL = "#!/bin/sh\nexit 1\n"


class UninstallTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = pathlib.Path(tmp.name).resolve()
        self.dotfiles = self.home / "dotfiles"
        self.toolkit = self.dotfiles / "agent-toolkit"
        self.link = self.home / UNIT
        self.link.parent.mkdir(parents=True)
        self.toolkit.mkdir(parents=True)
        (self.toolkit / ".git").write_text("gitdir: elsewhere\n")
        shutil.copytree(INSTALL / "lib", self.dotfiles / "install" / "lib")
        shutil.copy2(INSTALL / "stow", self.dotfiles / "install" / "stow")
        self.stubs = self.home / "stubs"
        self.stubs.mkdir()
        for name, text in (("stow", FAKE_STOW), ("systemctl", FAKE_SYSTEMCTL)):
            stub = self.stubs / name
            stub.write_text(text)
            stub.chmod(0o755)

    def uninstall(self):
        """The packages the toolkit's stow call was given."""
        env = {"HOME": str(self.home), "PATH": f"{self.stubs}:{os.environ['PATH']}"}
        finished = subprocess.run(
            [str(self.dotfiles / "install" / "stow"), "--uninstall", "arch"], env=env, text=True, capture_output=True
        )
        self.assertEqual(0, finished.returncode, finished.stdout + finished.stderr)
        toolkit_call = (self.home / "stow-calls").read_text().splitlines()[0]
        return toolkit_call.split(" -D ")[1].split()

    def test_the_toolkit_unit_and_an_old_link_both_go(self):
        (self.toolkit / "systemd").mkdir()
        self.link.symlink_to(f"../../../dotfiles/systemd/{UNIT}")

        packages = self.uninstall()

        self.assertIn("systemd", packages)
        self.assertFalse(os.path.lexists(self.link))

    def test_an_older_toolkit_pin_still_uninstalls_and_a_real_file_stays(self):
        self.link.write_text("[Slice]\n")

        packages = self.uninstall()

        self.assertNotIn("systemd", packages)
        self.assertEqual("[Slice]\n", self.link.read_text())


if __name__ == "__main__":
    unittest.main()

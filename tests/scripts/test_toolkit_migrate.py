"""install/toolkit-migrate moves old package-dir state into agent-toolkit and sweeps the links left behind."""

import hashlib
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

import toolkit_paths

MIGRATE = toolkit_paths.REPO_ROOT / "install" / "toolkit-migrate"
REAL_AUTH = '{"token": "real-credential"}\n'


def run(args, cwd, env, check=True):
    return subprocess.run(
        args, cwd=cwd, env=env, check=check, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )


def write(path, text, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)


def snapshot(root):
    """Path, type, link text and content hash of everything under root."""
    entries = {}
    for current, dirnames, filenames in os.walk(root):
        for name in dirnames + filenames:
            path = pathlib.Path(current) / name
            relative = str(path.relative_to(root))
            if path.is_symlink():
                entries[relative] = ("link", os.readlink(path))
            elif path.is_dir():
                entries[relative] = ("dir", "")
            else:
                entries[relative] = ("file", hashlib.sha256(path.read_bytes()).hexdigest())
    return entries


class ToolkitMigrateFixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = pathlib.Path(tmp.name).resolve()
        self.dotfiles = self.home / "dotfiles"
        self.toolkit = self.dotfiles / "agent-toolkit"
        self.git_env = {
            "HOME": str(self.home),
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
            "PATH": os.environ["PATH"],
        }
        self.build_dotfiles()
        self.build_toolkit()
        self.build_old_state()
        self.build_home_links()

    def git(self, cwd, *args):
        return run(["git", *args], cwd, self.git_env)

    def build_dotfiles(self):
        self.dotfiles.mkdir()
        self.git(self.dotfiles, "init", "-q", "-b", "master")
        write(self.dotfiles / "scripts" / ".local" / "bin" / "host-tool", "#!/bin/sh\n", 0o755)
        write(self.dotfiles / "install" / "toolkit-migrate", MIGRATE.read_text(), 0o755)
        shutil.copytree(MIGRATE.parent / "lib", self.dotfiles / "install" / "lib")
        self.git(self.dotfiles, "add", "install", "scripts")
        self.git(self.dotfiles, "commit", "-q", "-m", "base")

    def build_toolkit(self):
        self.toolkit.mkdir()
        self.git(self.toolkit, "init", "-q", "-b", "master")
        write(self.toolkit / "claude" / ".claude" / "CLAUDE.md", "rules\n")
        write(self.toolkit / "gemini" / ".gemini" / "statusline.sh", "#!/bin/sh\n", 0o755)
        write(self.toolkit / "gemini" / ".gemini" / "config" / "hooks" / "claude-security-adapter.py", "pass\n")
        write(self.toolkit / "pi" / ".pi" / "agent" / "settings.json", "{}\n")
        write(self.toolkit / "scripts" / ".local" / "bin" / "agent-cost", "#!/bin/sh\n", 0o755)
        self.git(self.toolkit, "add", ".")
        self.git(self.toolkit, "commit", "-q", "-m", "base")
        write(self.toolkit / "pi" / ".pi" / "agent" / "auth.json", "{}\n")
        write(self.toolkit / "claude" / ".claude" / "history.jsonl", "toolkit history\n")

    def build_old_state(self):
        old_claude = self.dotfiles / "claude" / ".claude"
        write(old_claude / "CLAUDE.local.md", "local rules\n")
        write(old_claude / "projects" / "p" / "s.jsonl", "session\n")
        write(old_claude / "history.jsonl", "old history\n")
        write(old_claude / "scripts" / "__pycache__" / "x.pyc", "bytecode")
        old_pi = self.dotfiles / "pi" / ".pi" / "agent"
        write(old_pi / "auth.json", REAL_AUTH)
        write(old_pi / "bin" / "pi", "#!/bin/sh\necho pi\n", 0o755)

    def build_home_links(self):
        (self.home / ".claude").symlink_to("dotfiles/claude/.claude")
        (self.home / ".pi").symlink_to("dotfiles/pi/.pi")
        gemini = self.home / ".gemini"
        hooks = gemini / "config" / "hooks"
        hooks.mkdir(parents=True)
        (gemini / "statusline.sh").symlink_to("../dotfiles/gemini/.gemini/statusline.sh")
        (hooks / "claude-security-adapter.py").symlink_to(
            "../../../dotfiles/gemini/.gemini/config/hooks/claude-security-adapter.py"
        )
        bin_dir = self.home / ".local" / "bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "pi").symlink_to(self.home / ".pi" / "agent" / "bin" / "pi")
        (bin_dir / "host-tool").symlink_to("../../dotfiles/scripts/.local/bin/host-tool")
        dangling_script = bin_dir / "agent-cost"
        dangling_script.symlink_to("../../dotfiles/scripts/.local/bin/agent-cost")
        self.stale_links = [
            self.home / ".claude",
            self.home / ".pi",
            gemini / "statusline.sh",
            hooks / "claude-security-adapter.py",
            dangling_script,
        ]
        self.kept_links = {link: os.readlink(link) for link in (bin_dir / "pi", bin_dir / "host-tool")}

    def migrate(self):
        env = {"HOME": str(self.home), "PATH": os.environ["PATH"]}
        return run([str(self.dotfiles / "install" / "toolkit-migrate")], self.home, env, check=False)


class ToolkitMigrateTest(ToolkitMigrateFixture):
    def test_a_pre_cutover_home_keeps_its_state_and_links_and_a_second_run_changes_nothing(self):
        first = self.migrate()

        self.assertEqual(0, first.returncode, first.stdout)
        toolkit_claude = self.toolkit / "claude" / ".claude"
        self.assertEqual("local rules\n", (toolkit_claude / "CLAUDE.local.md").read_text())
        self.assertEqual("session\n", (toolkit_claude / "projects" / "p" / "s.jsonl").read_text())
        self.assertEqual(REAL_AUTH, (self.toolkit / "pi" / ".pi" / "agent" / "auth.json").read_text())
        moved_pi = self.toolkit / "pi" / ".pi" / "agent" / "bin" / "pi"
        self.assertTrue(os.access(moved_pi, os.X_OK), f"{moved_pi} should exist and be executable")
        old_pi = self.dotfiles / "pi" / ".pi" / "agent" / "bin" / "pi"
        self.assertFalse(os.path.lexists(old_pi), f"{old_pi} should be gone")
        self.assertEqual("old history\n", (self.dotfiles / "claude" / ".claude" / "history.jsonl").read_text())
        self.assertEqual("toolkit history\n", (toolkit_claude / "history.jsonl").read_text())
        left_pycache = list((self.dotfiles / "claude").rglob("__pycache__"))
        self.assertEqual([], left_pycache)
        for link in self.stale_links:
            self.assertFalse(os.path.lexists(link), f"{link} should be gone")
        for link, text in self.kept_links.items():
            self.assertEqual(text, os.readlink(link))

        before = snapshot(self.home)
        second = self.migrate()

        self.assertEqual(0, second.returncode, second.stdout)
        self.assertEqual(before, snapshot(self.home))


class TestsSliceLinkTest(ToolkitMigrateFixture):
    """The tests.slice link into dotfiles goes only once agent-toolkit holds the unit."""

    UNIT = pathlib.Path(".config") / "systemd" / "user" / "tests.slice"
    OLD_LINK = "../../../dotfiles/systemd/.config/systemd/user/tests.slice"

    def setUp(self):
        super().setUp()
        self.units = (self.home / self.UNIT).parent
        self.units.mkdir(parents=True)
        self.link = self.home / self.UNIT

    def give_toolkit_the_unit(self):
        write(self.toolkit / "systemd" / self.UNIT, "[Slice]\n")

    def assert_migrate_changes_no_unit(self):
        before = snapshot(self.units)
        finished = self.migrate()
        self.assertEqual(0, finished.returncode, finished.stdout)
        self.assertEqual(before, snapshot(self.units))

    def test_the_old_link_goes_whether_or_not_it_dangles_and_other_units_stay(self):
        self.give_toolkit_the_unit()
        write(self.units / "other.service", "[Service]\n")
        other_link = self.units / "other.slice"
        other_link.symlink_to("../../../dotfiles/systemd/.config/systemd/user/other.slice")
        for dangles in (True, False):
            with self.subTest(dangles=dangles):
                if not dangles:
                    write(self.dotfiles / "systemd" / self.UNIT, "[Slice]\n")
                self.link.symlink_to(self.OLD_LINK)

                finished = self.migrate()

                self.assertEqual(0, finished.returncode, finished.stdout)
                self.assertFalse(os.path.lexists(self.link), finished.stdout)
                self.assertEqual({"other.service", "other.slice"}, set(snapshot(self.units)))

    def test_an_older_toolkit_pin_keeps_the_old_link(self):
        self.link.symlink_to(self.OLD_LINK)

        self.assert_migrate_changes_no_unit()

    def test_a_real_file_or_a_custom_link_stays(self):
        self.give_toolkit_the_unit()
        write(self.link, "[Slice]\nMemoryMax=4G\n")
        self.assert_migrate_changes_no_unit()

        self.link.unlink()
        self.link.symlink_to(self.home / "my-units" / "tests.slice")
        self.assert_migrate_changes_no_unit()


if __name__ == "__main__":
    unittest.main()

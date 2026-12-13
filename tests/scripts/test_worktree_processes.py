"""Checks for scripts/.local/lib/worktree_processes.py's bg-spare marking and the prune holder check."""
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

LIB_FOLDER = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "lib"
sys.path.insert(0, str(LIB_FOLDER))
import worktree_processes  # noqa: E402
import worktree_prune_eval  # noqa: E402


class BgSpareTest(unittest.TestCase):
    def spawn_sleeper(self, cwd, *extra_args):
        holder = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)", *extra_args], cwd=str(cwd))
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        return holder

    def test_a_bg_spare_process_is_marked_and_a_plain_one_is_not(self):
        if not worktree_processes.proc_is_usable():
            self.skipTest("no /proc")
        with tempfile.TemporaryDirectory() as folder:
            spare = self.spawn_sleeper(folder, "--bg-spare")
            plain = self.spawn_sleeper(folder)
            found = {proc.pid: proc for proc in worktree_processes.read_processes()}
            self.assertTrue(found[spare.pid].bg_spare)
            self.assertFalse(found[plain.pid].bg_spare)

    def test_the_wait_ignores_bg_spare_holders(self):
        with tempfile.TemporaryDirectory() as folder:
            spare = worktree_processes.Process(4242, "claude", folder, True)
            with mock.patch.object(worktree_processes, "read_processes", return_value=[spare]), \
                    mock.patch.object(worktree_processes.time, "sleep", side_effect=AssertionError("slept")):
                worktree_processes.wait_for_processes_to_leave(folder, 60)

    def test_check_process_ignores_bg_spare_holders(self):
        with tempfile.TemporaryDirectory() as folder:
            tree = worktree_prune_eval.Worktree(path=folder)
            spare_world = types.SimpleNamespace(
                processes=[worktree_processes.Process(4242, "claude", folder, True)])
            self.assertIsNone(worktree_prune_eval.check_process(None, spare_world, tree))
            live_world = types.SimpleNamespace(
                processes=[worktree_processes.Process(4242, "claude", folder, False)])
            self.assertIsNotNone(worktree_prune_eval.check_process(None, live_world, tree))


if __name__ == "__main__":
    unittest.main()

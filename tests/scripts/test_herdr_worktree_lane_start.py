"""Runs herdr-worktree for the lane-start cases that need their own setup: the pnpm install found through the default
mise shims folder, and the lane sweep found through a stow symlink.
"""
import shutil
import unittest

import test_herdr_worktree as base
from stubs import copy_sourced_libs, write_stub


class HerdrWorktreeLaneStartTest(base.HerdrWorktreeTest):
    def test_pnpm_found_only_in_the_default_mise_shims_folder_still_installs(self):
        installs = self.root / "installs"
        shims_dir = self.root / ".local" / "share" / "mise" / "shims"
        shims_dir.mkdir(parents=True)
        write_stub(shims_dir / "pnpm", f'echo "$PWD pnpm $*" >> {installs}')
        self.commit_lockfiles("pnpm-lock.yaml")

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        worktree = self.root / "repo-new-thing"
        self.assertEqual(installs.read_text().splitlines(), [f"{worktree} pnpm install --frozen-lockfile"])

    def test_the_lane_sweep_is_found_from_the_scripts_real_path_when_run_through_a_stow_symlink(self):
        real_bin = self.root / "dotfiles" / "scripts" / ".local" / "bin"
        real_bin.mkdir(parents=True)
        shutil.copy(base.HERDR_WORKTREE, real_bin / "herdr-worktree")
        copy_sourced_libs(real_bin.parent)
        sweep_calls = self.root / "stow-sweep-calls"
        write_stub(real_bin / "herdr-lane-sweep", f"echo called >> {sweep_calls}")
        (self.bin_dir / "herdr-worktree").unlink()
        (self.bin_dir / "herdr-worktree").symlink_to(real_bin / "herdr-worktree")

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertTrue(sweep_calls.exists(), finished.stderr)
        self.assertNotIn("lane sweep failed", finished.stderr)


# The inherited tests belong to the base file's run; blanking them keeps loaders from running them a second time.
for inherited_name in dir(base.HerdrWorktreeTest):
    if inherited_name.startswith("test_"):
        setattr(HerdrWorktreeLaneStartTest, inherited_name, None)

if __name__ == "__main__":
    unittest.main()

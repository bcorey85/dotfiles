"""Test worktree creation, branch claims and installer setup."""

import json
import os
import subprocess
import time
import unittest

from herdr_worktree_fixture import (
    IDENTITY,
    PUSH_BRANCH_CLI,
    SHELL_PANE,
    HerdrWorktreeFixture,
    git,
)
from stubs import add_submodule, write_stub


class HerdrWorktreeTest(HerdrWorktreeFixture):
    def test_a_second_sessions_claim_of_a_branch_fails_naming_the_owner(self):
        self.add_session_row("second", "s2", "other-session")

        first = self.run_herdr_worktree(self.main_checkout, "fix/shared", session_id="s1")
        second = self.run_herdr_worktree(self.main_checkout, "fix/shared", session_id="s2")

        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 1)
        self.assertIn("already claimed by session orchestrator", second.stderr)

    def test_a_second_claim_of_a_branch_fails_before_the_branch_exists(self):
        self.add_session_row("second", "s2", "other-session")
        self.run_herdr_worktree(self.main_checkout, "fix/early", session_id="s1")
        git(self.main_checkout, "worktree", "remove", "--force", str(self.root / "repo-early"))
        git(self.main_checkout, "branch", "-D", "fix/early")

        second = self.run_herdr_worktree(self.main_checkout, "fix/early", session_id="s2")

        self.assertEqual(second.returncode, 1)
        self.assertIn("already claimed by session orchestrator", second.stderr)

    def test_a_claim_is_scoped_to_its_branch(self):
        self.add_session_row("second", "s2", "other-session")
        self.run_herdr_worktree(self.main_checkout, "fix/a", session_id="s1")

        other_branch = self.run_herdr_worktree(self.main_checkout, "fix/b", session_id="s2")

        self.assertEqual(other_branch.returncode, 0, other_branch.stderr)

    def test_a_claim_is_scoped_to_its_repo(self):
        self.add_session_row("second", "s2", "other-session")
        self.run_herdr_worktree(self.main_checkout, "fix/a", session_id="s1")
        git(self.main_checkout, "worktree", "remove", "--force", str(self.root / "repo-a"))
        git(self.main_checkout, "branch", "-D", "fix/a")
        second_repo = self.root / "repo2"
        second_repo.mkdir()
        git(second_repo, "init", "-q", "-b", "master")
        git(second_repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "base")

        other_repo = self.run_herdr_worktree(second_repo, "fix/a", session_id="s2")

        self.assertEqual(other_repo.returncode, 0, other_repo.stderr)

    def test_the_same_session_may_claim_its_branch_again(self):
        self.run_herdr_worktree(self.main_checkout, "fix/again", session_id="s1")
        git(self.main_checkout, "worktree", "remove", "--force", str(self.root / "repo-again"))
        git(self.main_checkout, "branch", "-D", "fix/again")

        again = self.run_herdr_worktree(self.main_checkout, "fix/again", session_id="s1")

        self.assertEqual(again.returncode, 0, again.stderr)
        claim_files = list((self.state_home / "branch-claims").glob("*.json"))
        self.assertEqual(len(claim_files), 1)
        self.assertEqual(json.loads(claim_files[0].read_text())["owner"], "orchestrator")

    def test_a_stale_claim_does_not_block(self):
        self.add_session_row("second", "s2", "other-session")
        self.run_herdr_worktree(self.main_checkout, "fix/stale", session_id="s1")
        git(self.main_checkout, "worktree", "remove", "--force", str(self.root / "repo-stale"))
        git(self.main_checkout, "branch", "-D", "fix/stale")
        self.backdate_claims()

        second = self.run_herdr_worktree(self.main_checkout, "fix/stale", session_id="s2")

        self.assertEqual(second.returncode, 0, second.stderr)
        claim_files = list((self.state_home / "branch-claims").glob("*.json"))
        self.assertEqual(len(claim_files), 1)
        self.assertEqual(json.loads(claim_files[0].read_text())["owner"], "other-session")

    def backdate_claims(self):
        claim_files = list((self.state_home / "branch-claims").glob("*.json"))
        self.assertTrue(claim_files, "no claim file was written")
        old = time.time() - 3600
        for claim_file in claim_files:
            os.utime(claim_file, (old, old))

    def test_an_old_claim_still_blocks_while_its_branch_exists(self):
        self.add_session_row("second", "s2", "other-session")
        self.run_herdr_worktree(self.main_checkout, "fix/old-live", session_id="s1")
        self.backdate_claims()

        second = self.run_herdr_worktree(self.main_checkout, "fix/old-live", session_id="s2")

        self.assertEqual(second.returncode, 1)
        self.assertIn("already claimed by session orchestrator", second.stderr)

    def test_a_caller_with_no_session_name_makes_no_claim_and_is_not_blocked(self):
        self.run_herdr_worktree(self.main_checkout, "fix/x", session_id="s1")
        git(self.main_checkout, "worktree", "remove", "--force", str(self.root / "repo-x"))
        git(self.main_checkout, "branch", "-D", "fix/x")
        (self.config_dir / "sessions" / f"{os.getpid()}.json").unlink()
        claims_before = sorted((self.state_home / "branch-claims").glob("*.json"))

        popup = self.run_herdr_worktree(self.main_checkout, "fix/x")

        self.assertEqual(popup.returncode, 0, popup.stderr)
        self.assertNotIn("claimed", popup.stderr)
        self.assertEqual(sorted((self.state_home / "branch-claims").glob("*.json")), claims_before)

    def test_a_fork_refused_for_a_missing_claude_pane_leaves_no_claim(self):
        write_stub(self.bin_dir / "herdr-api", f"echo '{SHELL_PANE}'")

        refused = self.run_herdr_worktree(
            self.main_checkout, "--fork", "--prompt", "Fix it.", "fix/no-pane", session_id="s1"
        )

        self.assertEqual(refused.returncode, 1)
        self.assertIn("--fork needs a claude pane", refused.stderr)
        self.assertEqual(list((self.state_home / "branch-claims").glob("*.json")), [])

    def test_a_run_from_a_linked_worktree_asks_herdr_to_branch_from_the_main_checkout(self):
        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        herdr_args = self.herdr_args.read_text().splitlines()
        cwd_value = herdr_args[herdr_args.index("--cwd") + 1]
        self.assertEqual(cwd_value, str(self.main_checkout))
        path_value = herdr_args[herdr_args.index("--path") + 1]
        self.assertEqual(path_value, str(self.root / "repo-new-thing"))

    def test_a_run_from_a_linked_worktree_resolves_head_there_not_in_the_main_checkout(self):
        git(
            self.linked_worktree,
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@t",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "linked work",
        )
        linked_head = subprocess.run(
            ["git", "-C", str(self.linked_worktree), "rev-parse", "HEAD"], check=True, capture_output=True, text=True
        ).stdout.strip()

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        herdr_args = self.herdr_args.read_text().splitlines()
        self.assertEqual(herdr_args[herdr_args.index("--base") + 1], linked_head)

    def test_a_run_from_a_worktree_of_a_bare_repo_creates_worktree_inside_project_folder(self):
        project = self.root / "myproj"
        bare = project / ".bare"
        project.mkdir()
        git(self.root, "clone", "-q", "--bare", str(self.main_checkout), str(bare))
        (project / ".git").write_text("gitdir: ./.bare\n")
        bare_worktree = project / "master"
        git(bare, "worktree", "add", "-q", str(bare_worktree), "-b", "other")

        finished = self.run_herdr_worktree(bare_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        herdr_args = self.herdr_args.read_text().splitlines()
        self.assertEqual(herdr_args[herdr_args.index("--path") + 1], str(project / "new-thing"))
        self.assertEqual(herdr_args[herdr_args.index("--label") + 1], "myproj-new-thing")

    def test_a_run_from_a_submodule_checkout_creates_the_worktree_beside_the_superproject(self):
        def run_git(folder, *args):
            git(folder, *IDENTITY, *args)

        add_submodule(run_git, self.main_checkout, self.root / "subm-source")
        submodule_checkout = self.main_checkout / "subm"

        finished = self.run_herdr_worktree(submodule_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        herdr_args = self.herdr_args.read_text().splitlines()
        self.assertEqual(herdr_args[herdr_args.index("--path") + 1], str(self.root / "subm-new-thing"))
        self.assertEqual(herdr_args[herdr_args.index("--label") + 1], "subm-new-thing")
        self.assertEqual(herdr_args[herdr_args.index("--cwd") + 1], str(submodule_checkout))

    def test_a_run_from_a_worktree_of_a_separate_git_dir_repo_refuses_and_creates_nothing(self):
        separate = self.root / "separate"
        git(
            self.root,
            "init",
            "-q",
            "-b",
            "master",
            "--separate-git-dir",
            str(self.root / "separate.git"),
            str(separate),
        )
        git(separate, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "base")
        separate_worktree = self.root / "separate-linked"
        git(separate, "worktree", "add", "-q", str(separate_worktree), "-b", "other")

        finished = self.run_herdr_worktree(separate_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 1)
        self.assertIn("is bare, missing or not a work tree", finished.stderr)
        self.assertFalse(self.herdr_args.exists())
        branches = subprocess.run(
            ["git", "-C", str(separate), "branch", "--list", "fix/new-thing"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        self.assertEqual(branches, "")

    def stub_installers(self, npm_status=0):
        """npm and pnpm log their folder and arguments to installs."""
        installs = self.root / "installs"
        write_stub(self.bin_dir / "npm", f'echo "$PWD npm $*" >> {installs}\nexit {npm_status}')
        write_stub(self.bin_dir / "pnpm", f'echo "$PWD pnpm $*" >> {installs}')
        return installs

    def test_a_new_worktree_gets_node_dependencies_for_each_lockfile_at_the_root_or_one_folder_down(self):
        installs = self.stub_installers()
        self.commit_lockfiles("package-lock.json", "frontend/pnpm-lock.yaml", "fixtures/app/package-lock.json")

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        worktree = self.root / "repo-new-thing"
        self.assertEqual(
            sorted(installs.read_text().splitlines()),
            [
                f"{worktree} npm ci --no-audit --no-fund",
                f"{worktree}/frontend pnpm install --frozen-lockfile",
            ],
        )

    def test_an_installer_that_reads_stdin_does_not_swallow_the_remaining_lockfiles(self):
        installs = self.root / "installs"
        write_stub(self.bin_dir / "npm", f'cat >/dev/null\necho "$PWD npm $*" >> {installs}')
        write_stub(self.bin_dir / "pnpm", f'cat >/dev/null\necho "$PWD pnpm $*" >> {installs}')
        self.commit_lockfiles("package-lock.json", "frontend/pnpm-lock.yaml")

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        worktree = self.root / "repo-new-thing"
        self.assertEqual(
            sorted(installs.read_text().splitlines()),
            [
                f"{worktree} npm ci --no-audit --no-fund",
                f"{worktree}/frontend pnpm install --frozen-lockfile",
            ],
        )

    def pin_main_checkout_python(self, ignored):
        """The main checkout holds an untracked `.python-version`, ignored by a committed rule when `ignored`."""
        if ignored:
            (self.main_checkout / ".gitignore").write_text(".python-version\n")
            git(self.main_checkout, "add", ".gitignore")
            git(self.main_checkout, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "ignore pin")
        (self.main_checkout / ".python-version").write_text("3.12.4\n")

    def test_an_ignored_python_version_is_linked_into_the_new_worktree_and_git_status_stays_clean(self):
        self.pin_main_checkout_python(ignored=True)

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        linked_pin = self.root / "repo-new-thing" / ".python-version"
        self.assertTrue(linked_pin.is_symlink())
        self.assertEqual(linked_pin.resolve(), (self.main_checkout / ".python-version").resolve())
        self.assertIn(".python-version", finished.stderr)
        status = subprocess.run(
            ["git", "-C", str(self.root / "repo-new-thing"), "status", "--porcelain"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        self.assertEqual("", status)

    def test_a_python_version_that_git_does_not_ignore_is_not_linked(self):
        self.pin_main_checkout_python(ignored=False)

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertFalse((self.root / "repo-new-thing" / ".python-version").exists())

    def test_a_tracked_python_version_stays_a_regular_file_in_the_new_worktree(self):
        (self.main_checkout / ".python-version").write_text("3.12.4\n")
        (self.main_checkout / ".gitignore").write_text(".python-version\n")
        git(self.main_checkout, "add", "-f", ".python-version", ".gitignore")
        git(self.main_checkout, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "track pin")

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        worktree_pin = self.root / "repo-new-thing" / ".python-version"
        self.assertTrue(worktree_pin.is_file())
        self.assertFalse(worktree_pin.is_symlink())

    def test_a_failed_install_warns_with_the_command_and_the_run_goes_on(self):
        self.stub_installers(npm_status=1)
        self.commit_lockfiles("package-lock.json")

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        worktree = self.root / "repo-new-thing"
        install_log = self.main_checkout / ".git" / "worktrees" / "repo-new-thing" / "herdr-worktree-install.log"
        self.assertIn(
            f"dependency install failed (output in {install_log}); run: cd {worktree} && npm ci --no-audit --no-fund",
            finished.stderr,
        )

    def test_a_failed_push_warns_with_the_command_and_the_run_goes_on(self):
        git(self.main_checkout, "remote", "add", "origin", str(self.root / "no-such-remote"))

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn(
            f"run python3 {PUSH_BRANCH_CLI} {self.root / 'repo-new-thing'} --no-pull --expected-branch fix/new-thing",
            finished.stderr,
        )

    def test_a_branch_with_a_shell_character_is_quoted_in_the_push_and_install_hints(self):
        self.stub_installers(npm_status=1)
        self.commit_lockfiles("package-lock.json")
        git(self.main_checkout, "remote", "add", "origin", str(self.root / "no-such-remote"))

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new$thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn(f"run python3 {PUSH_BRANCH_CLI} {self.root}/repo-new\\$thing", finished.stderr)
        self.assertIn(
            "run: cd " + str(self.root / "repo-new$thing").replace("$", "\\$") + " && npm ci", finished.stderr
        )

    def test_install_output_goes_to_the_log_and_a_clean_install_prints_no_log_path(self):
        write_stub(self.bin_dir / "npm", 'echo "npm says added 3 packages"\necho "npm warns deprecated" >&2')
        self.commit_lockfiles("package-lock.json")

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        install_log = self.main_checkout / ".git" / "worktrees" / "repo-new-thing" / "herdr-worktree-install.log"
        self.assertEqual(install_log.read_text(), "npm says added 3 packages\nnpm warns deprecated\n")
        self.assertNotIn("npm", finished.stdout + finished.stderr)
        self.assertNotIn("herdr-worktree-install.log", finished.stderr)

    def test_each_install_prints_one_progress_line(self):
        self.stub_installers()
        self.commit_lockfiles("package-lock.json", "frontend/pnpm-lock.yaml")

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        worktree = self.root / "repo-new-thing"
        progress_lines = [line for line in finished.stderr.splitlines() if "installing dependencies" in line]
        self.assertEqual(
            sorted(progress_lines),
            [
                f"herdr-worktree: installing dependencies in {worktree}",
                f"herdr-worktree: installing dependencies in {worktree}/frontend",
            ],
        )


if __name__ == "__main__":
    unittest.main()

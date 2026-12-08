"""Runs herdr-worktree and herdr-dev against stub herdr commands.

Checks the checkout herdr-worktree asks herdr to branch from, the brief it hands herdr-dev, its check that the fork
started, and how herdr-dev types the claude command.
"""
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import unittest

import toolkit_paths
from stubs import copy_sourced_libs, write_stub

BIN_DIR = pathlib.Path(__file__).resolve().parents[2] / "scripts" / ".local" / "bin"
HERDR_WORKTREE = BIN_DIR / "herdr-worktree"
HERDR_DEV = BIN_DIR / "herdr-dev"
DETACH = BIN_DIR / "detach"
LANES_CLI = pathlib.Path(os.environ.get("HERDR_LANES_CLI", toolkit_paths.TOOLS_DIR / "lanes.py"))
SESSION_PANE = pathlib.Path(os.environ.get("HERDR_SESSION_PANE", toolkit_paths.TOOLS_DIR / "session_pane.py"))
CREATED_WORKSPACE = '{"result":{"workspace":{"workspace_id":"w1"}}}'
CLAUDE_PANE = '{"result":{"pane":{"agent":"claude","agent_session":{"value":"s1"}}}}'
SHELL_PANE = '{"result":{"pane":{"agent":null}}}'
FORK_COMMAND = "claude --resume s1 --fork-session -- \"$(cat '/tmp/brief')\" && rm -f '/tmp/brief'"


IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@t")


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def git_output(cwd, *args):
    finished = subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True)
    return finished.stdout.strip()


class HerdrWorktreeTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(os.path.realpath(scratch.name))

        self.main_checkout = self.root / "repo"
        self.main_checkout.mkdir()
        git(self.main_checkout, "init", "-q", "-b", "master")
        git(self.main_checkout, "-c", "user.name=t", "-c", "user.email=t@t",
            "commit", "-q", "--allow-empty", "-m", "base")
        self.linked_worktree = self.root / "repo-linked"
        git(self.main_checkout, "worktree", "add", "-q", "-b", "linked", str(self.linked_worktree))

        self.state_home = self.root / "state"
        self.config_dir = self.root / "claude"
        (self.config_dir / "sessions").mkdir(parents=True)
        row = {"pid": os.getpid(), "sessionId": "s1", "name": "orchestrator"}
        (self.config_dir / "sessions" / f"{os.getpid()}.json").write_text(json.dumps(row))

        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        shutil.copy(HERDR_WORKTREE, self.bin_dir / "herdr-worktree")
        copy_sourced_libs(self.root)
        shutil.copy(DETACH, self.bin_dir / "detach")
        self.herdr_args = self.root / "herdr-args"
        write_stub(self.bin_dir / "herdr", f"""printf "%s\\n" "$@" > {self.herdr_args}
while [ $# -gt 0 ]; do
    case "$1" in
        --branch) branch="$2"; shift ;;
        --path) path="$2"; shift ;;
        --base) base="$2"; shift ;;
    esac
    shift
done
git -C {self.main_checkout} worktree add -q -b "$branch" "$path" "$base"
echo '{CREATED_WORKSPACE}'""")
        write_stub(self.bin_dir / "herdr-api", "exit 0")
        write_stub(self.bin_dir / "herdr-dev", "exit 0")
        write_stub(self.bin_dir / "herdr-worktree-watch", "exit 0")
        write_stub(self.bin_dir / "herdr-lane-sweep", "exit 0")

    def run_herdr_worktree(self, cwd, *args, fork_start_timeout="30", base_path=None, watch_seconds=None,
                           lanes_cli=None, session_id=None, script=None, unset_env=()):
        env = {key: value for key, value in os.environ.items()
               if key not in ("TUIOS_SOCKET", "HERDR_WORKTREE_WATCH_SECONDS", "CLAUDE_CODE_SESSION_ID", *unset_env)}
        env["HERDR_LANES_CLI"] = str(lanes_cli or LANES_CLI)
        env["HERDR_SESSION_PANE"] = str(SESSION_PANE)
        env["XDG_STATE_HOME"] = str(self.state_home)
        env["CLAUDE_CONFIG_DIR"] = str(self.config_dir)
        if watch_seconds is not None:
            env["HERDR_WORKTREE_WATCH_SECONDS"] = watch_seconds
        if session_id is not None:
            env["CLAUDE_CODE_SESSION_ID"] = session_id
        env["HOME"] = str(self.root)
        env["HERDR_WORKTREE_FORK_TIMEOUT"] = fork_start_timeout
        env["PATH"] = f"{self.bin_dir}:{base_path or env['PATH']}"
        return subprocess.run([str(script or self.bin_dir / "herdr-worktree"), *args], cwd=cwd, env=env,
                              capture_output=True, text=True)

    def add_session_row(self, file_stem, session_id, name):
        row = {"pid": os.getpid(), "sessionId": session_id, "name": name}
        (self.config_dir / "sessions" / f"{file_stem}.json").write_text(json.dumps(row))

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
        git(self.linked_worktree, "-c", "user.name=t", "-c", "user.email=t@t",
            "commit", "-q", "--allow-empty", "-m", "linked work")
        linked_head = subprocess.run(["git", "-C", str(self.linked_worktree), "rev-parse", "HEAD"],
                                     check=True, capture_output=True, text=True).stdout.strip()

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        herdr_args = self.herdr_args.read_text().splitlines()
        self.assertEqual(herdr_args[herdr_args.index("--base") + 1], linked_head)

    def test_a_run_from_a_worktree_of_a_bare_repo_refuses_and_creates_nothing(self):
        bare = self.root / "bare.git"
        git(self.root, "clone", "-q", "--bare", str(self.main_checkout), str(bare))
        bare_worktree = self.root / "bare-linked"
        git(bare, "worktree", "add", "-q", str(bare_worktree), "-b", "other")

        finished = self.run_herdr_worktree(bare_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 1)
        self.assertIn("is bare, missing or not a work tree", finished.stderr)
        self.assertFalse(self.herdr_args.exists())
        listing = subprocess.run(["git", "-C", str(bare), "worktree", "list", "--porcelain"],
                                 check=True, capture_output=True, text=True).stdout
        self.assertEqual(listing.count("worktree "), 2, listing)
        branches = subprocess.run(["git", "-C", str(bare), "branch", "--list", "fix/new-thing"],
                                  check=True, capture_output=True, text=True).stdout
        self.assertEqual(branches, "")

    def test_a_run_from_a_worktree_of_a_separate_git_dir_repo_refuses_and_creates_nothing(self):
        separate = self.root / "separate"
        git(self.root, "init", "-q", "-b", "master", "--separate-git-dir", str(self.root / "separate.git"),
            str(separate))
        git(separate, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "base")
        separate_worktree = self.root / "separate-linked"
        git(separate, "worktree", "add", "-q", str(separate_worktree), "-b", "other")

        finished = self.run_herdr_worktree(separate_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 1)
        self.assertIn("is bare, missing or not a work tree", finished.stderr)
        self.assertFalse(self.herdr_args.exists())
        branches = subprocess.run(["git", "-C", str(separate), "branch", "--list", "fix/new-thing"],
                                  check=True, capture_output=True, text=True).stdout
        self.assertEqual(branches, "")

    def stub_installers(self, npm_status=0):
        """npm and pnpm log their folder and arguments to installs."""
        installs = self.root / "installs"
        write_stub(self.bin_dir / "npm", f'echo "$PWD npm $*" >> {installs}\nexit {npm_status}')
        write_stub(self.bin_dir / "pnpm", f'echo "$PWD pnpm $*" >> {installs}')
        return installs

    def commit_lockfiles(self, *lockfiles):
        for lockfile in lockfiles:
            lockfile_path = self.main_checkout / lockfile
            lockfile_path.parent.mkdir(parents=True, exist_ok=True)
            lockfile_path.write_text("{}\n")
        git(self.main_checkout, "add", *lockfiles)
        git(self.main_checkout, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "lockfiles")

    def test_a_new_worktree_gets_node_dependencies_for_each_lockfile_at_the_root_or_one_folder_down(self):
        installs = self.stub_installers()
        self.commit_lockfiles("package-lock.json", "frontend/pnpm-lock.yaml", "fixtures/app/package-lock.json")

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        worktree = self.root / "repo-new-thing"
        self.assertEqual(sorted(installs.read_text().splitlines()), [
            f"{worktree} npm ci --no-audit --no-fund",
            f"{worktree}/frontend pnpm install --frozen-lockfile",
        ])

    def test_pnpm_found_only_in_the_default_mise_shims_folder_still_installs(self):
        installs = self.root / "installs"
        shims_dir = self.root / ".local" / "share" / "mise" / "shims"
        shims_dir.mkdir(parents=True)
        write_stub(shims_dir / "pnpm", f'echo "$PWD pnpm $*" >> {installs}')
        self.commit_lockfiles("pnpm-lock.yaml")

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing",
                                           unset_env=("MISE_DATA_DIR", "XDG_DATA_HOME"))

        self.assertEqual(finished.returncode, 0, finished.stderr)
        worktree = self.root / "repo-new-thing"
        self.assertEqual(installs.read_text().splitlines(), [f"{worktree} pnpm install --frozen-lockfile"])

    def test_an_installer_that_reads_stdin_does_not_swallow_the_remaining_lockfiles(self):
        installs = self.root / "installs"
        write_stub(self.bin_dir / "npm", f'cat >/dev/null\necho "$PWD npm $*" >> {installs}')
        write_stub(self.bin_dir / "pnpm", f'cat >/dev/null\necho "$PWD pnpm $*" >> {installs}')
        self.commit_lockfiles("package-lock.json", "frontend/pnpm-lock.yaml")

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        worktree = self.root / "repo-new-thing"
        self.assertEqual(sorted(installs.read_text().splitlines()), [
            f"{worktree} npm ci --no-audit --no-fund",
            f"{worktree}/frontend pnpm install --frozen-lockfile",
        ])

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
        status = subprocess.run(["git", "-C", str(self.root / "repo-new-thing"), "status", "--porcelain"],
                                check=True, capture_output=True, text=True).stdout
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
        self.assertIn(f"dependency install failed (output in {install_log}); "
                      f"run: cd {worktree} && npm ci --no-audit --no-fund", finished.stderr)

    def test_a_failed_push_warns_with_the_command_and_the_run_goes_on(self):
        git(self.main_checkout, "remote", "add", "origin", str(self.root / "no-such-remote"))

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("push failed; run git push -u origin fix/new-thing", finished.stderr)

    def test_a_branch_with_a_shell_character_is_quoted_in_the_push_and_install_hints(self):
        self.stub_installers(npm_status=1)
        self.commit_lockfiles("package-lock.json")
        git(self.main_checkout, "remote", "add", "origin", str(self.root / "no-such-remote"))

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new$thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("push failed; run git push -u origin fix/new\\$thing", finished.stderr)
        self.assertIn("run: cd " + str(self.root / "repo-new$thing").replace("$", "\\$") + " && npm ci",
                      finished.stderr)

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
        self.assertEqual(sorted(progress_lines), [
            f"herdr-worktree: installing dependencies in {worktree}",
            f"herdr-worktree: installing dependencies in {worktree}/frontend",
        ])

    def stub_watcher(self):
        """A herdr-worktree-watch that records its arguments, one per line."""
        watch_args = self.root / "watch-args"
        write_stub(self.bin_dir / "herdr-worktree-watch", f'printf "%s\\n" "$@" > {watch_args}')
        return watch_args

    def wait_for_file(self, file_path):
        """The watcher runs detached, so its record appears after herdr-worktree exits."""
        for _ in range(50):
            if file_path.exists() and file_path.read_text():
                return
            time.sleep(0.1)
        self.fail(f"{file_path} was never written")

    def stub_fork(self, fork_pane):
        """The current pane runs claude; the new workspace's claude pane w1:p1 answers `pane get` with fork_pane."""
        write_stub(self.bin_dir / "herdr-api", f"""case "$1 $2" in
    "pane current") echo '{CLAUDE_PANE}' ;;
    "pane get") echo '{fork_pane}' ;;
esac""")
        herdr_dev_args = self.root / "herdr-dev-args"
        write_stub(self.bin_dir / "herdr-dev", f'printf "%s\\0" "$@" > {herdr_dev_args}\n'
                                               f'echo w1:p1\nprintf "%s\\n" {shlex.quote(FORK_COMMAND)}')
        return herdr_dev_args

    def test_a_fork_from_a_linked_worktree_starts_the_forked_session_on_the_prompt_file(self):
        herdr_dev_args = self.stub_fork(CLAUDE_PANE)
        brief = "Fix the \"limit\" bug.\nThe fork owns it now.\n"
        brief_file = self.root / "brief.md"
        brief_file.write_text(brief)

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt-file", str(brief_file),
                                           "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        herdr_dev_values = herdr_dev_args.read_text().split("\0")
        self.assertEqual(herdr_dev_values[0], "--headless")
        self.assertEqual(herdr_dev_values[3:5], ["s1", brief.rstrip("\n")])

    def test_a_brief_without_fork_opens_a_headless_lane_on_an_empty_session_id_with_entry_and_watcher(self):
        herdr_dev_args = self.stub_fork(CLAUDE_PANE)
        watch_args = self.stub_watcher()

        finished = self.run_herdr_worktree(
            self.linked_worktree, "--prompt", "Fix it.", "fix/new-thing", session_id="s1"
        )

        self.assertEqual(finished.returncode, 0, finished.stderr)
        herdr_dev_values = herdr_dev_args.read_text().split("\0")
        self.assertEqual(herdr_dev_values[0], "--headless")
        self.assertEqual(herdr_dev_values[3:5], ["", "Fix it."])
        self.assertEqual(self.lane_entry("repo-new-thing")["brief"], "Fix it.")
        self.wait_for_file(watch_args)
        worktree = self.root / "repo-new-thing"
        self.assertEqual(watch_args.read_text().splitlines(),
                         ["w1", str(worktree), str(self.main_checkout), "w1:p1", ""])

    def test_a_brief_without_fork_whose_pane_never_shows_claude_exits_non_zero(self):
        self.stub_fork(SHELL_PANE)
        watch_args = self.stub_watcher()

        finished = self.run_herdr_worktree(self.linked_worktree, "--prompt", "Fix it.", "fix/new-thing",
                                           fork_start_timeout="1")

        self.assertNotEqual(finished.returncode, 0)
        time.sleep(0.5)
        self.assertFalse(watch_args.exists())

    def test_an_empty_brief_file_exits_non_zero_naming_the_file(self):
        self.stub_fork(CLAUDE_PANE)
        brief_file = self.root / "empty-brief.md"
        brief_file.write_text("")

        finished = self.run_herdr_worktree(self.linked_worktree, "--prompt-file", str(brief_file), "fix/new-thing")

        self.assertNotEqual(finished.returncode, 0)
        self.assertIn(f"the brief is empty: {brief_file}", finished.stderr)

    def test_an_empty_prompt_exits_non_zero_and_opens_no_worktree(self):
        self.stub_fork(CLAUDE_PANE)

        finished = self.run_herdr_worktree(self.linked_worktree, "--prompt", "", "fix/new-thing")

        self.assertNotEqual(finished.returncode, 0)
        self.assertIn("the brief is empty", finished.stderr)
        self.assertIsNone(self.lane_entry("repo-new-thing"))

    def test_a_run_without_fork_opens_the_layout_with_its_hunk_pane(self):
        herdr_dev_args = self.stub_fork(CLAUDE_PANE)

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        herdr_dev_values = herdr_dev_args.read_text().split("\0")
        self.assertNotIn("--headless", herdr_dev_values)
        self.assertEqual(herdr_dev_values[0], str(self.root / "repo-new-thing"))

    def lane_entry(self, name):
        """The lane file's entry for `name`, read through the lanes CLI; None when there is none."""
        env = dict(os.environ, XDG_STATE_HOME=str(self.state_home))
        finished = subprocess.run(["python3", str(LANES_CLI), "get", name], env=env, capture_output=True, text=True)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        return json.loads(finished.stdout)["entry"]

    def test_a_fork_writes_a_lane_entry_with_the_brief_worktree_branch_and_sender_before_the_session_id_is_known(self):
        self.stub_fork(CLAUDE_PANE)

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Fix it.\nGo on.",
                                           "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        entry = self.lane_entry("repo-new-thing")
        self.assertEqual(entry["worktree"], str(self.root / "repo-new-thing"))
        self.assertEqual(entry["branch"], "fix/new-thing")
        self.assertEqual(entry["brief"], "Fix it.\nGo on.")
        self.assertEqual(entry["session_id"], "")
        self.assertEqual(entry["reports_to"], "orchestrator")
        self.assertEqual(entry["base_commit"], git_output(self.linked_worktree, "rev-parse", "linked"))

    def test_the_lane_entry_holds_the_sender_session_id(self):
        self.stub_fork(CLAUDE_PANE)

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        entry = self.lane_entry("repo-new-thing")
        self.assertEqual(entry["orchestrator"], "s1")
        self.assertEqual(entry["reports_to"], "orchestrator")

    def test_a_lane_started_by_a_and_reowned_to_b_lists_b_as_its_live_owner(self):
        self.stub_fork(CLAUDE_PANE)
        self.add_session_row("second", "s2", "other-session")
        status_bin = self.root / "status-bin"
        status_bin.mkdir()
        write_stub(status_bin / "herdr-api", """echo '{"result":{"agents":[]}}'""")

        def listed_owner():
            env = dict(os.environ, XDG_STATE_HOME=str(self.state_home), CLAUDE_CONFIG_DIR=str(self.config_dir),
                       LANE_STATUS_MIN_MEMORY_GB="0", PATH=f"{status_bin}:{os.environ['PATH']}")
            listed = subprocess.run(["python3", str(toolkit_paths.TOOLS_DIR / "lane_status.py"), "--git"], env=env,
                                    capture_output=True, text=True)
            self.assertEqual(listed.returncode, 0, listed.stderr)
            lines = [line for line in listed.stdout.splitlines() if line.startswith("repo-new-thing: ")]
            self.assertEqual(1, len(lines), listed.stdout)
            return lines[0].rsplit(", ", 1)[1]

        started = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertEqual("owner orchestrator (live)", listed_owner())

        env = dict(os.environ, XDG_STATE_HOME=str(self.state_home), CLAUDE_CONFIG_DIR=str(self.config_dir),
                   HERDR_LANES_CLI=str(LANES_CLI), HERDR_SESSION_PANE=str(SESSION_PANE), PATH=str(self.bin_dir) + ":"
                   + os.environ["PATH"])
        reowned = subprocess.run([str(BIN_DIR / "herdr-lane-resume"), "--reown", "repo-new-thing", "s2"], env=env,
                                 capture_output=True, text=True)

        self.assertEqual(reowned.returncode, 0, reowned.stderr)
        self.assertEqual("owner other-session (live)", listed_owner())

    def test_a_fork_whose_worktree_head_cannot_be_read_still_starts_and_the_entry_has_no_base_commit(self):
        self.stub_fork(CLAUDE_PANE)
        real_git = shutil.which("git")
        write_stub(self.bin_dir / "git",
                   f'case " $* " in *" rev-parse --verify HEAD "*) exit 1;; esac\nexec {real_git} "$@"')

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Fix it.", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        entry = self.lane_entry("repo-new-thing")
        self.assertEqual(entry["branch"], "fix/new-thing")
        self.assertNotIn("base_commit", entry)

    def test_a_fork_from_a_prompt_file_stores_the_brief_the_fork_is_sent(self):
        herdr_dev_args = self.stub_fork(CLAUDE_PANE)
        brief_file = self.root / "brief.md"
        brief_file.write_text("Fix the bug.\nGo on.\n")

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt-file", str(brief_file),
                                           "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        sent_brief = herdr_dev_args.read_text().split("\0")[4]
        self.assertEqual(self.lane_entry("repo-new-thing")["brief"], sent_brief)

    def test_a_fork_whose_sender_cannot_be_named_writes_the_entry_with_no_reports_to(self):
        self.stub_fork(CLAUDE_PANE)
        (self.config_dir / "sessions" / f"{os.getpid()}.json").unlink()

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        entry = self.lane_entry("repo-new-thing")
        self.assertEqual(entry["reports_to"], "")
        self.assertNotIn("orchestrator", entry)

    def test_a_lane_replaces_a_stale_entry_of_the_same_label_with_no_live_worktree(self):
        for lane_flags in (["--fork"], []):
            with self.subTest(lane_flags=lane_flags):
                self.stub_fork(CLAUDE_PANE)
                env = dict(os.environ, XDG_STATE_HOME=str(self.state_home))
                gone = self.root / "gone"
                subprocess.run(["python3", str(LANES_CLI), "add", "--name", "repo-new-thing", "--worktree",
                                str(gone), "--main-checkout", str(self.main_checkout), "--branch", "old",
                                "--reports-to", "someone"],
                               input="old", env=env, capture_output=True, text=True, check=True)

                try:
                    finished = self.run_herdr_worktree(self.linked_worktree, *lane_flags, "--prompt", "new brief",
                                                       "fix/new-thing")

                    self.assertEqual(finished.returncode, 0, finished.stderr)
                    entry = self.lane_entry("repo-new-thing")
                    self.assertEqual(entry["brief"], "new brief")
                    self.assertEqual(entry["reports_to"], "orchestrator")
                    self.assertEqual(entry["worktree"], str(self.root / "repo-new-thing"))
                finally:
                    git(self.main_checkout, "worktree", "remove", "--force", str(self.root / "repo-new-thing"))
                    git(self.main_checkout, "branch", "-D", "fix/new-thing")

    def test_a_lane_does_not_remove_a_live_lane_entry_for_another_worktree(self):
        self.stub_fork(CLAUDE_PANE)
        other_wt = self.root / "other-live-wt"
        other_wt.mkdir()
        env = dict(os.environ, XDG_STATE_HOME=str(self.state_home))
        subprocess.run(["python3", str(LANES_CLI), "add", "--name", "repo-new-thing", "--worktree",
                        str(other_wt), "--main-checkout", str(self.main_checkout), "--branch", "old",
                        "--reports-to", "someone"],
                       input="old brief", env=env, capture_output=True, text=True, check=True)

        finished = self.run_herdr_worktree(self.linked_worktree, "--prompt", "new brief", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        entry = self.lane_entry("repo-new-thing")
        self.assertEqual(entry["worktree"], str(other_wt))
        self.assertEqual(entry["brief"], "old brief")
        self.assertIn("lane entry not written:", finished.stderr)

    def test_a_run_without_fork_writes_no_lane_entry(self):
        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIsNone(self.lane_entry("repo-new-thing"))

    def test_a_lane_entry_that_cannot_be_written_warns_with_the_file_and_the_fork_still_starts(self):
        self.stub_fork(CLAUDE_PANE)
        watch_args = self.stub_watcher()
        self.state_home.write_text("a file where the state folder should be")

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        lane_file = self.state_home / "herdr-lanes" / "repo-new-thing.json"
        self.assertIn(f"herdr-worktree: lane entry not written: lanes: {lane_file}: ", finished.stderr)
        self.assertIn("herdr-lane-resume will not know this lane", finished.stderr)
        self.wait_for_file(watch_args)

    def test_a_missing_lanes_script_warns_and_the_fork_still_starts(self):
        self.stub_fork(CLAUDE_PANE)
        watch_args = self.stub_watcher()
        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing",
                                           lanes_cli=self.root / "no-such-lanes.py")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("herdr-worktree: lane entry not written: ", finished.stderr)
        self.assertNotIn("the lane file is", finished.stderr)
        self.wait_for_file(watch_args)

    def add_origin_with_default_master(self):
        """A bare origin whose default branch is master, fetched into the main checkout."""
        origin = self.root / "origin.git"
        git(self.root, "init", "-q", "--bare", str(origin))
        git(self.main_checkout, "remote", "add", "origin", str(origin))
        git(self.main_checkout, "push", "-q", "origin", "master")
        git(self.main_checkout, "fetch", "-q", "origin")
        git(self.main_checkout, "remote", "set-head", "origin", "master")

    def test_a_lane_branches_off_the_branch_checked_out_where_it_runs_not_origins_default(self):
        self.add_origin_with_default_master()
        for case_name, lane_flags in (("fork", ["--fork"]), ("fresh", [])):
            with self.subTest(case_name=case_name):
                self.herdr_args.unlink(missing_ok=True)
                git(self.linked_worktree, "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-q", "--allow-empty", "-m", "unpushed lane work")
                linked_head = subprocess.run(["git", "-C", str(self.linked_worktree), "rev-parse", "HEAD"],
                                             check=True, capture_output=True, text=True).stdout.strip()
                self.stub_fork(CLAUDE_PANE)

                finished = self.run_herdr_worktree(self.linked_worktree, *lane_flags, "--prompt", "Go on.",
                                                   f"fix/new-thing-{case_name}")

                self.assertEqual(finished.returncode, 0, finished.stderr)
                herdr_args = self.herdr_args.read_text().splitlines()
                self.assertEqual(herdr_args[herdr_args.index("--base") + 1], linked_head)

    def test_a_run_without_fork_still_branches_off_origins_default(self):
        self.add_origin_with_default_master()
        git(self.linked_worktree, "-c", "user.name=t", "-c", "user.email=t@t",
            "commit", "-q", "--allow-empty", "-m", "linked work")

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        herdr_args = self.herdr_args.read_text().splitlines()
        master_head = subprocess.run(["git", "-C", str(self.main_checkout), "rev-parse", "origin/master"],
                                     check=True, capture_output=True, text=True).stdout.strip()
        self.assertEqual(herdr_args[herdr_args.index("--base") + 1], master_head)

    def test_a_local_tag_named_like_the_remote_default_branch_does_not_break_the_default_base(self):
        self.add_origin_with_default_master()
        git(self.main_checkout, "tag", "origin/master")
        new_tip = self.advance_origin("master", 2)
        for case_name, cwd, expected_base in (
            ("main", self.main_checkout, "refs/remotes/origin/master"),
            ("linked", self.linked_worktree, new_tip),
        ):
            with self.subTest(case_name=case_name):
                self.herdr_args.unlink(missing_ok=True)

                finished = self.run_herdr_worktree(cwd, f"fix/new-thing-{case_name}")

                self.assertEqual(finished.returncode, 0, finished.stderr)
                self.assertNotIn("fetch failed", finished.stderr)
                self.assertEqual(self.base_passed(), expected_base)
                resolved_base = git_output(self.main_checkout, "rev-parse", "--verify",
                                           f"{self.base_passed()}^{{commit}}")
                self.assertEqual(resolved_base, new_tip)

    def base_passed(self):
        herdr_args = self.herdr_args.read_text().splitlines()
        return herdr_args[herdr_args.index("--base") + 1]

    def commit_empty(self, cwd, count, message):
        for _ in range(count):
            git(cwd, *IDENTITY, "commit", "-q", "--allow-empty", "-m", message)

    def track_origin_master(self):
        """A bare origin holding master, which the main checkout's master tracks."""
        self.add_origin_with_default_master()
        git(self.main_checkout, "branch", "--set-upstream-to", "origin/master", "master")

    def advance_origin(self, branch, commits):
        """Push commits to origin's branch from a second clone; the main checkout does not see them yet."""
        other = self.root / "other"
        if not other.exists():
            git(self.root, "clone", "-q", "--no-checkout", str(self.root / "origin.git"), str(other))
        git(other, "fetch", "-q", "origin")
        git(other, "checkout", "-q", "-B", branch, f"origin/{branch}")
        self.commit_empty(other, commits, "upstream work")
        git(other, "push", "-q", "origin", branch)
        return git_output(other, "rev-parse", "HEAD")

    def break_origin(self):
        git(self.main_checkout, "remote", "set-url", "origin", str(self.root / "no-such-remote"))

    def run_lane(self, cwd, branch, *lane_flags):
        self.stub_fork(CLAUDE_PANE)
        return self.run_herdr_worktree(cwd, *lane_flags, "--prompt", "Go on.", branch)

    def test_a_lane_from_a_branch_behind_its_upstream_starts_from_the_upstream_tip(self):
        self.track_origin_master()
        upstream_tip = self.advance_origin("master", 2)
        for case_name, lane_flags in (("fork", ["--fork"]), ("fresh", [])):
            with self.subTest(case_name=case_name):
                self.herdr_args.unlink(missing_ok=True)

                finished = self.run_lane(self.main_checkout, f"fix/new-thing-{case_name}", *lane_flags)

                self.assertEqual(finished.returncode, 0, finished.stderr)
                self.assertEqual(self.base_passed(), upstream_tip)
                self.assertIn("2 commit(s) behind origin/master", finished.stderr)

    def test_a_branch_ahead_and_behind_refuses_before_any_change(self):
        self.track_origin_master()
        self.advance_origin("master", 2)
        self.commit_empty(self.main_checkout, 1, "unpushed work")
        sweep_calls = self.stub_recording_sweep()
        subprocess.run(["python3", str(LANES_CLI), "add", "--name", "repo-new-thing", "--worktree",
                        str(self.root / "gone"), "--main-checkout", str(self.main_checkout), "--branch", "old",
                        "--reports-to", "someone"],
                       input="old", env=dict(os.environ, XDG_STATE_HOME=str(self.state_home)),
                       capture_output=True, text=True, check=True)

        finished = self.run_lane(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertIn("2 behind and 1 ahead of origin/master", finished.stderr)
        self.assertIn("--base refs/remotes/origin/master", finished.stderr)
        self.assertIn("--base HEAD", finished.stderr)
        self.assertFalse(sweep_calls.exists())
        self.assertFalse(self.herdr_args.exists())
        self.assertEqual(list((self.state_home / "branch-claims").glob("*.json")), [])
        self.assertEqual(self.lane_entry("repo-new-thing")["brief"], "old")
        self.assertFalse((self.root / "repo-new-thing").exists())

    def test_a_branch_only_ahead_or_equal_stays_silent(self):
        self.track_origin_master()
        for case_name in ("equal", "ahead"):
            with self.subTest(case_name=case_name):
                self.herdr_args.unlink(missing_ok=True)
                if case_name == "ahead":
                    self.commit_empty(self.main_checkout, 1, "unpushed work")

                finished = self.run_lane(self.main_checkout, f"fix/new-thing-{case_name}")

                self.assertEqual(finished.returncode, 0, finished.stderr)
                self.assertEqual(self.base_passed(), "HEAD")
                self.assertNotIn("behind", finished.stderr)
                self.assertNotIn("not checked", finished.stderr)

    def test_a_gone_upstream_prints_one_note(self):
        self.add_origin_with_default_master()
        git(self.main_checkout, "branch", "feat")
        git(self.main_checkout, "push", "-q", "-u", "origin", "feat")
        git(self.main_checkout, "push", "-q", "origin", "--delete", "feat")
        git(self.main_checkout, "fetch", "-q", "--prune", "origin")
        git(self.main_checkout, "switch", "-q", "feat")
        fetch_calls = self.root / "fetch-calls"
        write_stub(self.bin_dir / "git",
                   f'case " $* " in *" fetch "*) echo fetch >> {fetch_calls};; esac\nexec {shutil.which("git")} "$@"')

        finished = self.run_lane(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(finished.stderr.count("is gone"), 1, finished.stderr)
        self.assertEqual(self.base_passed(), "HEAD")
        self.assertFalse(fetch_calls.exists())

    def test_no_upstream_detached_or_local_upstream_stays_silent(self):
        self.add_origin_with_default_master()
        self.commit_empty(self.main_checkout, 1, "master moves on")
        linked_head = git_output(self.linked_worktree, "rev-parse", "HEAD")
        for case_name in ("no-upstream", "local-upstream", "detached"):
            with self.subTest(case_name=case_name):
                self.herdr_args.unlink(missing_ok=True)
                if case_name == "local-upstream":
                    git(self.main_checkout, "branch", "--set-upstream-to", "master", "linked")
                if case_name == "detached":
                    git(self.linked_worktree, "checkout", "-q", "--detach")

                finished = self.run_lane(self.linked_worktree, f"fix/new-thing-{case_name}")

                self.assertEqual(finished.returncode, 0, finished.stderr)
                self.assertEqual(self.base_passed(), linked_head)
                self.assertNotIn("behind", finished.stderr)
                self.assertNotIn("gone", finished.stderr)
                self.assertNotIn("not checked", finished.stderr)

    def test_a_failed_upstream_fetch_warns_and_compares_with_the_last_known_ref(self):
        self.track_origin_master()
        upstream_tip = self.advance_origin("master", 2)
        git(self.main_checkout, "fetch", "-q", "origin")
        self.break_origin()

        finished = self.run_lane(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("fetch failed; comparing with the last known origin/master", finished.stderr)
        self.assertEqual(self.base_passed(), upstream_tip)

    def test_a_lane_behind_an_upstream_on_another_remote_starts_from_that_remotes_tip(self):
        self.add_origin_with_default_master()
        fork = self.root / "fork.git"
        git(self.root, "init", "-q", "--bare", "-b", "master", str(fork))
        git(self.main_checkout, "remote", "add", "fork", str(fork))
        git(self.main_checkout, "push", "-q", "-u", "fork", "master")
        other = self.root / "fork-other"
        git(self.root, "clone", "-q", str(fork), str(other))
        self.commit_empty(other, 1, "fork work")
        git(other, "push", "-q", "origin", "master")
        fork_tip = git_output(other, "rev-parse", "HEAD")

        finished = self.run_lane(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.base_passed(), fork_tip)

    def test_a_missing_compared_ref_after_a_successful_fetch_prints_a_note_and_goes_on(self):
        self.add_origin_with_default_master()
        git(self.main_checkout, "update-ref", "-d", "refs/remotes/origin/master")
        write_stub(self.bin_dir / "git",
                   f'case " $* " in *" fetch "*) exit 0;; esac\nexec {shutil.which("git")} "$@"')

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "HEAD", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("not checked: origin/master is absent", finished.stderr)
        self.assertNotIn("fetch failed", finished.stderr)

    def test_the_comparison_fetch_never_prunes(self):
        self.add_origin_with_default_master()
        git(self.main_checkout, "update-ref", "refs/remotes/origin/old", "HEAD")
        real_git = shutil.which("git")
        write_stub(self.bin_dir / "git", f'case " $* " in *" --prune "*) exit 1;; esac\nexec {real_git} "$@"')

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "HEAD", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertNotIn("fetch failed", finished.stderr)
        git(self.main_checkout, "rev-parse", "--verify", "refs/remotes/origin/old")

    def test_the_advised_base_of_a_refused_lane_starts_from_the_upstream_tip_despite_a_same_named_tag(self):
        self.track_origin_master()
        git(self.main_checkout, "tag", "origin/master")
        upstream_tip = self.advance_origin("master", 2)
        self.commit_empty(self.main_checkout, 1, "unpushed work")
        refused = self.run_lane(self.main_checkout, "fix/new-thing")
        self.assertEqual(refused.returncode, 1, refused.stderr)
        advised = re.search(r"pass --base (\S+) to start", refused.stderr)
        self.assertIsNotNone(advised, refused.stderr)

        finished = self.run_lane(self.main_checkout, "fix/new-thing", "--base", advised.group(1))

        self.assertEqual(finished.returncode, 0, finished.stderr)
        passed_base = git_output(self.main_checkout, "rev-parse", "--verify", f"{self.base_passed()}^{{commit}}")
        self.assertEqual(passed_base, upstream_tip)

    def test_a_linked_worktree_caller_uses_its_own_upstream(self):
        self.add_origin_with_default_master()
        git(self.linked_worktree, "push", "-q", "-u", "origin", "linked")
        linked_tip = self.advance_origin("linked", 1)

        finished = self.run_lane(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.base_passed(), linked_tip)

    def test_without_origin_head_a_non_lane_run_behind_its_upstream_starts_from_the_tip(self):
        self.track_origin_master()
        upstream_tip = self.advance_origin("master", 1)
        git(self.main_checkout, "remote", "set-head", "origin", "--delete")

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.base_passed(), upstream_tip)
        self.assertIn("origin/HEAD unset; using the branch checked out here", finished.stderr)
        self.assertNotIn("branching off HEAD", finished.stderr)

    def advance_origin_leaving_tag_named_master(self, commits):
        """Advance origin's master, then add a remote tag named master on the old tip."""
        old_tip = git_output(self.main_checkout, "rev-parse", "HEAD")
        new_tip = self.advance_origin("master", commits)
        git(self.main_checkout, "push", "-q", "origin", f"{old_tip}:refs/tags/master")
        return new_tip

    def test_a_remote_tag_named_like_the_branch_does_not_hide_new_upstream_commits(self):
        self.track_origin_master()
        upstream_tip = self.advance_origin_leaving_tag_named_master(2)

        finished = self.run_lane(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("2 commit(s) behind origin/master", finished.stderr)
        self.assertEqual(self.base_passed(), upstream_tip)

    def test_a_local_tag_named_like_the_branch_does_not_hide_new_upstream_commits(self):
        self.track_origin_master()
        git(self.main_checkout, "tag", "master")
        upstream_tip = self.advance_origin("master", 2)

        finished = self.run_lane(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("2 commit(s) behind origin/master", finished.stderr)
        self.assertEqual(self.base_passed(), upstream_tip)

    def test_a_local_tag_named_like_the_remote_default_branch_does_not_hide_new_commits(self):
        self.add_origin_with_default_master()
        git(self.main_checkout, "tag", "origin/master")
        self.advance_origin("master", 2)

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "master", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("base master lacks 2 commit(s) of origin/master", finished.stderr)

    def test_a_remote_tag_named_like_the_default_branch_does_not_hide_new_commits(self):
        self.add_origin_with_default_master()
        self.advance_origin_leaving_tag_named_master(2)

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "master", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("base master lacks 2 commit(s) of origin/master", finished.stderr)

    def test_base_lacking_default_branch_commits_prints_count_and_base_and_creates(self):
        self.add_origin_with_default_master()
        self.advance_origin("master", 3)

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "master", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("base master lacks 3 commit(s) of origin/master", finished.stderr)
        self.assertTrue((self.root / "repo-new-thing").is_dir())
        self.assertEqual(self.base_passed(), "master")

    def test_base_holding_every_default_branch_commit_prints_nothing(self):
        self.add_origin_with_default_master()
        for case_name in ("equal", "ahead"):
            with self.subTest(case_name=case_name):
                if case_name == "ahead":
                    self.commit_empty(self.main_checkout, 1, "unpushed work")

                finished = self.run_herdr_worktree(self.main_checkout, "--base", "HEAD",
                                                   f"fix/new-thing-{case_name}")

                self.assertEqual(finished.returncode, 0, finished.stderr)
                self.assertNotIn("lacks", finished.stderr)
                self.assertNotIn("not checked", finished.stderr)

    def test_a_failed_default_branch_fetch_warns_and_still_counts(self):
        self.add_origin_with_default_master()
        self.advance_origin("master", 3)
        git(self.main_checkout, "fetch", "-q", "origin")
        self.break_origin()

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "master", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("fetch failed; comparing with the last known origin/master", finished.stderr)
        self.assertIn("base master lacks 3 commit(s) of origin/master", finished.stderr)

    def test_a_failed_fetch_with_no_last_known_ref_prints_one_not_checked_note_and_creates(self):
        git(self.main_checkout, "remote", "add", "origin", str(self.root / "no-such-remote"))
        git(self.main_checkout, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/master")

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "HEAD", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(finished.stderr.count("not checked"), 1, finished.stderr)
        self.assertEqual(finished.stderr.count("fetch failed"), 1, finished.stderr)
        self.assertIn("not checked: origin/master is absent (fetch failed)", finished.stderr)
        self.assertTrue((self.root / "repo-new-thing").is_dir())

    def test_explicit_base_head_on_an_ahead_and_behind_branch_is_neither_moved_nor_refused(self):
        self.track_origin_master()
        self.advance_origin("master", 2)
        self.commit_empty(self.main_checkout, 1, "unpushed work")

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "HEAD", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.base_passed(), "HEAD")
        self.assertNotIn("behind and", finished.stderr)

    def test_a_named_base_that_is_behind_origin_keeps_its_tip_and_is_not_refused(self):
        self.track_origin_master()
        self.advance_origin("master", 2)
        tip_before = git_output(self.main_checkout, "rev-parse", "refs/heads/master")

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "master", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.base_passed(), "master")
        self.assertEqual(git_output(self.main_checkout, "rev-parse", "refs/heads/master"), tip_before)
        self.assertEqual(git_output(self.main_checkout, "rev-parse", "HEAD"), tip_before)

    def test_base_without_origin_head_prints_one_not_checked_note(self):
        self.add_origin_with_default_master()
        git(self.main_checkout, "remote", "set-head", "origin", "--delete")

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "HEAD", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(finished.stderr.count("not checked"), 1, finished.stderr)

    def test_base_without_origin_prints_nothing(self):
        finished = self.run_herdr_worktree(self.main_checkout, "--base", "HEAD", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertNotIn("not checked", finished.stderr)
        self.assertNotIn("lacks", finished.stderr)

    def test_an_unresolvable_base_fails_before_the_sweep(self):
        sweep_calls = self.stub_recording_sweep()

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "no-such-ref", "fix/new-thing")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertIn("cannot resolve base no-such-ref", finished.stderr)
        self.assertFalse(sweep_calls.exists())
        self.assertFalse(self.herdr_args.exists())

    def test_a_fork_whose_pane_never_shows_claude_exits_non_zero_naming_the_pane_and_its_command(self):
        self.stub_fork(SHELL_PANE)
        watch_args = self.stub_watcher()

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Fix it.", "fix/new-thing",
                                           fork_start_timeout="1")

        self.assertNotEqual(finished.returncode, 0)
        self.assertIn("w1:p1", finished.stderr)
        self.assertIn(FORK_COMMAND, finished.stderr)
        time.sleep(0.5)
        self.assertFalse(watch_args.exists())

    def test_a_fork_whose_pane_shows_claude_starts_the_watcher_on_the_new_workspace(self):
        self.stub_fork(CLAUDE_PANE)
        watch_args = self.stub_watcher()

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.wait_for_file(watch_args)
        worktree = self.root / "repo-new-thing"
        self.assertEqual(watch_args.read_text().splitlines(),
                         ["w1", str(worktree), str(self.main_checkout), "w1:p1", "s1"])
        self.assertIn("herdr-worktree: watching workspace w1 for 120s; recovery steps go to", finished.stderr)

    def test_a_watcher_that_fails_leaves_its_message_in_the_watch_log(self):
        self.stub_fork(CLAUDE_PANE)
        write_stub(self.bin_dir / "herdr-worktree-watch", 'echo "watcher blew up" >&2\nexit 3')

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        watch_log = self.main_checkout / ".git" / "worktrees" / "repo-new-thing" / "herdr-worktree-watch.log"
        self.wait_for_file(watch_log)
        self.assertEqual(watch_log.read_text(), "watcher blew up\n")

    def stub_launcher(self, name):
        """A launcher that records its argv, one per line, then runs the command it was given."""
        launcher_args = self.root / f"{name}-args"
        write_stub(self.bin_dir / name, f'printf "%s\\n" "$@" > {launcher_args}\nexec "$@"')
        return launcher_args

    def path_without_setsid(self):
        """A folder of links to every command on PATH except setsid."""
        links = self.root / "path-without-setsid"
        links.mkdir()
        for path_dir in os.environ["PATH"].split(os.pathsep):
            if not os.path.isdir(path_dir):
                continue
            for name in os.listdir(path_dir):
                if name != "setsid" and not os.path.lexists(links / name):
                    os.symlink(os.path.join(path_dir, name), links / name)
        return str(links)

    def test_the_watcher_is_launched_through_setsid(self):
        self.stub_fork(CLAUDE_PANE)
        watch_args = self.stub_watcher()
        setsid_args = self.stub_launcher("setsid")

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.wait_for_file(setsid_args)
        self.assertEqual(setsid_args.read_text().splitlines()[0], str(self.bin_dir / "herdr-worktree-watch"))
        self.wait_for_file(watch_args)

    def test_the_watcher_falls_back_to_a_perl_setsid_when_setsid_is_missing(self):
        self.stub_fork(CLAUDE_PANE)
        watch_args = self.stub_watcher()
        perl_args = self.root / "perl-args"
        real_perl = shutil.which("perl")
        write_stub(self.bin_dir / "perl", f'printf "%s\\n" "$@" > {perl_args}\nexec {real_perl} "$@"')

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing",
                                           base_path=self.path_without_setsid())

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.wait_for_file(perl_args)
        perl_lines = perl_args.read_text().splitlines()
        self.assertEqual(perl_lines[0], "-MPOSIX")
        # The perl program is one multi-line argument, so it spans several lines of the record.
        separator = perl_lines.index("--")
        self.assertIn("POSIX::setsid()", "\n".join(perl_lines[2:separator]))
        self.assertEqual(perl_lines[separator + 1], str(self.bin_dir / "herdr-worktree-watch"))
        self.wait_for_file(watch_args)

    def test_a_fork_with_a_helper_not_yet_stowed_fails_naming_it_and_prints_no_watch_line(self):
        for helper in ("herdr-worktree-watch", "detach"):
            with self.subTest(helper=helper):
                self.stub_fork(CLAUDE_PANE)
                self.stub_watcher()
                (self.bin_dir / helper).chmod(0o644)
                self.addCleanup((self.bin_dir / helper).chmod, 0o755)

                finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.",
                                                   f"fix/new-thing-{helper}")

                self.assertNotEqual(finished.returncode, 0)
                self.assertIn(f"missing helpers: {self.bin_dir / helper};", finished.stderr)
                self.assertNotIn("watching workspace", finished.stderr)
                self.assertFalse((self.root / f"repo-new-thing-{helper}").exists())
                self.assertFalse(self.herdr_args.exists())

    def test_a_fork_with_both_helpers_missing_names_both_and_the_stow_command_for_the_real_checkout(self):
        spaced_bin_dir = self.root / "spaced bin"
        self.bin_dir.rename(spaced_bin_dir)
        self.bin_dir = spaced_bin_dir
        self.stub_fork(CLAUDE_PANE)
        (self.bin_dir / "detach").unlink()
        (self.bin_dir / "herdr-worktree-watch").unlink()
        checkout = self.root / "dotfiles checkout"
        real_bin = checkout / "scripts" / ".local" / "bin"
        real_bin.mkdir(parents=True)
        real_script = real_bin / "herdr-worktree"
        shutil.copy(HERDR_WORKTREE, real_script)
        copy_sourced_libs(checkout / "scripts" / ".local")
        # The library exists only beside the real script, so a source line that skips the links fails.
        shutil.rmtree(self.root / "lib")
        stowed_script = self.bin_dir / "herdr-worktree"
        stowed_script.unlink()
        stowed_script.symlink_to(os.path.relpath(real_script, self.bin_dir))

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertEqual(len(finished.stderr.splitlines()), 1, finished.stderr)
        escaped_bin_dir = str(self.bin_dir).replace(" ", chr(92) + " ")
        self.assertIn(f"{escaped_bin_dir}/detach {escaped_bin_dir}/herdr-worktree-watch;", finished.stderr)
        self.assertIn(f"stow -d {str(checkout).replace(' ', chr(92) + ' ')} -t \"$HOME\" -R scripts", finished.stderr)
        self.assertFalse((self.root / "repo-new-thing").exists())
        self.assertFalse(self.herdr_args.exists())

    def test_a_fork_with_a_bad_watch_wait_fails_before_creating_anything(self):
        self.stub_fork(CLAUDE_PANE)

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.",
                                           "fix/new-thing", watch_seconds="08")

        self.assertNotEqual(finished.returncode, 0)
        self.assertIn("HERDR_WORKTREE_WATCH_SECONDS must be a whole number of seconds, got: 08",
                      finished.stderr)
        self.assertFalse((self.root / "repo-new-thing").exists())
        self.assertFalse(self.herdr_args.exists())

    def test_a_fork_with_a_bad_fork_timeout_fails_before_creating_anything(self):
        self.stub_fork(CLAUDE_PANE)

        for bad_value in ("abc", "0"):
            with self.subTest(bad_value=bad_value):
                finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.",
                                                   "fix/new-thing", fork_start_timeout=bad_value)

                self.assertNotEqual(finished.returncode, 0)
                self.assertIn("HERDR_WORKTREE_FORK_TIMEOUT must be a whole number of seconds, at least 1, "
                              f"got: {bad_value}", finished.stderr)
                self.assertFalse((self.root / "repo-new-thing").exists())
                self.assertFalse(self.herdr_args.exists())

    def test_a_create_reply_without_a_workspace_id_exits_1_and_runs_no_pane_or_watcher_command(self):
        write_stub(self.bin_dir / "herdr", "echo '{\"result\":{}}'")
        other_calls = self.root / "other-calls"
        for name in ("herdr-dev", "herdr-worktree-watch"):
            write_stub(self.bin_dir / name, f'echo {name} >> {other_calls}')
        # The claim step asks the current pane for its session name, so that call is not a pane command here.
        write_stub(self.bin_dir / "herdr-api", f'[ "$*" = "pane current" ] || echo herdr-api >> {other_calls}')

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertIn('herdr-worktree: create reply has no workspace id: {"result":{}}', finished.stderr)
        time.sleep(0.5)
        self.assertFalse(other_calls.exists())

    def test_a_run_without_fork_starts_no_watcher(self):
        watch_args = self.stub_watcher()

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        time.sleep(0.5)
        self.assertFalse(watch_args.exists())
        self.assertNotIn("watching workspace", finished.stderr)

    def test_the_lane_sweep_runs_before_the_workspace_is_created(self):
        sweep_saw = self.root / "sweep-saw"
        sweep_body = (f"if [ -e {self.herdr_args} ]; then echo workspace-existed > {sweep_saw}; "
                      f"else echo first > {sweep_saw}; fi; echo closed-x")
        write_stub(self.bin_dir / "herdr-lane-sweep", sweep_body)

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(sweep_saw.read_text().strip(), "first")
        self.assertIn("closed-x", finished.stderr)
        self.assertNotIn("closed-x", finished.stdout)
        self.assertTrue(self.herdr_args.exists())

    def test_a_failing_lane_sweep_warns_and_the_run_goes_on(self):
        write_stub(self.bin_dir / "herdr-lane-sweep", "echo sweep-output; exit 1")

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("herdr-worktree: lane sweep failed; the run goes on", finished.stderr)
        self.assertIn("sweep-output", finished.stderr)
        self.assertTrue(self.herdr_args.exists())

    def stub_recording_sweep(self):
        """A sweep stub that appends a line to the returned file on each call."""
        sweep_calls = self.root / "sweep-calls"
        write_stub(self.bin_dir / "herdr-lane-sweep", f"echo called >> {sweep_calls}")
        return sweep_calls

    def test_the_lane_sweep_is_found_from_the_scripts_real_path_when_run_through_a_stow_symlink(self):
        real_bin = self.root / "dotfiles" / "scripts" / ".local" / "bin"
        real_bin.mkdir(parents=True)
        shutil.copy(HERDR_WORKTREE, real_bin / "herdr-worktree")
        copy_sourced_libs(real_bin.parent)
        sweep_calls = self.root / "stow-sweep-calls"
        write_stub(real_bin / "herdr-lane-sweep", f"echo called >> {sweep_calls}")
        linked_bin = self.root / "stow-bin"
        linked_bin.mkdir()
        (linked_bin / "herdr-worktree").symlink_to(real_bin / "herdr-worktree")

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing",
                                           script=linked_bin / "herdr-worktree")

        self.assertTrue(sweep_calls.exists(), finished.stderr)
        self.assertNotIn("lane sweep failed", finished.stderr)

    def test_a_run_with_a_bad_argument_never_calls_the_lane_sweep(self):
        sweep_calls = self.stub_recording_sweep()

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "fix/new-thing")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertIn("--fork needs a brief", finished.stderr)
        self.assertFalse(sweep_calls.exists())

    def test_a_run_outside_a_git_repo_never_calls_the_lane_sweep(self):
        sweep_calls = self.stub_recording_sweep()
        outside = self.root / "not-a-repo"
        outside.mkdir()

        finished = self.run_herdr_worktree(outside, "fix/new-thing")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertIn("not inside a git repo", finished.stderr)
        self.assertFalse(sweep_calls.exists())

    def test_a_fork_without_a_claude_pane_never_calls_the_lane_sweep(self):
        sweep_calls = self.stub_recording_sweep()
        write_stub(self.bin_dir / "herdr-api", "exit 0")

        finished = self.run_herdr_worktree(self.linked_worktree, "--fork", "--prompt", "Go on.", "fix/new-thing")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertIn("--fork needs a claude pane", finished.stderr)
        self.assertFalse(sweep_calls.exists())

    def test_help_names_the_recovery_steps(self):
        finished = self.run_herdr_worktree(self.linked_worktree, "--help")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("1. herdr worktree open --cwd", finished.stdout)
        self.assertIn("1. herdr-api workspace create --cwd <worktree>", finished.stdout)
        self.assertIn("2. herdr-dev --headless <worktree> <ws> <lane session id>", finished.stdout)
        self.assertIn("herdr-api workspace focus <ws> >/dev/null && ", finished.stdout)
        self.assertIn("CLAUDE_CODE_DISABLE_CRON=1 claude --resume", finished.stdout)
        self.assertNotIn("ws=$(", finished.stdout)


class HerdrDevTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = pathlib.Path(os.path.realpath(scratch.name))
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.herdr_calls = self.root / "herdr-calls"
        write_stub(self.bin_dir / "herdr-api", f"""printf '%s\\n' "$*" >> {self.herdr_calls}
case "$1 $2" in
    "workspace get") echo '{{"result":{{"workspace":{{"active_tab_id":"w1:t1"}}}}}}' ;;
    "pane list") echo '{{"result":{{"panes":[{{"tab_id":"w1:t1","pane_id":"w1:p1"}}]}}}}' ;;
    "pane split") echo '{{"result":{{"pane":{{"pane_id":"w1:p2"}}}}}}' ;;
    "tab create") echo '{{"result":{{"tab":{{"tab_id":"w1:t2"}},"root_pane":{{"pane_id":"w1:p3"}}}}}}' ;;
esac""")

    def run_herdr_dev(self, *args, directory=None):
        env = {key: value for key, value in os.environ.items() if key != "TUIOS_SOCKET"}
        env["HOME"] = str(self.root)
        env["PATH"] = f"{self.bin_dir}:{env['PATH']}"
        return subprocess.run([str(HERDR_DEV), str(directory or self.root), "w1", *args], env=env,
                              capture_output=True, text=True)

    def test_the_claude_command_is_typed_after_the_shell_prompt_shows_and_the_input_line_is_cleared(self):
        finished = self.run_herdr_dev("s1", "Fix it.")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        claude_pane_calls = [call for call in self.herdr_calls.read_text().splitlines() if " w1:p1" in call]
        typed = next(index for index, call in enumerate(claude_pane_calls) if call.startswith("pane send-text"))
        self.assertTrue(claude_pane_calls[typed - 2].startswith("pane wait-output"), claude_pane_calls)
        self.assertEqual(claude_pane_calls[typed - 1], "pane send-keys w1:p1 ctrl+u")

    def test_the_prompt_file_is_removed_only_after_claude_succeeds_and_both_go_to_stdout(self):
        finished = self.run_herdr_dev("s1", "Fix it.")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        claude_pane, claude_command = finished.stdout.splitlines()
        self.assertEqual(claude_pane, "w1:p1")
        prompt_match = re.search(r"cat '([^']+)'", claude_command)
        self.assertIsNotNone(prompt_match, claude_command)
        prompt_file = prompt_match.group(1)
        self.addCleanup(os.remove, prompt_file)
        self.assertEqual(pathlib.Path(prompt_file).read_text(), "Fix it.")
        self.assertTrue(claude_command.endswith(f"&& rm -f '{prompt_file}'"), claude_command)

    def test_the_fork_is_named_for_its_worktree_so_peers_can_tell_it_from_its_parent(self):
        finished = self.run_herdr_dev("s1", "Fix it.")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        claude_command = finished.stdout.splitlines()[1]
        prompt_match = re.search(r"cat '([^']+)'", claude_command)
        self.assertIsNotNone(prompt_match, claude_command)
        prompt_file = prompt_match.group(1)
        self.addCleanup(os.remove, prompt_file)
        expected_start = f"CLAUDE_CODE_DISABLE_CRON=1 claude --resume s1 --fork-session --name {self.root.name} -- "
        self.assertTrue(claude_command.startswith(expected_start), claude_command)

    def test_a_worktree_folder_with_shell_special_characters_is_typed_as_one_name_argument(self):
        folder_name = "my repo $x's"
        worktree = self.root / folder_name
        worktree.mkdir()

        finished = self.run_herdr_dev("s1", "Fix it.", directory=worktree)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        claude_command = finished.stdout.splitlines()[1]
        prompt_match = re.search(r"cat '([^']+)'", claude_command)
        self.assertIsNotNone(prompt_match, claude_command)
        prompt_file = prompt_match.group(1)
        self.addCleanup(os.remove, prompt_file)
        typed_words = shlex.split(claude_command)
        self.assertEqual(typed_words[typed_words.index("--name") + 1], folder_name)


if __name__ == "__main__":
    unittest.main()

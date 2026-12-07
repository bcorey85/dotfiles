"""Usage: land_lane.py <lane worktree> [--main <main checkout>] [--base master] [--remote origin]
       land_lane.py --help

Lands a lane branch on <remote>/<base> in one run. --main defaults to ~/dotfiles.
Steps, in order:
  0. A lane with uncommitted changes, tracked or untracked (ignored files excepted), stops the run.
  1. <main> must have <base> checked out (a detached HEAD or another branch stops the run).
  2. `git fetch <remote>` in the lane.
  3. Preflight: a file that <main> has changed (staged, unstaged, deleted, renamed, or untracked) and that the pull
     into <main> brings in, read against <main>'s own HEAD (the lane HEAD and <remote>/<base>, so commits <main> has
     not pulled count), stops the run, exit 1, before the merge, the lane push, the test result or the push.
  4. When <remote>/<base> is not an ancestor of the lane HEAD, merge it in the lane. When the lane has docs/changes
     and ~/agent-evals (or $AGENT_EVALS_DIR) has bin/build_changes.py, the docs/changes pages are rebuilt after a
     merge commit and folded into it when they changed (a fast-forward is never rewritten); a conflict that lies only
     in those pages is settled by that rebuild. Any
     other conflict is aborted and listed; a merge that fails for another reason is reported as that. Merged or not,
     the lane branch is then pushed to <remote> and the run waits for a green script-tests run on GitHub for that
     exact commit (github_run.py); a failed, cancelled, missing or pending run stops the run before the push to
     <base>. A caller may add checks between the merge and this step. Setting TEST_SOURCE to LOCAL_SUITE in this
     file restores the local suite: it is skipped only when a green suite receipt covers the tree (suite_receipt.py
     check); else it runs (`bash tests/run.sh`, under a memory cap when the machine can run one); a corrupt receipt
     row stops the run and a failing suite stops the run before the push.
  5. The main-on-<base> check and the preflight run again, since <main> may have changed during the wait for the test
     result. The lane must still be clean, on the same branch and at the same commit as after the merge in step 4;
     else the run stops, since the test result is not for what would be pushed.
  6. `git push <remote> <commit after the merge>:<base>`. A push rejected because <base> moved goes back to step 0;
     three attempts at most.
  7. `git -C <main> pull --no-rebase --ff-only` runs and its exit code is the exit code of this run.
Every stop in steps 0 to 6 prints the state, then `rerun: <command>` on its own line. A failure in step 7 prints
none.
Exit 0 prints one summary line, then the output of the pull. Bad arguments print this text to stderr and
exit 2."""
import argparse
import contextlib
import os
import pathlib
import posixpath
import shlex
import subprocess
import sys
import tempfile
from typing import NamedTuple

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS_DIR.parent / "lib")]
import file_lock
import github_run
import memory_cap_scope
import script_utils
import suite_receipt
import worktree_snapshot

MAX_ATTEMPTS = 3
LAND_LOCK_FILE = "land-lane.lock"
LAND_LOCK_TIMEOUT_SECONDS = github_run.RUN_TIMEOUT_SECONDS
SUITE_COMMAND = "bash tests/run.sh"
DEFAULT_MAIN = "~/dotfiles"
DEFAULT_BASE = "master"
DEFAULT_REMOTE = "origin"
TRACKED_PLANS_DIR = "docs/plans"
CHANGES_DIR = "docs/changes"
LOG_TAIL_LINES = 20
# Words git prints when a push is refused because the remote branch moved.
REJECTED_WORDS = ("non-fast-forward", "fetch first", "[rejected]")
GITHUB_RUN = "github-run"
LOCAL_SUITE = "local-suite"
LANE_PULL = ("pull", "--rebase=merges", "--no-autostash")
MAIN_PULL = ("pull", "--no-rebase", "--ff-only")
# Where the test result comes from. Set LOCAL_SUITE to run the suite on this machine instead.
TEST_SOURCE = GITHUB_RUN


class LandError(Exception):
    """A stop: the message names the state; main prints the recovery command after it. `to_user` is True when only
    the user can go on."""

    def __init__(self, message, to_user=False):
        super().__init__(message)
        self.to_user = to_user


class GitStepError(LandError):
    """A command the run needs failed or could not start."""


class GithubRunStopError(LandError):
    """The GitHub run for the commit is not green; the message names the state."""


class LaneState(NamedTuple):
    """The commit and branch that the test result (the suite, the receipt or the GitHub run) vouched for."""
    head: str
    branch: str


class PushRejectedError(Exception):
    """The remote branch moved since the fetch; the run starts over."""


def land_git(repo, *arguments, check=True):
    """The finished `git <arguments>` in repo; with check, a failure raises GitStepError naming the command."""
    return script_utils.run_or_raise(["git", *arguments], GitStepError, cwd=repo, check=check)


def land_git_text(repo, *arguments):
    """The stripped standard output of `git <arguments>` in repo."""
    return land_git(repo, *arguments).stdout.strip()


def dirty_files(repo):
    """{path: status code} of every dirty file in repo."""
    try:
        codes, _origins = worktree_snapshot.status_entries(pathlib.Path(repo), strict=True)
    except script_utils.GitCallError as error:
        raise GitStepError(str(error)) from error
    return codes


def dirty_merge_paths(repo, revision):
    """The paths in `repo` that merging `revision` would touch and that hold local changes."""
    dirty = script_utils.diff_paths(repo, "HEAD")
    if dirty is None:
        raise GitStepError(f"git diff HEAD failed in {repo}")
    touched = script_utils.diff_paths(repo, f"HEAD...{revision}")
    if touched is None:
        raise GitStepError(f"git diff HEAD...{revision} failed in {repo}")
    untracked = script_utils.untracked_paths(repo)
    if untracked is None:
        raise GitStepError(f"git ls-files --others failed in {repo}")
    return sorted((dirty | set(untracked)) & touched)


def preflight(main, *incoming):
    """Stop when <main> holds local changes to a file the pull into <main> brings in. A revision of `incoming` (the
    lane HEAD, <remote>/<base>) is read against <main>'s own HEAD, so commits <main> has not pulled count too; a
    rename's old name counts as well as its new one."""
    overlapping = set()
    for revision in incoming:
        overlapping.update(dirty_merge_paths(main, revision))
    if not overlapping:
        return
    print("\n".join(f"  {name}" for name in sorted(overlapping)))
    raise LandError(f"{main} has local changes to files this pull brings in; commit them or set them aside "
                    f"in {main}")


def change_pages_builder(lane):
    """build_changes.py of agent-evals when the lane has docs/changes and that script exists, else None."""
    builder = script_utils.agent_evals_dir() / "bin" / "build_changes.py"
    if not (pathlib.Path(lane) / CHANGES_DIR).is_dir() or not builder.is_file():
        return None
    return builder


def is_change_page(name):
    """True for a page build_changes.py writes: a file right in docs/changes, never a note under it."""
    return posixpath.dirname(name) == CHANGES_DIR


def rebuild_change_pages(lane, builder, undo):
    """Rebuild the docs/changes pages and stage them; a failed build runs `undo` (the git arguments that put the lane
    back) and stops."""
    root = pathlib.Path(lane) / CHANGES_DIR
    built = script_utils.run_or_raise([sys.executable, str(builder), "--root", str(root)], GitStepError, cwd=lane)
    if built.returncode != 0:
        land_git(lane, *undo)
        output_lines = (built.stdout + built.stderr).strip().splitlines()
        print("\n".join(output_lines[-LOG_TAIL_LINES:]))
        raise LandError(f"rebuilding {CHANGES_DIR} after the merge failed (exit {built.returncode}); the merge was "
                        f"undone; merge by hand in {lane}")
    land_git(lane, "add", "-A", "--", CHANGES_DIR)


def amend_rebuilt_pages_into_merge(lane):
    """Fold the staged docs/changes pages into the merge commit when the rebuild changed any."""
    staged = land_git(lane, "diff", "--cached", "--quiet", check=False)
    if staged.returncode == 0:
        return
    land_git(lane, "commit", "--amend", "--no-edit", "--no-verify", "-q")


def made_merge_commit(lane, pre_merge_head):
    """True when the merge just made a merge commit, not a fast-forward to a base commit or a no-op."""
    head, *parents = land_git_text(lane, "rev-list", "--parents", "-n", "1", "HEAD").split()
    if head == pre_merge_head:
        return False
    if len(parents) != 2:
        return False
    return parents[0] == pre_merge_head


def conflicted_paths(lane):
    listed = land_git(lane, "diff", "--name-only", "--diff-filter=U", "-z", check=False)
    return [name for name in listed.stdout.split("\0") if name]


def merge_base_into_lane(lane, base_ref, remote_base):
    """Merge the full ref `base_ref` of <remote>/<base> into the lane and rebuild the docs/changes pages; abort and
    raise on a conflict the rebuild cannot settle, report any other failure as itself. `remote_base` is the name the
    messages print."""
    pre_merge_head = land_git_text(lane, "rev-parse", "HEAD")
    merged = land_git(lane, "merge", "--no-edit", base_ref, check=False)
    builder = change_pages_builder(lane)
    if merged.returncode == 0:
        if builder is not None and made_merge_commit(lane, pre_merge_head):
            rebuild_change_pages(lane, builder, ("reset", "--hard", pre_merge_head))
            amend_rebuilt_pages_into_merge(lane)
        return
    conflicted = conflicted_paths(lane)
    if not conflicted:
        raise LandError(f"merging {remote_base} into {lane} failed without a conflict: "
                        f"{merged.stderr.strip() or merged.stdout.strip()}; nothing was aborted; "
                        f"inspect with `git -C {shlex.quote(lane)} status`")
    settled_by_rebuild = builder is not None and all(is_change_page(name) for name in conflicted)
    if not settled_by_rebuild:
        land_git(lane, "merge", "--abort")
        raise LandError(f"merging {remote_base} conflicts in {', '.join(conflicted)}; merge aborted; "
                        f"merge {remote_base} in {lane} by hand")
    rebuild_change_pages(lane, builder, ("merge", "--abort"))
    # `git merge` runs no pre-commit hook on its merge commit, and the build has just checked the ledger.
    land_git(lane, "commit", "--no-edit", "--no-verify")


def remote_base_ref(remote_base):
    """The full ref of <remote>/<base>, so a tag or branch named like it cannot stand in for it."""
    return f"refs/remotes/{remote_base}"


def receipt_covers_tree(lane, remote_base):
    """True when suite_receipt.check says the lane HEAD needs no suite run; an unreadable receipt is a stop."""
    try:
        code, _message = suite_receipt.check(lane, "HEAD", remote_base_ref(remote_base))
    except suite_receipt.ReceiptRowError as error:
        raise LandError(f"{error}; repair or remove that row") from error
    except suite_receipt.ReceiptError as error:
        raise GitStepError(str(error)) from error
    return code == suite_receipt.EXIT_SKIP


def run_suite(lane):
    """Run the suite in the lane; a failure raises LandError naming the log tail."""
    log_handle, log_name = tempfile.mkstemp(prefix="land-lane-suite-", suffix=".log")
    command, use_shell = memory_cap_scope.shell_popen_args(SUITE_COMMAND)
    with os.fdopen(log_handle, "w") as log_file:
        finished = subprocess.run(command, shell=use_shell, cwd=lane, stdout=log_file, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL, check=False)
    if finished.returncode == 0:
        pathlib.Path(log_name).unlink()
        return
    log_lines = pathlib.Path(log_name).read_text(errors="replace").splitlines()
    print("\n".join(log_lines[-LOG_TAIL_LINES:]))
    raise LandError(f"the suite failed (exit {finished.returncode}); nothing was pushed; "
                    f"fix it in {lane} (log {log_name})")


def test_or_skip(lane, remote_base):
    """Run the suite unless a green suite receipt covers the tree; the summary phrase."""
    if receipt_covers_tree(lane, remote_base):
        return "suite skipped on receipt"
    run_suite(lane)
    return "suite ran"


def tests_pass(lane, remote, remote_base, vouched):
    """The one test result for a lane commit, for land_lane and the merge gate alike: the summary phrase, or a
    LandError. TEST_SOURCE picks a green GitHub run on the exact commit or the local suite."""
    if TEST_SOURCE == LOCAL_SUITE:
        return test_or_skip(lane, remote_base)
    base = remote_base.removeprefix(f"{remote}/")
    try:
        return github_run.require_green_run(lane, remote, vouched.branch, vouched.head, base)
    except github_run.GithubRunError as error:
        raise GithubRunStopError(str(error), to_user=error.to_user) from error


def merge_if_behind(lane, base_ref, remote_base):
    """Step 4, the merge half. The summary phrase for it. `base_ref` is the full ref, so a tag or branch named like
    <remote>/<base> cannot stand in for it."""
    if script_utils.is_ancestor(lane, base_ref, "HEAD"):
        return "no merge"
    merge_base_into_lane(lane, base_ref, remote_base)
    return "merged"


def push_lane(lane, remote, base, commit):
    pushed = land_git(lane, "push", remote, f"{commit}:{base}", check=False)
    if pushed.returncode == 0:
        return
    if any(word in pushed.stderr for word in REJECTED_WORDS):
        raise PushRejectedError(pushed.stderr.strip())
    raise LandError(f"the push of {lane} to {remote}/{base} failed: {pushed.stderr.strip()}; "
                    "fix the cause")


def checked_out_branch(repo):
    """The branch repo has checked out, or "" for a detached HEAD; a git failure raises GitStepError."""
    branch = script_utils.current_branch(repo)
    if branch is None:
        raise GitStepError(f"git branch --show-current failed in {repo}")
    return branch


def stop_on_dirty_lane(lane):
    """Only a commit is tested and pushed, so tracked changes and new files that are not ignored would be left out."""
    codes = dirty_files(lane)
    if codes:
        raise LandError(f"{lane} has uncommitted changes; commit or set them aside in {lane}")


def stop_unless_main_has_base(main, base):
    """The pull into <main> only brings in <base> when <main> has <base> checked out."""
    branch = checked_out_branch(main)
    if branch == base:
        return
    held = f"branch {branch}" if branch else "a detached HEAD"
    raise LandError(f"{main} has {held} checked out, not {base}; check out {base} in {main}")


def read_lane_state(lane):
    return LaneState(head=land_git_text(lane, "rev-parse", "HEAD"), branch=checked_out_branch(lane))


def stop_if_lane_moved(lane, vouched):
    """The commit that the test result vouched for is the one to push; a lane that committed, switched branch or left
    changes behind during the suite or the GitHub run means the push would send untested work."""
    now = read_lane_state(lane)
    if now != vouched:
        raise LandError(f"{lane} moved during the suite or the GitHub run (was {vouched.head[:12]} on "
                        f"{vouched.branch or 'a detached HEAD'}, now {now.head[:12]} on "
                        f"{now.branch or 'a detached HEAD'}); nothing was pushed to the base branch; "
                        "commit that work and rerun")
    stop_on_dirty_lane(lane)


class LandedPass(NamedTuple):
    """What a finished pass pushed: the summary phrase for the merge and the test result, and the commit."""
    outcome: str
    commit: str


def stop_on_tracked_plan_files(lane):
    """Stop when the lane tracks any file under docs/plans/, printing the line that removes it from the index."""
    tracked = land_git_text(lane, "ls-files", "--", TRACKED_PLANS_DIR)
    if not tracked:
        return
    quoted = shlex.quote(str(lane))
    raise LandError(
        f"{lane} tracks files under {TRACKED_PLANS_DIR}/; remove them before landing: "
        f"git -C {quoted} rm -r --cached {TRACKED_PLANS_DIR} && git -C {quoted} commit -m 'untrack {TRACKED_PLANS_DIR}'"
    )


def land_once(lane, main, remote, base, check_pass=None, before_push=None, push_guard=None):
    """One pass of steps 0 to 6; the LandedPass. `check_pass(lane, remote_base, vouched)` runs between the merge
    and the test result and stops the run by raising; an exception other than PushRejectedError goes to the caller.
    `push_guard`, when given, returns a context manager held across the post-test checks and push; `before_push` runs
    inside it before the push."""
    remote_base = f"{remote}/{base}"
    base_ref = remote_base_ref(remote_base)
    stop_on_dirty_lane(lane)
    stop_unless_main_has_base(main, base)
    land_git(lane, "fetch", remote)
    pre_merge_head = land_git_text(lane, "rev-parse", "HEAD")
    preflight(main, pre_merge_head, base_ref)
    merge_phrase = merge_if_behind(lane, base_ref, remote_base)
    vouched = read_lane_state(lane)
    try:
        stop_on_tracked_plan_files(lane)
        if check_pass is not None:
            check_pass(lane, remote_base, vouched)
    except Exception:
        if merge_phrase == "merged":
            land_git(lane, "reset", "--hard", pre_merge_head)
        raise
    outcome = f"{merge_phrase}, {tests_pass(lane, remote, remote_base, vouched)}"
    guard = push_guard() if push_guard is not None else contextlib.nullcontext()
    with guard:
        if before_push is not None:
            before_push()
        stop_unless_main_has_base(main, base)
        preflight(main, vouched.head)
        stop_if_lane_moved(lane, vouched)
        push_lane(lane, remote, base, vouched.head)
    return LandedPass(outcome=outcome, commit=vouched.head)


def land_lock_path(main):
    """Path of the repo-scoped lock file serializing land() runs on <main>'s git common dir."""
    common_dir = land_git_text(main, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return pathlib.Path(common_dir) / LAND_LOCK_FILE


@contextlib.contextmanager
def hold_land_lock(main):
    """Hold the per-repo land lock across the land loop, turning a timeout into a LandError."""
    lock_path = land_lock_path(main)
    try:
        with file_lock.hold_exclusive(lock_path, LAND_LOCK_TIMEOUT_SECONDS):
            yield
    except file_lock.LockTimeoutError as error:
        raise LandError(str(error)) from error


def land(lane, main, remote, base, check_pass=None, before_push=None, push_guard=None):
    """Steps 0 to 6, up to MAX_ATTEMPTS passes; the LandedPass of the pass that pushed."""
    with hold_land_lock(main):
        for _attempt in range(MAX_ATTEMPTS):
            try:
                return land_once(lane, main, remote, base, check_pass, before_push=before_push, push_guard=push_guard)
            except PushRejectedError as rejected:
                last_cause = str(rejected)
    raise LandError(f"{remote}/{base} moved during all {MAX_ATTEMPTS} attempts ({last_cause})")


def pull_checkout(checkout, pull_arguments=LANE_PULL):
    """Run `git pull <pull_arguments>` (the lane form `--rebase=merges --no-autostash` by default) on a checkout when
    it tracks an upstream; its exit code."""
    sys.stdout.flush()
    has_upstream = subprocess.run(
        ["git", "-C", str(checkout), "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"],
        capture_output=True, text=True, check=False,
    )
    if has_upstream.returncode != 0:
        return 0
    pulled = subprocess.run(["git", "-C", str(checkout), *pull_arguments], check=False)
    return pulled.returncode


def pull_main(main_checkout):
    """Step 7: run `git pull --no-rebase --ff-only` on <main>; its exit code."""
    return pull_checkout(main_checkout, MAIN_PULL)


def stop_message(stop, lane, main_checkout):
    """The line a stop prints: a git step failure adds the commands that inspect the two folders."""
    if isinstance(stop, GitStepError):
        quoted_lane = shlex.quote(str(lane))
        quoted_main = shlex.quote(str(main_checkout))
        return f"{stop}; inspect with `git -C {quoted_lane} status` and `git -C {quoted_main} status`"
    return str(stop)


def read_land_lane_arguments(argv):
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("lane")
    parser.add_argument("--main", default=DEFAULT_MAIN)
    parser.add_argument("--base", default=DEFAULT_BASE)
    parser.add_argument("--remote", default=DEFAULT_REMOTE)
    return parser.parse_args(argv)


def main(argv):
    if script_utils.help_requested(argv):
        print(__doc__)
        return 0
    try:
        args = read_land_lane_arguments(argv)
    except SystemExit:
        print(__doc__, file=sys.stderr)
        return 2
    lane = str(pathlib.Path(args.lane).expanduser().resolve())
    main_checkout = str(pathlib.Path(args.main).expanduser().resolve())
    script_path = str(pathlib.Path(__file__).resolve())
    rerun_command = shlex.join(["python3", script_path, lane, "--main", main_checkout, "--base", args.base,
                                "--remote", args.remote])
    try:
        landed = land(lane, main_checkout, args.remote, args.base)
    except LandError as stop:
        print(f"land_lane: {stop_message(stop, lane, main_checkout)}")
        print(f"rerun: {rerun_command}")
        return 1
    print(f"land_lane: {landed.outcome}; pushed {landed.commit[:7]} to {args.remote}/{args.base}")
    return pull_main(main_checkout)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

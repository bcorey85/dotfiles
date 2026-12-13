"""Usage: land_lane.py <lane worktree> [--base master] [--remote origin] [--local-tests]
       land_lane.py --help

Lands a checked lane and confirms its PR, or resumes cleanup after a confirmed merge. <main> is read from the
lane's git common dir. The test workflow is read from the lane (script-tests.yml, else suite.yml). A push that starts
no workflow run (agent-evals runs suite.yml only for bin/**, ruff.toml and the workflow file) gets a workflow_dispatch
run after 120 seconds with none. Landing waits for that run to pass on the exact lane head.
Steps, in order:
  0. A lane with uncommitted changes, tracked or untracked (ignored files excepted), stops the run.
  1. <main> must have <base> checked out (a detached HEAD or another branch stops the run).
     GitHub publication requires an active claim on a regular, open PR to the default branch. A confirmed merge
     at the checked-out head skips the publish checks and attempts cleanup. An unverified network destination
     stops the run.
  2. `git fetch <remote>` in the lane.
  3. Preflight: a file that <main> has changed (staged, unstaged, deleted, renamed, or untracked) and that the pull
     into <main> brings in, read against <main>'s own HEAD (the lane HEAD and <remote>/<base>, so commits <main> has
     not pulled count), stops the run, exit 1, before the merge, the lane push, the test result or the push.
  4. Stop if a review is running in the lane. When <remote>/<base> is not an ancestor of the lane HEAD, merge it
     in the lane. A conflict is left in progress in the lane and listed, so the lane session resolves it,
     commits the merge and reruns land_lane instead of a human hand-off; a merge that fails for
     another reason is reported as that.
     Merged or not, the lane branch is then pushed to
     <remote> and the run waits for a green run of the lane repo's test workflow on GitHub for that exact commit
     (github_run.py); a failed, cancelled, missing or pending run stops the run before the push to <base>. A failed
     run that is already finished when the wait starts gets its failed jobs rerun once, and the new attempt must end
     green. A caller may add checks
     between the merge and this step. With --local-tests (fast-track hotfix lanes only) the local suite replaces the
     GitHub run: it is skipped only when a green suite receipt covers the tree (suite_receipt.py check); else it runs
     (`bash tests/run.sh`, under a memory cap when the machine can run one); a corrupt receipt row stops the run and
     a failing suite stops the run before the push.
  5. The main-on-<base> check and the preflight run again, since <main> may have changed during the wait for the test
     result. The lane must still be clean, on the same branch and at the same commit as after the merge in step 4;
     else the run stops, since the test result is not for what would be pushed.
  6. Recheck the base and merge the checked PR head through GitHub under the repository's rules. Only the approved
     private bcorey85/agent-evals clone uses a non-force update; local file remotes retain the direct path.
     Restart checks on detected base changes, up to three attempts total. Non-strict CI can still let GitHub merge
     the tested head into a base updated after the final check. If GitHub cannot confirm a PR merge,
     return 1 without cleanup or pulling the main checkout even if publication succeeded.
  7. `git -C <main> pull --no-rebase --ff-only` runs and its exit code is the exit code of this run.
Every stop in steps 0 to 6 prints the state, then `rerun: <command>` on its own line. A failure in step 7 prints
none.
Exit 0 prints one summary line, then the output of the pull. Bad arguments print this text to stderr and
exit 2."""

import argparse
import contextlib
import os
import pathlib
import shlex
import subprocess
import sys
import tempfile
from typing import NamedTuple

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS_DIR.parent / "lib"), str(TOOLS_DIR.parent / "code")]
import code_wait
import file_lock
import github_run
import lane_pr
import memory_cap_scope
import script_utils
import suite_receipt
import suite_receipts
import worktree_snapshot

MAX_ATTEMPTS = 3
LAND_LOCK_FILE = "land-lane.lock"
LAND_LOCK_TIMEOUT_SECONDS = github_run.RUN_TIMEOUT_SECONDS
SUITE_COMMAND = "bash tests/run.sh"
DEFAULT_BASE = "master"
DEFAULT_REMOTE = "origin"
TRACKED_PLANS_DIR = "docs/plans"
LOG_TAIL_LINES = 20
# Words git prints when a push is refused because the remote branch moved.
REJECTED_WORDS = ("non-fast-forward", "fetch first", "[rejected]")
GITHUB_RUN = "github-run"
LOCAL_SUITE = "local-suite"
LANE_PULL = ("pull", "--rebase=merges", "--no-autostash")
MAIN_PULL = ("pull", "--no-rebase", "--ff-only")
LOCAL_TESTS_FLAG = "--local-tests"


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
    raise LandError(f"{main} has local changes to files this pull brings in; commit them or set them aside in {main}")


def merge_base_into_lane(lane, base_ref, remote_base):
    """Merge the full ref `base_ref` of <remote>/<base> into the lane; abort and raise on a conflict, report any other
    failure as itself. `remote_base` is the name the messages print."""
    merged = land_git(lane, "merge", "--no-edit", base_ref, check=False)
    if merged.returncode == 0:
        return
    listed = land_git(lane, "diff", "--name-only", "--diff-filter=U", "-z", check=False)
    conflicted = [name for name in listed.stdout.split("\0") if name]
    if not conflicted:
        raise LandError(
            f"merging {remote_base} into {lane} failed without a conflict: "
            f"{merged.stderr.strip() or merged.stdout.strip()}; nothing was aborted; "
            f"inspect with `git -C {shlex.quote(lane)} status`"
        )
    raise LandError(
        f"merging {remote_base} conflicts in {', '.join(conflicted)}; "
        f"merge left in progress in {lane}; resolve the conflicts there, commit the merge, "
        "then rerun land_lane"
    )


def unmerged_paths(lane):
    """The paths with a merge conflict still open in the lane."""
    listed = land_git(lane, "diff", "--name-only", "--diff-filter=U", "-z", check=False)
    return [name for name in listed.stdout.split("\0") if name]


def stop_on_unfinished_merge(lane):
    """A merge an earlier stopped landing left in the lane: name what remains before anything else reads the lane."""
    if land_git(lane, "rev-parse", "--verify", "--quiet", "MERGE_HEAD", check=False).returncode != 0:
        return
    conflicted = unmerged_paths(lane)
    if conflicted:
        raise LandError(
            f"{lane} has a merge in progress with unresolved conflicts ({', '.join(conflicted)}); "
            "resolve them, commit the merge, then rerun land_lane"
        )
    raise LandError(f"{lane} has a merge in progress; commit the resolved merge, then rerun land_lane")


def remote_base_ref(remote_base):
    """The full ref of <remote>/<base>, so a tag or branch named like it cannot stand in for it."""
    return f"refs/remotes/{remote_base}"


def receipt_covers_tree(lane, remote_base):
    """True when suite_receipt.check says the lane HEAD needs no suite run; an unreadable receipt is a stop."""
    try:
        code, _message = suite_receipt.check(lane, "HEAD", remote_base_ref(remote_base))
    except suite_receipts.ReceiptRowError as error:
        raise LandError(f"{error}; repair or remove that row") from error
    except suite_receipts.ReceiptError as error:
        raise GitStepError(str(error)) from error
    return code == suite_receipt.EXIT_SKIP


def run_suite(lane):
    """Run the suite in the lane; a failure raises LandError naming the log tail."""
    log_handle, log_name = tempfile.mkstemp(prefix="land-lane-suite-", suffix=".log")
    command, use_shell = memory_cap_scope.shell_popen_args(SUITE_COMMAND)
    with os.fdopen(log_handle, "w") as log_file:
        finished = subprocess.run(
            command,
            shell=use_shell,
            cwd=lane,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            check=False,
        )
    if finished.returncode == 0:
        pathlib.Path(log_name).unlink()
        return
    log_lines = pathlib.Path(log_name).read_text(errors="replace").splitlines()
    print("\n".join(log_lines[-LOG_TAIL_LINES:]))
    raise LandError(
        f"the suite failed (exit {finished.returncode}); nothing was pushed; fix it in {lane} (log {log_name})"
    )


def test_or_skip(lane, remote_base):
    """Run the suite unless a green suite receipt covers the tree; the summary phrase."""
    if receipt_covers_tree(lane, remote_base):
        return "suite skipped on receipt"
    run_suite(lane)
    return "suite ran"


def tests_pass(lane, remote, remote_base, vouched, test_source=GITHUB_RUN):
    """The one test result for a lane commit, for land_lane and the merge gate alike: the summary phrase, or a
    LandError. `test_source` picks a green GitHub run on the exact commit (GITHUB_RUN) or the local suite
    (LOCAL_SUITE)."""
    if test_source == LOCAL_SUITE:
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
    pushed = land_git(lane, "push", remote, f"{commit}:refs/heads/{base}", check=False)
    if pushed.returncode == 0:
        return
    if any(word in pushed.stderr for word in REJECTED_WORDS):
        raise PushRejectedError(pushed.stderr.strip())
    raise LandError(f"the push of {lane} to {remote}/{base} failed: {pushed.stderr.strip()}; fix the cause")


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


def stop_on_active_review(lane):
    """A review recorded for this worktree must finish before landing changes the worktree."""
    pid = code_wait.running_review_pid(lane)
    if pid is not None:
        raise LandError(f"a review is running in {lane} (PID {pid}); wait for it to finish, then rerun")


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
        raise LandError(
            f"{lane} moved during the suite or the GitHub run (was {vouched.head[:12]} on "
            f"{vouched.branch or 'a detached HEAD'}, now {now.head[:12]} on "
            f"{now.branch or 'a detached HEAD'}); nothing was pushed to the base branch; "
            "commit that work and rerun"
        )
    stop_on_dirty_lane(lane)


class LandedPass(NamedTuple):
    """The landing outcome, the commit that landed on the base, and the PR URL, if any."""

    outcome: str
    commit: str
    pr: str = ""


def stop_on_tracked_plan_files(lane, base_ref):
    """Stop when the lane adds a tracked file under docs/plans/ and `base_ref` tracks none there, printing the line
    that removes only the added files from the index. A repo whose base already tracks its plans (agent-evals) lands
    its plan files."""
    base_plans = land_git_text(lane, "ls-tree", base_ref, "--", TRACKED_PLANS_DIR)
    if base_plans:
        return
    listed = land_git(lane, "diff", "--name-only", "-z", "--diff-filter=A", base_ref, "HEAD", "--", TRACKED_PLANS_DIR)
    added = [name for name in listed.stdout.split("\0") if name]
    if not added:
        return
    quoted = shlex.quote(str(lane))
    raise LandError(
        f"{lane} tracks files under {TRACKED_PLANS_DIR}/; remove them before landing: "
        f"git -C {quoted} rm -r --cached {shlex.join(added)} && git -C {quoted} commit -m 'untrack {TRACKED_PLANS_DIR}'"
    )


def land_once(
    lane,
    main,
    remote,
    base,
    check_pass=None,
    before_push=None,
    push_guard=None,
    test_source=GITHUB_RUN,
    on_pr_publish=None,
    required_claim=None,
):
    """One pass of steps 0 to 6; the LandedPass. `check_pass(lane, remote_base, vouched, repo)` runs between the merge
    and the test result and stops the run by raising; an exception other than PushRejectedError goes to the caller.
    `push_guard`, when given, returns a context manager held across the post-test checks and push; `before_push` runs
    inside it before the push. `test_source` is GITHUB_RUN or LOCAL_SUITE (see tests_pass)."""
    remote_base = f"{remote}/{base}"
    base_ref = remote_base_ref(remote_base)
    stop_on_unfinished_merge(lane)
    stop_on_dirty_lane(lane)
    stop_unless_main_has_base(main, base)
    state = read_lane_state(lane)
    repo, pr = lookup_landing_pr(lane, remote, base, state)
    if required_claim and (
        not pr or pr["state"] != "OPEN" or pr["claim"][0] != required_claim or pr["target"][1] != "native"
    ):
        raise LandError(f"expected a protected open PR claimed by {required_claim}; nothing published")
    resumed = complete_pr_landing(lane, remote, state, pr, "already merged")
    if resumed is not None:
        return resumed
    land_git(lane, "fetch", remote)
    checked_base = land_git_text(lane, "rev-parse", base_ref) if pr else None
    if pr and pr["headRefOid"] == state.head and script_utils.is_ancestor(lane, state.head, base_ref):
        raise LandError(f"{pr['url']} is still open although its head is on {remote}/{base}; no base update attempted")

    pre_merge_head = land_git_text(lane, "rev-parse", "HEAD")
    preflight(main, pre_merge_head, base_ref)
    stop_on_active_review(lane)
    merge_phrase = merge_if_behind(lane, base_ref, remote_base)
    vouched = read_lane_state(lane)
    try:
        stop_on_tracked_plan_files(lane, base_ref)
        if check_pass is not None:
            check_pass(lane, remote_base, vouched, repo)
    except Exception:
        if merge_phrase == "merged":
            land_git(lane, "reset", "--hard", pre_merge_head)
        raise
    if pr and test_source == LOCAL_SUITE and not pr["claim"][1]:
        raise LandError(f"{pr['url']} needs exact-commit GitHub CI; local tests are only for claimed hotfixes")
    test_phrase = tests_pass(lane, remote, remote_base, vouched, test_source)
    outcome = f"{merge_phrase}, {test_phrase}"
    guard = push_guard() if push_guard is not None else contextlib.nullcontext()
    with guard:
        if before_push is not None:
            before_push()
        stop_unless_main_has_base(main, base)
        preflight(main, vouched.head)
        stop_if_lane_moved(lane, vouched)
        if pr:
            return publish_pr(lane, remote, base, checked_base, vouched, pr, outcome, test_source, on_pr_publish)
        push_lane(lane, remote, base, vouched.head)
    return LandedPass(outcome=outcome, commit=vouched.head)


def lookup_landing_pr(lane, remote, base, state):
    try:
        repo, pr = lane_pr.landing_pr(lane, remote, base, state.branch, state.head)
        check_pr_target(lane, repo, base, pr)
    except lane_pr.RemoteLookupError as error:
        raise GitStepError(str(error)) from error
    except (lane_pr.LanePRError, github_run.GithubRunError) as error:
        raise LandError(str(error)) from error
    return repo, pr


def check_pr_target(lane, repo, base, pr):
    if not repo:
        return
    if not pr:
        raise LandError("GitHub landing requires its regular issue PR; no base update attempted")
    if pr["state"] == "MERGED":
        return
    if lane_pr.github_default_branch(lane, repo) != base:
        raise LandError(f"{pr['url']} must target the GitHub default branch")
    pr["claim"] = lane_pr.active_pr_claim(lane, pr)
    if not pr["claim"]:
        raise LandError(f"{pr['url']} must be recorded by an open issue's claim before landing")
    pr["target"] = (repo, lane_pr.landing_policy(lane, repo, base))


def resume_pr_landing(lane, remote, base, state):
    _, pr = lookup_landing_pr(lane, remote, base, state)
    return complete_pr_landing(lane, remote, state, pr, "already merged")


def complete_pr_landing(lane, remote, state, pr, outcome):
    if not pr or pr["state"] != "MERGED":
        return None
    if pr["headRefOid"] != state.head:
        raise LandError(f"{pr['url']} is merged but does not match the checked-out lane head")
    cleanup = lane_pr.cleanup_branch(lane, remote, state.branch, state.head)
    commit = (pr.get("mergeCommit") or {}).get("oid", state.head)
    return LandedPass(f"{outcome}; {cleanup}", commit, pr["url"])


def publish_pr(lane, remote, base, checked_base, state, expected, outcome, test_source, on_pr_publish):
    url = expected["url"]
    if test_source == LOCAL_SUITE:
        try:
            github_run.push_lane_branch(lane, remote, state.branch, state.head)
        except github_run.GithubRunError as error:
            raise LandError(str(error)) from error
    _, pr = lookup_landing_pr(lane, remote, base, state)
    if (
        not pr
        or pr["url"] != url
        or pr["headRefOid"] != state.head
        or pr["state"] != "OPEN"
        or pr["claim"] != expected["claim"]
        or pr["target"] != expected["target"]
    ):
        raise LandError(f"{url} changed since testing started; no base update attempted")
    stop_if_lane_moved(lane, state)
    commit = publish_checked_pr(lane, remote, base, checked_base, state, pr)
    if on_pr_publish is not None:
        on_pr_publish(commit)
    try:
        _, pr = lookup_landing_pr(lane, remote, base, state)
    except LandError as error:
        raise LandError(
            f"published tested {state.head[:12]} to {remote}/{base}; cannot confirm {url}: {error}"
        ) from error
    same_pr = pr if pr and pr["url"] == url and pr["headRefOid"] == state.head else None
    landed = complete_pr_landing(lane, remote, state, same_pr, outcome)
    if not landed:
        raise LandError(f"published tested {state.head[:12]} to {remote}/{base}; {url} not yet confirmed merged")
    return landed._replace(commit=commit)


def stop_on_remote_base_change(lane, remote, base, checked_base):
    ref = f"refs/heads/{base}"
    current = land_git_text(lane, "ls-remote", "--heads", remote, ref)
    if current != f"{checked_base}\t{ref}":
        raise PushRejectedError(f"{remote}/{base} moved during checks")


def publish_checked_pr(lane, remote, base, checked_base, state, pr):
    stop_on_remote_base_change(lane, remote, base, checked_base)
    repo, policy = pr["target"]
    if policy == "indirect":
        push_lane(lane, remote, base, state.head)
        return state.head
    try:
        return lane_pr.merge_tested_pr(lane, repo, pr["url"], state.head, base)
    except (lane_pr.LanePRError, github_run.GithubRunError) as error:
        stop_on_remote_base_change(lane, remote, base, checked_base)
        raise LandError(f"{pr['url']} could not merge through GitHub: {error}") from error


def landing_summary(landed, remote, base):
    if landed.pr:
        return f"{landed.outcome}; merged {landed.pr} ({landed.commit[:7]})"
    return f"{landed.outcome}; pushed {landed.commit[:7]} to {remote}/{base}"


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


def watch_after_landing(main, remote, base, landed):
    """The post-merge master-CI watch for a pass that pushed: (phrase, action) from merge_gate_revert."""
    if landed.outcome.startswith("already merged"):
        return "", "skipped"
    try:
        import merge_gate_revert
    except Exception as error:
        return f"master CI watch skipped ({error})", "skipped"
    watch = getattr(merge_gate_revert, "watch_merged_head", None)
    if watch is None:
        return "master CI watch skipped (watcher not in this merge_gate_revert)", "skipped"
    return watch(main, remote, base, landed.commit, landed.pr)


def land(
    lane,
    main,
    remote,
    base,
    check_pass=None,
    before_push=None,
    push_guard=None,
    test_source=GITHUB_RUN,
    on_pr_publish=None,
):
    """Steps 0 to 6 plus the post-merge master-CI watch, up to MAX_ATTEMPTS passes; the LandedPass of
    the pass that pushed. A red master run reverts the merge, pauses the gate and stops here."""
    with hold_land_lock(main):
        for _attempt in range(MAX_ATTEMPTS):
            try:
                landed = land_once(
                    lane,
                    main,
                    remote,
                    base,
                    check_pass,
                    before_push=before_push,
                    push_guard=push_guard,
                    test_source=test_source,
                    on_pr_publish=on_pr_publish,
                )
            except PushRejectedError as rejected:
                last_cause = str(rejected)
                continue
            phrase, action = watch_after_landing(main, remote, base, landed)
            if action in ("reverted", "revert-failed"):
                raise LandError(phrase)
            if phrase and action != "skipped":
                landed = landed._replace(outcome=f"{landed.outcome}; {phrase}")
            return landed
    raise LandError(f"{remote}/{base} moved during all {MAX_ATTEMPTS} attempts ({last_cause})")


def pull_checkout(checkout, pull_arguments=LANE_PULL):
    """Run `git pull <pull_arguments>` (the lane form `--rebase=merges --no-autostash` by default) on a checkout when
    it tracks an upstream; its exit code."""
    sys.stdout.flush()
    has_upstream = subprocess.run(
        ["git", "-C", str(checkout), "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"],
        capture_output=True,
        text=True,
        check=False,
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


def lane_main_checkout(lane, base=DEFAULT_BASE):
    """The main checkout of the repo that holds the lane, read from its git common dir.
    For a bare repo, returns the worktree checked out to `base`."""
    checkout = script_utils.main_checkout_dir(lane)
    if checkout is None:
        raise LandError(f"{lane} is not a worktree of a repo with a main checkout")
    if not checkout.is_bare:
        return str(checkout.folder.resolve())
    base_worktree = script_utils.branch_worktree(lane, base)
    if base_worktree is None:
        raise LandError(f"{lane} is in a bare repo with no worktree checked out on {base}")
    return str(base_worktree.resolve())


def read_land_lane_arguments(argv):
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("lane")
    parser.add_argument("--base", default=DEFAULT_BASE)
    parser.add_argument("--remote", default=DEFAULT_REMOTE)
    parser.add_argument(LOCAL_TESTS_FLAG, action="store_true")
    return parser.parse_args(argv)


def test_source_for(local_tests):
    """LOCAL_SUITE when the run was asked to use the local suite, else GITHUB_RUN."""
    return LOCAL_SUITE if local_tests else GITHUB_RUN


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
    script_path = str(pathlib.Path(__file__).resolve())
    rerun_words = ["python3", script_path, lane, "--base", args.base, "--remote", args.remote]
    if args.local_tests:
        rerun_words.append(LOCAL_TESTS_FLAG)
    rerun_command = shlex.join(rerun_words)
    main_checkout = None
    try:
        main_checkout = lane_main_checkout(lane, args.base)
        landed = land(lane, main_checkout, args.remote, args.base, test_source=test_source_for(args.local_tests))
    except LandError as stop:
        print(f"land_lane: {stop_message(stop, lane, main_checkout)}")
        print(f"rerun: {rerun_command}")
        return 1
    print(f"land_lane: {landing_summary(landed, args.remote, args.base)}")
    return pull_main(main_checkout)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

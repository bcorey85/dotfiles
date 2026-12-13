"""Usage: merge_gate_revert.py [revert] [--main <checkout>] [--base master] [--remote origin]
       merge_gate_revert.py pause [--reason TEXT]
       merge_gate_revert.py resume
       merge_gate_revert.py status
       merge_gate_revert.py rate [--auto-pause] [--days N] [--json]
       merge_gate_revert.py --help

Reverts the newest commit landed by merge_gate.py on <remote>/<base>, pushes the revert commit, and pauses the
merge gate until resumed. <checkout> is the main checkout the merge landed in, read from its history row unless
given; with --main, a merge into that checkout or a row that names no checkout is reverted. Subcommands also pause,
resume, inspect status, or report the revert rate over a window. land_lane's post-merge watch
(watch_merged_head) dispatches the test workflow on the merged base commit. A confirmed failure
opens a tested PR reverting that exact commit and reopens the source issue after the rollback lands.
"""

import argparse
import json
import pathlib
import re
import sys
import tempfile

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS_DIR.parent / "lib"), str(TOOLS_DIR)]
import collapse_queue
import file_lock
import github_run
import land_lane
import lane_pr
import merge_gate_state
import script_utils

PREFIX = "merge_gate_revert: "
EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
SUBCOMMANDS = ("revert", "pause", "resume", "status", "rate")


def report(text):
    for line in text.splitlines():
        print(f"{PREFIX}{line}")


def is_merge_commit(repo, commit):
    """True when `commit` has more than one parent."""
    parents = land_lane.land_git_text(repo, "rev-list", "--parents", "-n", "1", commit).split()
    return len(parents) > 2


def revert_commit(checkout, commit):
    """Invert the identified commit, relative to its first parent for a merge."""
    args = ["revert", "--no-edit"]
    if is_merge_commit(checkout, commit):
        args.extend(["-m", "1"])
    reverted = land_lane.land_git(checkout, *args, commit, check=False)
    if reverted.returncode:
        land_lane.land_git(checkout, "revert", "--abort", check=False)
        detail = (reverted.stderr or reverted.stdout).strip()
        raise land_lane.LandError(f"git revert {commit[:12]} failed and was aborted: {detail}")


def revert_last_merge(main_path, remote, base):
    """Revert the newest unreverted gate merge on <base>, push it, record the revert, and pause the gate."""
    given_main = str(pathlib.Path(main_path).expanduser().resolve()) if main_path else None
    try:
        with merge_gate_state.hold_lock():
            target_row = merge_gate_state.newest_unreverted_merge(given_main)
            if target_row is None:
                report("no unreverted merge-gate commit found in history; nothing reverted")
                return EXIT_FAILED
            target_commit = target_row["commit"]
            main = given_main or target_row.get("main")
            if not main:
                raise land_lane.LandError(
                    f"the history row of {target_commit[:12]} names no main checkout; rerun with --main <checkout>"
                )
            land_lane.stop_unless_main_has_base(main, base)
            dirty = {name: code for name, code in land_lane.dirty_files(main).items() if code != "??"}
            if dirty:
                names = ", ".join(sorted(dirty))
                raise land_lane.LandError(f"{main} has uncommitted changes ({names}); clean it before reverting")
            land_lane.land_git(main, "fetch", remote)
            remote_base = f"{remote}/{base}"
            land_lane.land_git(main, "merge", "--ff-only", land_lane.remote_base_ref(remote_base))
            if not script_utils.is_ancestor(main, target_commit, "HEAD"):
                raise land_lane.LandError(f"{target_commit[:12]} is not an ancestor of {remote_base}; nothing reverted")
            pre_revert_head = land_lane.land_git_text(main, "rev-parse", "HEAD")
            revert_commit(main, target_commit)
            revert_sha = land_lane.land_git_text(main, "rev-parse", "HEAD")
            try:
                land_lane.land_git(main, "push", remote, f"HEAD:{base}")
            except land_lane.LandError:
                land_lane.land_git(main, "reset", "--hard", pre_revert_head, check=False)
                raise
            merge_gate_state.record_revert(target_commit, revert_sha)
            pause_path = merge_gate_state.pause_gate(f"reverted {target_commit[:7]} via {revert_sha[:7]}")
    except (land_lane.LandError, file_lock.LockTimeoutError) as error:
        report(str(error))
        return EXIT_FAILED
    report(f"reverted {target_commit[:7]} with {revert_sha[:7]} and pushed to {remote}/{base}")
    report(f"paused merge_gate: {pause_path} (run `merge_gate_revert.py resume` or remove the file to resume)")
    return EXIT_OK


def cmd_pause(reason):
    pause_path = merge_gate_state.pause_gate(reason)
    report(f"paused merge_gate: {pause_path} ({reason})")
    return EXIT_OK


def cmd_resume():
    pause_path = merge_gate_state.pause_file_path()
    was_paused = merge_gate_state.resume_gate()
    if was_paused:
        report(f"resumed merge_gate (removed {pause_path})")
    else:
        report(f"merge_gate is already active ({pause_path} not present)")
    return EXIT_OK


def cmd_status():
    pause_path = merge_gate_state.pause_file_path()
    reason = merge_gate_state.pause_reason()
    if reason is not None:
        report(f"state: PAUSED ({reason})")
        report(f"pause file: {pause_path}")
    else:
        report("state: ACTIVE")
        report(f"pause file: {pause_path} (absent)")
    reading = merge_gate_state.revert_rate()
    report(merge_gate_state.format_rate_line(reading))
    return EXIT_OK


def cmd_rate(auto_pause, as_json, days=30):
    if auto_pause:
        reading, triggered = merge_gate_state.check_and_self_pause(window_days=days)
    else:
        reading = merge_gate_state.revert_rate(window_days=days)
        triggered = None
    paused = merge_gate_state.pause_reason()
    if as_json:
        payload = {
            "merges": reading.merges,
            "reverted": reading.reverted,
            "rate": reading.rate,
            "window_days": reading.window_days,
            "threshold": reading.threshold,
            "min_merges": reading.min_merges,
            "over_threshold": reading.over_threshold,
            "paused": paused is not None,
            "pause_file": str(merge_gate_state.pause_file_path()),
            "pause_reason": paused,
        }
        print(json.dumps(payload, sort_keys=True))
        return EXIT_OK
    print(merge_gate_state.format_rate_line(reading))
    if triggered is not None:
        print(f"merge-gate paused: {merge_gate_state.pause_file_path()} ({triggered})")
    elif paused is not None:
        print(f"merge-gate paused: {merge_gate_state.pause_file_path()} ({paused})")
    return EXIT_OK


def reopen_source_issue(main, pr_url):
    """Reopen the issue `pr_url`'s body names as owner/repo#number, or "" when it names none or reopen fails."""
    if not pr_url:
        return ""
    viewed = github_run.gh_call(main, "pr", "view", pr_url, "--json", "body", check=False)
    if viewed.returncode != 0:
        return ""
    try:
        body = json.loads(viewed.stdout).get("body") or ""
    except ValueError:
        return ""
    match = re.search(r"^Tracks ([\w.-]+/[\w.-]+)#(\d+)\.$", body, re.MULTILINE)
    if not match:
        return ""
    opened = github_run.gh_call(main, "-R", match.group(1), "issue", "reopen", match.group(2), check=False)
    return f"{match.group(1)}#{match.group(2)}" if opened.returncode == 0 else ""


def _await_merged_run(main, repo, workflow, commit, filters, timeouts, clock):
    """Wait for the dispatched run on <commit>: ("green", ""), ("red", "") or ("inconclusive", phrase)."""
    started = clock.now()
    rerun = None
    while True:
        waited = clock.now() - started
        try:
            runs = github_run.kept_runs(main, repo, workflow, commit, clock, started + timeouts.run, filters=filters)
        except github_run.GithubRunError as error:
            return "inconclusive", f"master CI watch inconclusive ({error})"
        if rerun is not None:
            runs = [run for run in runs if run.number == rerun.number and run.attempt > rerun.attempt]
        if runs and runs[0].status == github_run.COMPLETED:
            if runs[0].conclusion == github_run.SUCCESS:
                return "green", ""
            if runs[0].conclusion != "failure":
                return "inconclusive", f"master CI watch inconclusive ({runs[0].conclusion})"
            if rerun is None:
                rerun = runs[0]
                try:
                    github_run.rerun_failed_jobs(main, repo, workflow, rerun)
                except github_run.GithubRunError as error:
                    return "inconclusive", f"master CI watch inconclusive ({error})"
                started = clock.now()
                clock.sleep(github_run.POLL_SECONDS)
                continue
            return "red", ""
        if waited >= timeouts.run:
            return (
                "inconclusive",
                f"master CI watch inconclusive (no completed {workflow} run on {commit[:7]} "
                f"within {int(timeouts.run)}s)",
            )
        clock.sleep(github_run.POLL_SECONDS)


def claim_rollback(lane, branch, commit, pr_url):
    """Use a separate hotfix claim so the failed PR keeps its original issue association."""
    url = collapse_queue.run_gh_queue(
        lane,
        [
            "new",
            f"Revert {commit[:12]} after base CI failed twice",
            "--kind",
            "chore",
            "--direction",
            "convergent",
            "--origin",
            "session",
            "--area",
            "core",
            "--source",
            pr_url,
            "--idea-basis",
            f"CI failed twice on {commit}",
            "--hotfix",
            "ships unseen: the landed commit failed base CI",
        ],
    )
    number = url.rsplit("/", 1)[-1]
    if not number.isdecimal():
        raise land_lane.LandError(f"cannot identify rollback issue: {url}")
    collapse_queue.run_gh_queue(lane, ["claim", number, "--worktree", str(lane), "--branch", branch])
    return number


def land_rollback(main, remote, base, commit, pr_url):
    """The caller holds the repo land lock. Run one normal PR pass without recursively watching its result."""
    if not pr_url or remote != "origin":
        raise land_lane.LandError("automatic rollback needs a source PR and the queue's origin remote")
    repo = lane_pr.github_repo(lane_pr.verified_remote_url(main, remote))
    if not repo or lane_pr.landing_policy(main, repo, base) != "native":
        raise land_lane.LandError("automatic rollback requires protected GitHub PR landing")
    land_lane.land_git(main, "fetch", remote)
    tip = land_lane.land_git_text(main, "rev-parse", land_lane.remote_base_ref(f"{remote}/{base}"))
    if not script_utils.is_ancestor(main, commit, tip):
        raise land_lane.LandError(f"{commit} is no longer on {remote}/{base}")
    branch = f"revert/ci-{commit[:12]}"
    with tempfile.TemporaryDirectory() as folder:
        lane = pathlib.Path(folder) / "rollback"
        land_lane.land_git(main, "worktree", "add", "-b", branch, str(lane), tip)
        try:
            number = claim_rollback(lane, branch, commit, pr_url)
            revert_commit(lane, commit)
            claim = f"{collapse_queue.queue_repo()}#{number}"
            landed = land_lane.land_once(
                lane,
                main,
                remote,
                base,
                required_claim=claim,
                on_pr_publish=lambda sha: merge_gate_state.record_revert(commit, sha),
            )
            head = land_lane.land_git_text(lane, "rev-parse", "HEAD")
        finally:
            land_lane.land_git(main, "worktree", "remove", "--force", str(lane))
    land_lane.land_git(main, "update-ref", "-d", f"refs/heads/{branch}", head, check=False)
    return number, landed


def watch_merged_head(main, remote, base, commit, pr_url=""):
    """Dispatch the test workflow on <remote>/<base> at <commit> and wait for its run.

    Green returns (phrase, "green"); a completed red run (after one rerun of its failed jobs) reverts
    the commit through a separate PR, pauses the gate and reopens the source issue, returning
    (phrase, "reverted"). A revert that fails returns (phrase, "revert-failed"). Anything that cannot
    be judged (no GitHub remote, no dispatch, no completed run in time) returns (phrase, "skipped")
    and reverts nothing.
    """
    if merge_gate_state.has_revert_row(commit):
        return f"master CI watch skipped ({commit[:7]} already reverted)", "skipped"
    try:
        repo = github_run.remote_repo(main, remote)
        workflow = github_run.workflow_for(main)
        since = merge_gate_state.utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")
        github_run.dispatch_run(main, repo, workflow, base)
        timeouts = github_run.read_timeouts()
    except github_run.GithubRunError as error:
        return f"master CI watch skipped ({error})", "skipped"
    filters = ("--branch", base, "--event", "workflow_dispatch", "--created", f">={since}")
    outcome, phrase = _await_merged_run(main, repo, workflow, commit, filters, timeouts, github_run.SYSTEM_CLOCK)
    if outcome == "green":
        return f"{workflow} green on {base} {commit[:7]}", "green"
    if outcome == "inconclusive":
        return phrase, "skipped"
    if not merge_gate_state.has_merge_row(commit):
        merge_gate_state.record_merge(commit, base, main)
    merge_gate_state.pause_gate(f"{workflow} red on {base} {commit[:12]}; rollback pending")
    try:
        number, landed = land_rollback(main, remote, base, commit, pr_url)
    except (
        land_lane.LandError,
        land_lane.PushRejectedError,
        lane_pr.LanePRError,
        github_run.GithubRunError,
        collapse_queue.QueueError,
        OSError,
    ) as error:
        return f"{workflow} red on {base} {commit[:12]}; gate paused; rollback blocked: {error}", "revert-failed"
    merge_gate_state.pause_gate(f"reverted {commit[:12]} via {landed.pr}")
    try:
        reopened = reopen_source_issue(main, pr_url)
    except github_run.GithubRunError:
        reopened = ""
    suffix = f"; reopened {reopened}" if reopened else "; could not reopen source issue"
    try:
        collapse_queue.run_gh_queue(main, ["close", number, "--outcome", f"Reverted {commit} via {landed.pr}"])
    except collapse_queue.QueueError as error:
        suffix += f"; rollback issue #{number} remains open: {error}"
    return f"{workflow} red on {base} {commit[:7]}: reverted via {landed.pr}; gate paused{suffix}", "reverted"


def read_revert_arguments(argv):
    normalized = list(argv)
    if not normalized or normalized[0].startswith("-"):
        normalized = ["revert", *normalized]
    parser = argparse.ArgumentParser(add_help=False)
    sub = parser.add_subparsers(dest="command", required=True)

    rev = sub.add_parser("revert", add_help=False)
    rev.add_argument("--main")
    rev.add_argument("--base", default=land_lane.DEFAULT_BASE)
    rev.add_argument("--remote", default=land_lane.DEFAULT_REMOTE)

    pau = sub.add_parser("pause", add_help=False)
    pau.add_argument("--reason", default="manual pause")

    sub.add_parser("resume", add_help=False)
    sub.add_parser("status", add_help=False)

    rat = sub.add_parser("rate", add_help=False)
    rat.add_argument("--auto-pause", action="store_true")
    rat.add_argument("--days", type=int, default=30, help="revert-rate window in days")
    rat.add_argument("--json", action="store_true")

    return parser.parse_args(normalized)


def main(argv):
    if script_utils.help_requested(argv):
        print(__doc__)
        return EXIT_OK
    try:
        args = read_revert_arguments(argv)
    except SystemExit:
        print(__doc__, file=sys.stderr)
        return EXIT_USAGE
    if args.command == "revert":
        return revert_last_merge(args.main, args.remote, args.base)
    if args.command == "pause":
        return cmd_pause(args.reason)
    if args.command == "resume":
        return cmd_resume()
    if args.command == "status":
        return cmd_status()
    if args.days < 1:
        print(__doc__, file=sys.stderr)
        return EXIT_USAGE
    return cmd_rate(args.auto_pause, args.json, args.days)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

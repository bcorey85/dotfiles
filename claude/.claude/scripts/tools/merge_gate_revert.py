"""Usage: merge_gate_revert.py [revert] [--main <checkout>] [--base master] [--remote origin]
       merge_gate_revert.py pause [--reason TEXT]
       merge_gate_revert.py resume
       merge_gate_revert.py status
       merge_gate_revert.py rate [--auto-pause] [--json]
       merge_gate_revert.py --help

Reverts the newest commit landed by merge_gate.py on <remote>/<base>, pushes the revert commit, and pauses the
merge gate until resumed. <checkout> is the main checkout the merge landed in, read from its history row unless
given; with --main, a merge into that checkout or a row that names no checkout is reverted. Subcommands also pause,
resume, inspect status, or report the 30-day revert rate."""
import argparse
import json
import pathlib
import sys

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS_DIR.parent / "lib"), str(TOOLS_DIR)]
import file_lock
import land_lane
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
                raise land_lane.LandError(f"the history row of {target_commit[:12]} names no main checkout; "
                                          "rerun with --main <checkout>")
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
            revert_args = ["revert", "--no-edit"]
            if is_merge_commit(main, target_commit):
                revert_args.extend(["-m", "1"])
            revert_args.append(target_commit)
            reverted = land_lane.land_git(main, *revert_args, check=False)
            if reverted.returncode != 0:
                land_lane.land_git(main, "revert", "--abort", check=False)
                detail = (reverted.stderr or reverted.stdout).strip()
                raise land_lane.LandError(f"git revert {target_commit[:12]} failed and was aborted: {detail}")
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


def cmd_rate(auto_pause, as_json):
    if auto_pause:
        reading, triggered = merge_gate_state.check_and_self_pause()
    else:
        reading = merge_gate_state.revert_rate()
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
    return cmd_rate(args.auto_pause, args.json)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

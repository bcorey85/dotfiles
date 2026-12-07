"""Usage: suite_receipt.py tree <repo>
       suite_receipt.py record <repo> --tree <tree> --exit <code> --scope <scope> --summary <file>
       suite_receipt.py check <repo> <branch> [--base <base>]
       suite_receipt.py --help

The receipt of each unsplit `tests/run.sh` run, so a merge check can skip a rerun on a tree that already ran green.

`tree` prints the git tree hash of the work tree that holds <repo> as it stands: tracked files with their edits and
untracked files that are not ignored. It never touches the repo's own index.

`record` appends one row to `suite-receipts.jsonl` in the repo's common git dir, which every worktree of the repo
shares: the tree, HEAD, the time, the run's exit code and scope, and the test and failed-file counts read from
<summary> (the JSON file tests/parallel_tests.py writes). It writes nothing and exits 2 when the work tree no longer
hashes to <tree>, since the run then did not test one tree, or when <summary> is missing or unreadable.

`check` decides whether <branch> needs a suite run before it merges into <base> (default `master`):
  exit 0, `skip: ...`   <branch> fast-forwards <base>, and the latest receipt for <branch>'s tree is a green run
  exit 1, `rerun: ...`  <branch> does not fast-forward <base> (trial-merge it and run the suite on the result), or
                        no receipt names its tree, or the latest one on that tree failed
  exit 2                a git call failed or a receipt row is not JSON; the message is on stderr
"""
import argparse
import datetime
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
from suite_receipts import (
    RECEIPTS_FILE,
    ReceiptError,
    ReceiptRowError,
    git_succeeds,
    is_green,
    latest_suite_receipt,
    receipt_git,
    suite_receipts_file,
    work_tree_hash,
)

__all__ = ["RECEIPTS_FILE", "ReceiptError", "ReceiptRowError", "is_green", "latest_suite_receipt", "work_tree_hash"]

EXIT_SKIP = 0
EXIT_RERUN = 1
EXIT_FAILED = 2
EXIT_DIRTY = 3


def read_summary(summary_file):
    """(tests, failed files) from the summary JSON tests/parallel_tests.py wrote."""
    try:
        summary = json.loads(pathlib.Path(summary_file).read_text())
    except (OSError, ValueError) as error:
        raise ReceiptError(f"no test summary at {summary_file}: {error}") from error
    return summary["tests"], len(summary["failed_files"])


def command_record(repo, start_tree, exit_code, scope, summary_file):
    end_tree = work_tree_hash(repo)
    if end_tree != start_tree:
        raise ReceiptError(f"the work tree changed during the run ({start_tree} -> {end_tree}); no receipt written")
    tests, failed = read_summary(summary_file)
    head = None
    if git_succeeds(repo, "rev-parse", "--verify", "--quiet", "HEAD"):
        head = receipt_git(repo, "rev-parse", "HEAD")
    row = {
        "tree": end_tree,
        "head": head,
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "exit": exit_code,
        "scope": scope,
        "tests": tests,
        "failed": failed,
    }
    path = suite_receipts_file(repo)
    with path.open("a") as receipts:
        receipts.write(json.dumps(row) + "\n")


def check(repo, branch, base):
    """(exit code, message) for whether `branch` needs a suite run before it merges into `base`."""
    branch_tree = receipt_git(repo, "rev-parse", f"{branch}^{{tree}}")
    if not git_succeeds(repo, "merge-base", "--is-ancestor", base, branch):
        return EXIT_RERUN, (f"rerun: {branch} does not fast-forward {base}; "
                            "trial-merge it and run the suite on the result")
    row = latest_suite_receipt(repo, branch_tree)
    if row is None:
        return EXIT_RERUN, f"rerun: no suite run is recorded on the tree of {branch} ({branch_tree[:12]})"
    if not is_green(row):
        return EXIT_RERUN, (f"rerun: the last suite run on the tree of {branch} failed "
                            f"(exit {row['exit']}, {row['failed']} failed files, {row['ts']})")
    return EXIT_SKIP, (f"skip: the suite ran green on the tree of {branch} "
                       f"({row['tests']} tests, scope {row['scope']}, {row['ts']}) and it fast-forwards {base}")


def parse_command_line(argv):
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("-h", "--help", action="store_true")
    verbs = parser.add_subparsers(dest="verb")
    tree_verb = verbs.add_parser("tree")
    tree_verb.add_argument("repo")
    record_verb = verbs.add_parser("record")
    record_verb.add_argument("repo")
    record_verb.add_argument("--tree", required=True)
    record_verb.add_argument("--exit", type=int, required=True, dest="exit_code")
    record_verb.add_argument("--scope", required=True)
    record_verb.add_argument("--summary", required=True)
    check_verb = verbs.add_parser("check")
    check_verb.add_argument("repo")
    check_verb.add_argument("branch")
    check_verb.add_argument("--base", default="master")
    return parser.parse_args(argv)


def main(argv):
    args = parse_command_line(argv)
    if args.help or args.verb is None:
        print(__doc__)
        return 0 if args.help else EXIT_FAILED
    try:
        if args.verb == "tree":
            print(work_tree_hash(args.repo))
            return 0
        if args.verb == "record":
            command_record(args.repo, args.tree, args.exit_code, args.scope, args.summary)
            return 0
        code, message = check(args.repo, args.branch, args.base)
    except ReceiptError as error:
        print(f"suite_receipt: {error}", file=sys.stderr)
        return EXIT_FAILED
    print(message)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

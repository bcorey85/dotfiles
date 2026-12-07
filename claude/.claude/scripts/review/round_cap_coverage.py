"""Whether a check covers the final tree of a review loop that hit its round cap.

A passed full check covers it, or a caller's CI gate run that verifies the tree. When the suites-on-GitHub
setting skipped the full check, a green local suite run or a green GitHub test run on the tree covers it instead,
whether or not the tree moved after the skip.
A full check that deferred to CI is covered by green GitHub runs of every workflow on the tree. Imported by
review_driver.py.
"""
import pathlib
import sys

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(SCRIPT_DIR), str(SCRIPT_DIR.parent / "lib")]
import ci_run
import full_check
import full_check_base
import full_check_receipt
import github_run
import suite_receipts
import suites_on_github

NO_PASSED_CHECK = "no passed full check covers the final tree"


def local_suite_problem(repo):
    """None when the newest suite receipt for the work tree as it stands is green, else why not."""
    try:
        tree = suite_receipts.work_tree_hash(repo)
        row = suite_receipts.latest_suite_receipt(repo, tree)
    except suite_receipts.ReceiptError as error:
        return f"no suite receipt can be read: {error}"
    if row is None:
        return "no local suite run is recorded on this tree"
    if not suite_receipts.is_green(row):
        return "the last local suite run on this tree failed"
    return None


def setting_skip_coverage_problem(repo):
    """None when a green local suite run or a green GitHub test run covers the tree whose full check the
    suites-on-GitHub setting skipped, else why neither does."""
    local_problem = local_suite_problem(repo)
    if local_problem is None:
        return None
    workflow = github_run.workflow_for(repo)
    ci_problem = ci_run.head_run_reason(repo, workflow)
    if not ci_problem:
        return None
    push_command = suites_on_github.push_branch_command(repo)
    return (f"{NO_PASSED_CHECK}: the suites-on-GitHub setting skipped it, {local_problem}, and {ci_problem}. "
            f"Commit the branch and push it with `{push_command}`, wait for "
            f"the green {workflow} run on HEAD, then rerun review_driver.py with the same arguments and "
            "--resume to record the credit. Outside a lane worktree that push is refused until a review is "
            "credited: run the full suite locally (`bash tests/run.sh` records its receipt), then rerun with "
            "--resume")


def round_cap_coverage_problem(repo):
    """None when a check covers the final tree of a loop that hit the round cap: a passed full check or CI gate, or,
    when the suites-on-GitHub setting skipped it, a green local suite run or GitHub test run on the tree, or, when
    the full check deferred to CI, green GitHub runs of every workflow on the tree. Else why none does."""
    if not repo:
        return NO_PASSED_CHECK
    problem, finished = full_check_receipt.latest_receipt(repo, accepts_skipped=True)
    if finished is None:
        return f"{NO_PASSED_CHECK}: {problem}"
    # The setting's skip checked no tree, so a tree that moved past its receipt (the committed fix pass) loses
    # nothing: the suite run is read on the tree as it stands.
    if finished.get("skipped_by") == full_check_receipt.SKIPPED_BY_SETTING:
        return setting_skip_coverage_problem(repo)
    if problem is not None:
        return f"{NO_PASSED_CHECK}: {problem}"
    if finished.get("result") == full_check_base.NOT_RUN_CI:
        if ci_run.head_tree_runs_reason(repo):
            return NO_PASSED_CHECK
        return None
    if finished.get("skipped") or not (finished.get("result") == full_check.PASSED or finished.get("ci_gate")):
        return NO_PASSED_CHECK
    return None

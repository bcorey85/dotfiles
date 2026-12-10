#!/usr/bin/env python3
"""loop_credit.py: whether a review loop's clean end earns review credit, and the credit write.

    loop_credit.py record <repo> --base <ref> --reason <loop end reason> [--criteria-run]

Run only for a loop that ended done with no blocker and no open finding. Prints {"credit": "recorded"} and exits 0,
or {"credit": "<why no credit>"} and exits 1. Every credited ending needs a valid full-check receipt for the final
tree: at the round cap a passed one or a CI gate, or a green local suite or GitHub test run on a tree the setting
skipped; else any receipt the loop accepts. A receipt that defers to CI counts at the round cap only when every
unskipped GitHub run on the tree is green; on a criteria run it counts elsewhere only on the same condition."""
import argparse
import json
import os
import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib")]
import ci_run
import full_check_receipt
import review_core
import review_credit
import round_cap_coverage

CREDITED_REASONS = (
    review_core.NO_ACTIONABLE_FINDINGS,
    review_core.ALL_ASKS_REJECTED,
    review_core.ALL_FIXES_SKIPPED,
    review_core.MAX_ROUNDS_REACHED,
)
CREDIT_RECORDED = "recorded"
CLOSE_CHECK_REQUIRED = "reserved for /close-branch"
NO_WRITE_TEXT = "no credit was recorded: no default base ref, or the tree could not be fingerprinted"


def ci_deferral_problem(repo):
    """"" unless the newest receipt defers the full check to CI; then "" when GitHub shows green runs on the tree,
    else why it does not."""
    _, finished = full_check_receipt.latest_receipt(repo, accepts_skipped=True)
    if not full_check_receipt.defers_to_ci(finished):
        return ""
    return ci_run.head_tree_runs_reason(repo)


def reason_refusal(repo, reason, criteria_run=False):
    """None when a clean loop end on `reason` earns the credit for the repo's tree, else why it does not."""
    if reason not in CREDITED_REASONS:
        return f"the loop ended {reason}"
    if reason == review_core.MAX_ROUNDS_REACHED:
        return round_cap_coverage.round_cap_coverage_problem(repo)
    problem = full_check_receipt.receipt_problem(repo, accepts_skipped=True)
    if problem:
        return f"no valid full check covers the final tree: {problem}"
    ci_problem = ci_deferral_problem(repo) if criteria_run else ""
    if ci_problem:
        return f"the full check defers to CI and {ci_problem}"
    return None


def record_credit(repo, base_ref, reason, by, criteria_run=False, review=None):
    """'recorded', or why no credit was recorded."""
    refusal = reason_refusal(repo, reason, criteria_run)
    if refusal:
        return refusal
    written = review_credit.write_credit(repo, base_ref=base_ref, by=by, target=None, review=review)
    if written is None:
        return NO_WRITE_TEXT
    return CREDIT_RECORDED


def main(argv=None):
    parser = argparse.ArgumentParser(description="Record review credit for a review loop's clean end.")
    sub = parser.add_subparsers(dest="command", required=True)
    rec = sub.add_parser("record", help="Check the loop end and the tree, then record the credit.")
    rec.add_argument("repo")
    rec.add_argument("--base", required=True)
    rec.add_argument("--reason", required=True)
    rec.add_argument("--criteria-run", action="store_true")
    args = parser.parse_args(argv)
    by = os.environ.get("CLAUDE_CODE_SESSION_ID") or "review-loop"
    credit = record_credit(args.repo, args.base, args.reason, by, args.criteria_run)
    print(json.dumps({"credit": credit}))
    return 0 if credit == CREDIT_RECORDED else 1


if __name__ == "__main__":
    raise SystemExit(main())

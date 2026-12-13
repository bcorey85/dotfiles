#!/usr/bin/env python3
"""loop_credit.py: whether a review loop's clean end earns review credit, and the credit write.

    loop_credit.py record <repo> --base <ref> --reason <reason> [--criteria-run] [--scope S --reviewers ROLE ...]

Run only for a loop that ended done with no blocker and no open finding. Prints {"credit": "recorded"} and exits 0,
or {"credit": "<why no credit>"} and exits 1. Outside the round cap a confirmed base failure earns credit but
leaves the check failed. Otherwise credit needs a valid full-check receipt for the final tree:
at the end of the round budget a passed one or a CI gate, or a green local suite or GitHub test run on a
tree the setting skipped; else any receipt the loop accepts. A receipt that defers to CI counts at the end of the
round budget only when every unskipped GitHub run on the tree is green; on a criteria run it counts elsewhere
only on the same condition. A refusal while no CI run covers the tree yet names the push-and-rerun handoff
that records the credit once CI is green."""

import argparse
import json
import os
import pathlib
import shlex
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib")]
import ci_run
import full_check_receipt
import review_core
import review_credit
import review_row_vocab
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
    """ "" unless the newest receipt defers the full check to CI; then "" when GitHub shows green runs on the tree,
    else why it does not."""
    _, finished = full_check_receipt.latest_receipt(repo, accepts_skipped=True)
    if not full_check_receipt.defers_to_ci(finished):
        return ""
    return ci_run.head_tree_runs_reason(repo)


def ci_handoff(repo, base_ref, reason, criteria_run, review):
    """The next command when the receipt defers to CI and no run covers the tree yet: push, wait for green CI,
    then record again. "" when a run already covers the tree (red or unfinished: its reason already says why)."""
    if ci_run.head_tree_run_state(repo) is not None:
        return ""
    command = shlex.join(["loop_credit.py", "record", str(repo), "--base", base_ref or "<base>", "--reason", reason])
    if review:
        names = " ".join(review["reviewers"]) or "none"
        command += f" --scope {review['scope']} --reviewers {names}"
    if criteria_run:
        command += " --criteria-run"
    return f"; push the branch, wait for green CI covering this tree, then rerun `{command}`"


def reason_refusal(repo, reason, criteria_run=False, base_ref=None, review=None):
    """None when a clean loop end on `reason` earns the credit for the repo's tree, else why it does not."""
    if reason not in CREDITED_REASONS:
        return f"the loop ended {reason}"
    if reason == review_core.MAX_ROUNDS_REACHED:
        problem = round_cap_coverage.round_cap_coverage_problem(repo)
        ci_problem = ci_deferral_problem(repo) if problem else ""
        handoff = ci_handoff(repo, base_ref, reason, criteria_run, review) if ci_problem else ""
        if handoff:
            return f"{problem}: the full check defers to CI and {ci_problem}{handoff}"
        return problem
    if full_check_receipt.confirmed_base_failure(repo, base_ref):
        return None
    problem = full_check_receipt.receipt_problem(repo, accepts_skipped=True)
    if problem:
        return f"no valid full check covers the final tree: {problem}"
    ci_problem = ci_deferral_problem(repo) if criteria_run else ""
    if ci_problem:
        return f"the full check defers to CI and {ci_problem}{ci_handoff(repo, base_ref, reason, criteria_run, review)}"
    return None


def record_credit(repo, base_ref, reason, by, criteria_run=False, review=None):
    """'recorded', or why no credit was recorded."""
    refusal = reason_refusal(repo, reason, criteria_run, base_ref, review)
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
    rec.add_argument("--scope", choices=review_row_vocab.SCOPES)
    rec.add_argument(
        "--reviewers",
        nargs="+",
        choices=(
            "none",
            "code-reviewer",
            "test-reviewer",
            "docs-reviewer",
            "domain-language-reviewer",
            "smell-reviewer",
        ),
    )
    phase = sub.add_parser("record-phase", help="Mark a clean phase review without recording branch credit.")
    phase.add_argument("repo")
    phase.add_argument("--plan", required=True)
    phase.add_argument("--phase", required=True)
    phase.add_argument("--base", required=True)
    phase.add_argument("--reason", required=True)
    args = parser.parse_args(argv)
    if args.command == "record-phase":
        valid = args.reason in CREDITED_REASONS and full_check_receipt.record_phase_completion(
            args.repo, args.plan, args.phase, args.base
        )
        print(json.dumps({"phase_review": "recorded" if valid else "no clean review with current targeted evidence"}))
        return 0 if valid else 1
    if bool(args.scope) != bool(args.reviewers):
        parser.error("--scope and --reviewers go together")
    review = None
    if args.scope:
        roles = set(args.reviewers)
        if "none" in roles and len(roles) > 1:
            parser.error("none cannot accompany reviewer names")
        review = {"scope": args.scope, "reviewers": sorted(roles - {"none"})}
    by = os.environ.get("CLAUDE_CODE_SESSION_ID") or "review-loop"
    credit = record_credit(args.repo, args.base, args.reason, by, args.criteria_run, review)
    print(json.dumps({"credit": credit}))
    return 0 if credit == CREDIT_RECORDED else 1


if __name__ == "__main__":
    raise SystemExit(main())

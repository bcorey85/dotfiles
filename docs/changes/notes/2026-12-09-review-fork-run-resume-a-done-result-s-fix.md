---
type: "Change"
change_type: "changed"
title: "review-fork-run Resume: a done result's fix-findings.json is rewritten from the user's reply"
description: "The review fork's Resume step rewrites fix-findings.json from the user's reply on a done result, so the rerun's --findings starts a new run."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-09T07:09:54-06:00"}
seq: 2
kind: "fix"
components: ["shared/review-fork-run"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_review_driver_resume.py::ReviewDriverResumeTest.test_resume_over_a_done_run_with_no_credit_starts_a_new_run_that_takes_the_resume_findings"
proof: ["2026-12-09, scratch repo branch scratch/fix-resume-proof, run with collapse/review-driver-scope's scripts: the /fix start (`code_wait.py review` with `--findings fix-findings.json`) fixed the planted `add` bug and ended done max_rounds_reached. The `## Resume` step of `claude/.claude/skills/_shared/review-fork-run.md` was then followed on a reply that names no file, so fix-findings.json was left as it was, and the same command was rerun with `--resume`. The driver printed no new-run line and made no model call; the saved run stayed at round 2 with the same two findings (849d140206, bab5948026)."]
---

## Change

`claude/.claude/skills/_shared/review-fork-run.md` `## Resume`: when `review-result.json` holds `action: "done"`, rewrite `<run folder>/fix-findings.json` from the user's reply in the `/fix` step 1 format, one finding per file or change the reply names; a reply that names none leaves the file as it is.

## Evidence

judgment

## Result

The rerun's `--findings` makes the driver start a new run. Procedure rule, no meter run (METHOD.md Rule-meter runs): the bullet names a step. Proof is the driver behavior the rule relies on, covered by the named test.

## Watch

None set.

## Back-out

Revert this commit.

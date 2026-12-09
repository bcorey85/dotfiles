---
type: "Change"
change_type: "fixed"
title: "review_driver --resume keeps the saved run when --findings holds nothing new, and finishes a run that ended on all asks rejected"
description: "A /fix resume no longer throws away a ruled run: --findings starts a new run only when the file holds a finding the saved run lacks, and a run a rule call ended on all_asks_rejected is resumed once."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-09T12:00:00-06:00"}
seq: 5
kind: "fix"
components: ["script/review-driver", "script/review-core"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest.test_resuming_after_the_last_ask_is_rejected_keeps_the_ruled_run_when_findings_are_passed_again"
---

## Change

`review_driver.resume_refusal` reads the `--findings` file and refuses a done run only when it holds a finding id the saved run does not have; an unreadable file still starts a new run. `review_core rule` marks a run that ends on `all_asks_rejected` with `rejected_pending_resume`, so the next `--resume` finishes it instead of replacing it, and `check-final` clears the mark. The `## Resume` rule in `skills/_shared/review-fork-run.md` and its `docs/rule-anchors.md` row say the same. New tests cover `last_reviewed_commit` directly and the `start_base` fallback when the reviewed commit cannot be folded because of a merge conflict.

## Evidence

judgment

## Result

The review of the master merge found these and fixed them; it recorded credit after the full check.

## Watch

None set.

## Back-out

Revert this commit.

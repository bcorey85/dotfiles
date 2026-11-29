---
type: "Change"
change_type: "added"
title: "--skip-gate full-check turns the review loop's full check off; a check narrowed to no part reads its own result"
description: "The review loop launch takes --skip-gate full-check, which runs no full check and records it as skipped; a discovered check narrowed to no part reports its own result instead of the no-check one."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-27T18:06:14-06:00"}
seq: 6
kind: "fix"
components: ["script/review-loop", "script/full-check"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_full_check.py::FullCheckTest::test_a_caller_skip_runs_no_command_and_writes_a_satisfied_receipt"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`review_launch.py` and `code_review_start.py` take `--skip-gate full-check` and write it as a `skip-gates` header key of the loop's prompt file; the loop then calls `full_check.run(skipped=True)`. That runs no command, writes a satisfied receipt and returns `NOT_RUN_CALLER_SKIPPED`. `full_check.py` also gains `NOT_RUN_NO_PART`: a whole-repo discovered check narrowed by `--base` to no part reads as that result, not `NOT_RUN_NO_CHECK`, and adds no "add a Quality check line" note. An unknown `--skip-gate` value is refused.

## Evidence

The test above covers the skip. The neighbouring tests cover the header pair, the refused value, no pair when no flag is given, a relaunch keeping the skip, and the narrowed-to-no-part result.

## Result

A launch with `--skip-gate full-check` runs no full check and the receipt reads as skipped; a change touching no part of the discovered check reads as such.

## Watch

None: tests pin it.

## Back-out

`git revert` the commit.

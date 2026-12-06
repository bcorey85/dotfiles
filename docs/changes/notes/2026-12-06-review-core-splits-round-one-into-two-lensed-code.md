---
type: "Change"
change_type: "changed"
title: "review_core splits round one into two lensed code-reviewers"
description: "On a diff of more than one file and at least 10 added lines, review_core's round one sends two code-reviewer calls, each with one of live /review's lens texts (UI or backend set by path), in place of one unlensed call."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:30:24-06:00"}
seq: 1
kind: "structured"
components: ["script/review-core"]
evidence: ["bench"]
watches: []
test: ""
proof: ["2026-12-06-reviewcore1-b2-review-core-with-live-review-s-two"]
unmeasured: "feat/review-core runs in no live session until a swap, so no intake metric reads it."
overlap: "Measured together with the kept code-reviewer defect bar in one arm; the two cannot be split."
queue: "port-the-lens-split-defect-bar-and-a-fix-checks"
---

## Change

`scripts/review_core.py` picks `code-reviewer@<ui|backend>-state` and `code-reviewer@<ui|backend>-inputs` in round one
when the diff has more than one file and at least `review_loop_plan.LENS_SPLIT_MIN_LINES` added lines; `source_paths.is_ui_path`
picks the set. The review action carries each role's lens text, imported from `review_loop_plan.py`, and
`scripts/review_driver.py` appends it to that reviewer's prompt and runs the role as `code-reviewer`.

## Evidence

A bench of planted-bug phases, review_core with and without the two parity fixes against live /review.

## Result

With both fixes review_core fixed 11 of 28 planted key slots, tying live /review, at $50.67 against $79.50; without them 1 of 28.

## Watch

None: unmeasured until a swap.

## Back-out

Make `code_reviewers` in `scripts/review_core.py` return `["code-reviewer"]` always.

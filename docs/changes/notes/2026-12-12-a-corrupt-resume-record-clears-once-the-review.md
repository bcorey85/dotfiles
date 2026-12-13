---
type: "Change"
change_type: "fixed"
title: "A corrupt resume record clears once the review loop writes its state"
description: "A /code resume whose resume.json cannot be read no longer blocks stop.md forever after the prose review ran."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-12T21:15:53-06:00"}
seq: 55
kind: "fix"
components: ["script/resume-review-gate", "script/fork-write-scope", "script/open-child-gate", "script/wait-loop-gate"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_fork_write_scope.py::ResumeReviewTest.test_a_corrupt_record_passes_once_the_review_loop_wrote_its_state_after_it"
---

## Change

`code/resume_review_gate.py` checks for a review state file (`review-loop.md`, `review-core-state.json`) newer than the record before it gives up on an unreadable `resume.json`, using the record file's own time in place of its `at`. The record is never trusted or deleted. The block texts of `gates/fork_write_scope.py`, `review/open_child_gate.py` and `gates/wait_loop_gate.py` no longer name `review_driver.py` or `code_phase.py after-coder`: they name the prose review loop, waiting on each child with `code_wait.py agent`, and the coder's hand-back gate after the phase coder.

## Evidence

The second review traced the dead end: the gate honored a legacy `loop-dir` before parsing the record but read `review-loop.md` only after parsing it, so the prose loop could not clear a corrupt record.

## Result

A corrupt record with a newer `review-loop.md` allows the stop; with an older one it still blocks. 29 fork-write-scope tests pass.

## Watch

-

## Back-out

Revert the change.

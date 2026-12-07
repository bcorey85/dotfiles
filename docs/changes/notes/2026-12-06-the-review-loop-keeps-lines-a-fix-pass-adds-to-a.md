---
type: "Change"
change_type: "fixed"
title: "The review loop keeps lines a fix pass adds to a test file outside the review scope"
description: "A fix pass that only adds lines to a test file outside the review scope keeps them, noted, with no stop."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T15:25:44-06:00"}
seq: 2
kind: "fix"
components: ["script/review-loop-script"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_review_loop_scope_guard.py::ScopeGuardLoopTest.test_a_test_appended_to_an_out_of_scope_test_file_stays_and_counts_as_touched"
---

## Change

The scope guard keeps a test file outside the review scope when the fix pass only inserted lines (lib/protected_lines.py adds_lines_only), notes it in the packet's tool_fault and counts it as touched, with no gate call for it. A test file with a changed or removed line goes through the gate's per-stray judgment like any other stray. In a mix of strays, the added test files are kept first and the rest go through the gate's per-stray judgment.

## Evidence

Not run by hand. The gate runs tests/scripts/test_review_loop_scope_guard.py and tests/scripts/test_protected_lines.py: an add-only test file stays with the kept note and no blocker; a changed line is put back with a blocker; the mixed case keeps the test file and the needed stray and names the other stray.

## Result

A fix pass that adds a test to an out-of-scope test file no longer ends in a critical blocker.

## Watch

None.

## Back-out

Revert the change.

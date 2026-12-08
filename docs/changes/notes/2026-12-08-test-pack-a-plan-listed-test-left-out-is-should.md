---
type: "Change"
change_type: "changed"
title: "Test pack: a plan-listed test left out is should-fix, and a test gap hiding a live bug is graded as code"
description: "The test severity pack now grades a test the plan asks for, left out or weakened, as test:S1 even below the impact bar; hands a test gap that hides a live source bug to code; and defines test:M1 by a surviving mutation. Blind graders agreed on test findings at kappa 0.78 (estimated) against 0.27 before."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T10:00:30-06:00"}
seq: 7
kind: "user-rule"
components: ["skill/severity-packs"]
evidence: ["bench"]
watches: []
test: ""
asked: "2026-12-08: the user ruled that a plan-listed test the branch leaves out counts as should-fix, and asked to ship on the re-grade evidence"
proof: []
unmeasured: "No rule-meter on/off run on the live test-reviewer: the user asked to ship on the grader re-grade evidence while the weekly limit is at 94%."
---

## Change

`skills/_shared/severity-packs/test.md`:

- Scope: a gap that hides a source bug live in the tree is graded under `code`, even when the finding asks only for a test.
- test:M1: the only test on an acceptance sentence or must-fix path passes on a mutation that breaks it. Subset checks where the sentence says all, and expected values taken from the code under test, count.
- test:S1: a test the plan or its testing strategy asks for, left out or weakened, meets the rule even below the impact bar.
- drop_floor: a gap that a plan line names is no longer dropped.

## Evidence

agent-evals #300 re-graded 37 split test findings plus 8 agreed controls with both blind graders (agy gemini-4-neon-medium, Opus effort medium). Agreement on the batch was -0.15 before, 0.43 with plan-listed tests dropped, and 0.85 with this text (42 of 45 agree). Estimated over all test findings: 0.27 before, 0.78 after. The split causes were 59 plan-line rows, 26 hand-off rows, 18 test:M1 boundary rows and 6 misreads.

## Result

Graders apply the pack the same way on test findings. The live test-reviewer and test-intent-reviewer read the same pack, so they now raise plan-listed tests left out as should-fix.

## Watch

None set. The next revplace-style bench reads test-lens kappa.

## Back-out

Revert this commit.

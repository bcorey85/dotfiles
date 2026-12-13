---
type: "Change"
change_type: "fixed"
title: "Escape seeds preserve the reviewed checkout and its prior credit"
description: "A fix loop logs from the checkout and credit window in which the defect was reported."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T10:51:29-06:00"}
seq: 6
kind: "fix"
components: ["script/fix-loop-end", "script/escape-rows"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_fix_loop_end.py::SeedAndEscapeTest.test_a_replaced_credit_still_counts_if_it_qualified_at_seed"
---

## Change

Seed in the selected repo; retain the qualifying credit, run ids and window before the loop can replace them. Carry a failed snapshot through the seed instead of taking a post-fix snapshot, and log in the loop-end repo.

## Evidence

The real seed/escape commands wrote no escape on the old writer when the seed credit was replaced. The regression now observes the original credit and run id. Scratch command runs also verified that seed and escape started from a second checkout use the selected repo, and that a snapshot failure survives into a pre-credit row with exit 4.

## Result

A fix loop logs from the checkout and credit window in which the defect was reported.

## Watch

-

## Back-out

Revert the changed paths together.

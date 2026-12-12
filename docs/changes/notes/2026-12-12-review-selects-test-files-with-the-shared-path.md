---
type: "Change"
change_type: "fixed"
title: "Review selects test files with the shared path classifier"
description: "The review loop checks changed and untracked paths with is_test_path before choosing reviewers."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T14:45:37-06:00"}
seq: 41
kind: "procedure-rule"
components: ["agent/review-loop"]
evidence: ["tests"]
watches: []
asked: "2026-12-12: the user selected #464 to fix test-reviewer selection"
proof: ["2026-12-12: nine source_paths.py CLI checks in a disposable Git repo. Cart.spec.ts and __tests__/cart.ts were selected alone and together, latest.ts and an ignored spec were not, and a bad base exited 2."]
queue: "464"
---

## Change

`claude/.claude/skills/_shared/review-loop.md` Step 1 gets the changed test paths from `claude/.claude/scripts/lib/source_paths.py` each round. The command applies the existing classifier to the diff against the review base and to untracked files. Step 2 uses that list in every scope. A failed lookup blocks credit instead of skipping test review.

## Evidence

tests

## Result

The Git replay covered committed, staged and untracked files, a rename out of a test path, a clean tree and a bad base. All seven existing source-path tests passed. No model run.

## Watch

Check the reviewer list on the next phase containing only a colocated spec.

## Back-out

Revert the command and the Step 1 change together.

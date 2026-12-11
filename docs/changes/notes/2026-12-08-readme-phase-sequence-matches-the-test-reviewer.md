---
type: "Change"
change_type: "fixed"
title: "README phase sequence matches the test-reviewer-only phase loop"
description: "The README's /code phase sequence no longer says each phase runs the code-reviewer; it names the test-reviewer-only phase loop and the branch-exit code and smell review."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T07:11:54-06:00"}
seq: 2
kind: "fix"
components: ["agent/review-loop"]
evidence: ["census"]
watches: []
test: ""
queue: "289"
---

## Change

`claude/.claude/README.md` step 2 of the /code phase sequence said the review loop runs the code-reviewer each phase. It now says the phase loop runs the test-reviewer alone, when tests changed, and that the code-reviewer and smell-reviewer run in /close-branch's whole-branch loop. Doc sync only: no prompt rule, no agent or skill reads this file.

## Evidence

census: the README line contradicted `review_core.select_reviewers` after the phase-scope routing change on this branch.

## Result

The README describes the loop the scripts run.

## Watch

-

## Back-out

Revert the README hunk.

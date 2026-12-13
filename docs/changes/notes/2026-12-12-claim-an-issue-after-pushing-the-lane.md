---
type: "Change"
change_type: "fixed"
title: "Claim an issue after pushing the lane implementation"
description: "A clean lane can open its issue PR after committing work when the same remote branch already points to HEAD."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T21:05:46-06:00"}
seq: 54
kind: "fix"
components: ["script/lane-pr"]
evidence: ["census"]
watches: []
test: ""
---

## Change

For a nonempty implementation diff, lane_pr.py checks the exact remote branch and commit before creating the regular issue PR. It does not push that work. A missing or different tip stops with the branch and commit to push before retrying.

## Evidence

Two reports in agent-evals #506. In a local Git replay with GitHub responses stubbed, the previous CLI refused even after the branch was pushed.

## Result

The same pushed commit reached PR creation without another commit. Missing and stale remote branches stayed unchanged, a dirty lane stopped, and a fresh lane still published one empty start commit. All 85 landing and GitHub runner tests passed.

## Watch

-

## Back-out

Revert the late-claim path in lane_pr.py.

---
type: "Change"
change_type: "fixed"
title: "An unverified CI gate falls back to the suites-on-GitHub skip"
description: "With suites-on-GitHub on, a review's --ci-gate run that no longer covers the tree gives the setting's skip, so credit can be recorded."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T21:49:12-06:00"}
seq: 38
kind: "fix"
components: ["script/full-check"]
evidence: ["transcript read"]
watches: []
test: ""
---

## Change

`full_check.py --ci-gate <run>` used to fail closed whenever the named run did not verify the work tree. Each review fix round changes the tree after CI ran, so a /code review under suites-on-GitHub never earned credit. Now, when the suites-on-GitHub setting skips the check, a CI gate run that does not verify the tree gives the setting's skip, the same receipt a run without `--ci-gate` gets. A run that verifies the tree still records the CI result; with the setting off nothing changes.

## Evidence

transcript read: a lane's /code review with `--ci-gate` ended twice on `no passed full check covers the final tree` after its own fix rounds (agent-evals #161).

## Result

The review's check step reads `not run (skipped by the suites-on-GitHub setting)` once the tree moves past the named run, and credit follows the setting's path: recorded on a clean end, and at the round cap after a green GitHub run on the pushed head.

## Watch

-

## Back-out

Revert the `pre_run_outcome` change in `claude/.claude/scripts/review/full_check.py`.

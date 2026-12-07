---
type: "Change"
change_type: "fixed"
title: "full_check runs the local check when a --ci-gate run is behind the tree in a Full suite CI repo"
description: "With the suites-on-GitHub setting on, a green --ci-gate run the tree moved past drops the gate, so a Full suite: CI repo whose declared check may run locally runs that check and the review loop ends."
generated: {"by": "claude-code/claude-fable-5-2", "at": "2026-12-07T09:25:48-06:00"}
seq: 10
kind: "fix"
components: ["script/full-check"]
evidence: ["census"]
watches: []
test: ""
---

## Change

full_check.py standing_gate drops the caller's CI gate when the setting is on and the run is green but behind the tree. The run goes on as one with no --ci-gate: the setting's skip, or the declared check the setting lets run locally. The receipt row carries ci_gate only when the gate stands.

## Evidence

census: agent-evals #178 item 2; reproduced with a fake gh on the full_check.py command. Item 1's fix alone did not end it.

## Result

Full suite: CI repo, declared `ruff check .`, green run, tree changed by a fix round: before, `not run (CI gate: ...); not verified: the work tree differs`, unsatisfied on every round; after, `passed (check only; CI runs the full suite)`, satisfied. No test: a loop loses no work and writes no wrong record.

## Watch

-

## Back-out

-

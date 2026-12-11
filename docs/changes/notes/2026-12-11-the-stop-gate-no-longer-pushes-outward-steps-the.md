---
type: "Change"
change_type: "fixed"
title: "The stop gate no longer pushes outward steps the classifier denies"
description: "The closing-permission-question check now exempts offers to stop a process and to change a ruleset or API setting, which the classifier denies."
generated: {"by": "pi/muse-ember-1.1-free", "at": "2026-12-11T11:42:51-06:00"}
seq: 6
kind: "fix"
components: ["script/permission-question"]
evidence: ["reproduction"]
watches: []
test: ""
queue: "77"
---

## Change

permission_question's OUTWARD_STEP gains three narrow branches: stopping, killing, terminating, restarting or shutting down a process, server, daemon, instance, worker, tunnel, watcher or listener; naming a ruleset or branch protection; and updating, changing, applying, setting or configuring a pronoun toward an API. The module docstring's outward-step list names them.

## Evidence

Two sightings: a stop-gate push to stop a duplicate local process the classifier denies as destructive, and a block on a reply ending before a GitHub ruleset change via the API that leaves the machine. In a scratch replay before the fix, closing_question returned the offer for stop-the-duplicate-process, kill-the-leftover-server, restart-the-worker-process, update-it-through-the-GitHub-API and change-the-branch-protection-ruleset messages; after the fix all five are exempt while local controls (fix the report, stop the test runner) are still sent back. tests/lint.sh passed on both edited files; test_turn_end_gate.py (82 tests, four cases added to the outward-step test) passed through tests/parallel_tests.py from the edited worktree.

## Result

The stop gate no longer pushes the session to take a step the user must approve: ending a process it did not start, or changing ruleset, branch protection or an API setting. It still sends back permission questions about local reversible steps.

## Watch

-

## Back-out

Revert the three OUTWARD_STEP branches and their docstring clauses.

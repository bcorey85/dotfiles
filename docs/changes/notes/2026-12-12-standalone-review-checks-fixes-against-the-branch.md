---
type: "Change"
change_type: "fixed"
title: "Standalone review checks fixes against the branch ticket"
description: "Without a plan, standalone review passes ticket criteria to reviewers and coders and checks affected criteria before granting credit."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T13:20:29-06:00"}
seq: 39
kind: "procedure-rule"
components: ["agent/review-loop"]
evidence: ["work incident"]
watches: []
asked: "2026-12-12: the user directed the session to fix #437"
proof: ["2026-12-12 local Git replay: resolve-task-dir.sh returned 4 without a folder, 0 for a ticket without a plan and 3 for two matches. The ticket search changed from no matches to tests/test_new.py:1 after the simulated fix."]
queue: "437"
---

## Change

In `claude/.claude/skills/_shared/review-loop.md`, Step 1 saves the branch ticket's criteria before dispatch, including seeded fixes. Step 5 checks the resulting files and blocks credit on a contradiction or missing evidence for an affected criterion.

## Evidence

work incident

## Result

The search caught the prohibited name in a new untracked test. All 20 resolver tests passed. The replay exercised local resolution and search, not a model run or live Jira.

## Watch

On the next standalone ticket review, check the saved criteria and evidence for the last fix pass.

## Back-out

Revert this change.

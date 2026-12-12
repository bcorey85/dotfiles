---
type: "Change"
change_type: "changed"
title: "Separate merge gate file growth from module concentration"
description: "The merge gate computes one finding per flagged file and reads the open issues into one ordered snapshot."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T11:00:09-06:00"}
seq: 4
kind: "fix"
components: ["script/merge-gate"]
evidence: ["tests"]
watches: []
test: ""
queue: "330"
---

## Change

`claude/.claude/scripts/lib/file_growth.py` computes growth and inherited churn for `claude/.claude/scripts/tools/merge_gate.py`. Existing files and sources of moved lines use the same calculation. `claude/.claude/scripts/code/concentration.py` keeps its existing import surface. `claude/.claude/scripts/lib/collapse_queue.py` reads and sorts issues once, and owns the gate’s full-path match and per-branch duplicate check. `claude/.claude/scripts/CLAUDE.md` points to the new owner.

## Evidence

Compared the old and new findings over six committed diff ranges ending at e2b0175cd, from one to forty first-parent commits back. Ran the concentration and merge gate checks.

## Result

All six ranges matched on path, net growth, line count, limit, churn and both flags. All 62 focused tests passed. The gate still uses gh_queue.py new and progress: its automatic writes require repo-relative paths, unlike the basename suggestions for manual queue intake.

## Watch

-

## Back-out

Revert the refactor together with its owner line.

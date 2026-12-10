---
type: "Change"
change_type: "changed"
title: "Share the merge gate’s agent-evals command runner"
description: "The merge gate resolves and runs agent-evals commands through one helper."
generated: {"by": "pi/gpt-6.2-sol", "at": "2026-12-10T00:06:37-06:00"}
seq: 1
kind: "fix"
components: ["script/merge-gate"]
evidence: ["census"]
watches: []
test: ""
queue: "330"
---

## Change

`claude/.claude/scripts/lib/script_utils.py` runs the three agent-evals commands used by the merge gate. `claude/.claude/scripts/lib/merge_gate_paths.py` names its settings file directly when reporting malformed hooks, and documents the shared error for any failure to determine protected paths from a revision.

## Evidence

census

## Result

The three callers no longer resolve and start agent-evals scripts separately. Missing commands still refuse the affected check and name the missing file.

## Watch

-

## Back-out

Revert the commit.

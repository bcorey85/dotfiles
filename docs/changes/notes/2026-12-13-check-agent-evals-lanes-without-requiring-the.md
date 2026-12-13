---
type: "Change"
change_type: "fixed"
title: "Check agent-evals lanes without requiring the dotfiles layout"
description: "The merge gate uses the verified landing repository to decide whether toolkit settings and change notes are required."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-13T08:20:59-06:00"}
seq: 1
origin: "user"
kind: "fix"
components: ["script/merge-gate"]
evidence: ["census"]
watches: []
test: ""
asked: "2026-12-13: Fix repository detection rather than bypass the merge gate for agent-evals."
---

## Change

`claude/.claude/scripts/tools/land_lane.py` passes the verified repository to `claude/.claude/scripts/tools/merge_gate.py` on each pass. Only github.com/bcorey85/agent-evals is exempt from the dotfiles change bundle and mandatory hook registry. `claude/.claude/scripts/lib/merge_gate_paths.py` still protects the registry path and reads it whenever tracked.

## Evidence

census

## Result

An agent-evals lane no longer fails for missing dotfiles settings and notes. CI workflows and the files they name remain protected. Unknown remotes retain both requirements.

## Watch

-

## Back-out

Revert the repository argument and the two conditional checks together.

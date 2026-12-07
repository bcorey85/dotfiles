---
type: "Change"
change_type: "changed"
title: "Lane rules stop handing the user a land line for approved work"
description: "The global CLAUDE.md lane-command rule drops 'merge lines included', and orchestration.md's main-push line says the session lands a lane (merge_gate.py, or land_lane.py after the user approves the work) and never hands the user a land line."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T19:54:13-06:00"}
seq: 33
kind: "user-rule"
components: ["rule/global-claude-md", "rule/orchestration"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-06: if the user approved the work, the user is not asked to approve or run the merge"
proof: []
unmeasured: "Wording that matches git-discipline-gate Rule 12 (change 2026-12-06 the-session-lands-an-approved-lane-with-land-lane); the gate enforces it, so a meter run grades nothing the gate does not."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `CLAUDE.md` Safety Rails: a lane sends every command for the user to its session; "merge lines included" is gone.
- `orchestration.md` Git: "Hand a push or merge line for main only after..." becomes "Land a lane on main (merge_gate.py, or land_lane.py after the user approves the work) only after...", and adds "Never hand the user a merge or land line for approved work."

## Evidence

User rule, 2026-12-06, the same ruling as the Rule 12 gate change.

## Result

Prose now agrees with the gate.

## Watch

The next landed lane: no land line reaches the user.

## Back-out

Revert this commit.

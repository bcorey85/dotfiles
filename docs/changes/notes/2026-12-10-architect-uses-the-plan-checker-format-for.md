---
type: "Change"
change_type: "fixed"
title: "Architect uses the plan checker format for expected red"
description: "The architect checks the supported Expected red form and omits it for phases that do not defer a Quality check."
generated: {"by": "pi/openai", "at": "2026-12-10T00:11:45-06:00"}
seq: 1
kind: "fix"
components: ["skill/architect-core"]
evidence: ["judgment"]
watches: []
test: ""
proof: ["procedure run: Pi architect 2026-12-10, architect-236-proof.log in the fix/architect-expected-red-form worktree git dir; one exact Quality check line and no sentinel; plan_check.py check accepted the line with phase scaffolding"]
queue: "236"
---

## Change

`claude/.claude/skills/architect-core/SKILL.md` points to the checker’s Expected red grammar before the architect writes such a line, and omits the line if no later phase turns that check green. OpenCode’s port already reads this same skill.

## Evidence

judgment: procedure rule (the required line form and when to omit it). A Pi architect run used the worktree prompt, emitted the repo’s exact Quality check in Phase 1, and emitted no Expected red line in Phases 2 or 3. With only phase-status and verification scaffolding added, `plan_check.py check` accepted the output.

## Result

The architect emitted a declaration that the plan checker accepts, without adding an invalid `Expected red: none` line.

## Watch

No telemetry watch. Existing plan checks still reject malformed declarations.

## Back-out

Revert the architect format bullet and its anchor update together.

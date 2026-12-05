---
type: "Change"
change_type: "changed"
title: "Refactor and close-branch load arguments once"
description: "Refactor keeps $ARGUMENTS only in its final section and close-branch names the verify-prep operand by word instead of pasting $ARGUMENTS into a shell code block."
generated: {"by": "claude-code/gemini-4-neon", "at": "2026-12-04T23:13:11-06:00"}
seq: 21
kind: "fix"
components: ["skill/refactor", "skill/close-branch"]
evidence: ["transcript read"]
watches: []
test: ""
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

Updated `claude/.claude/skills/refactor/SKILL.md` so step 2 and step 4 refer to the argument by word and `$ARGUMENTS` appears once, under `## Code to refactor`. Updated `claude/.claude/skills/close-branch/SKILL.md` Step 1 so the `verify-prep` command names its operand (`[<ticket, dir, plan or spec>]`) by word instead of pasting `$ARGUMENTS` into the bash block (`$ARGUMENTS` stays once under `## Arguments`). `verify-branch` was already deleted.

## Evidence

Hillclimb lane `96962f04` showed `$ARGUMENTS` expanding five times in `refactor/SKILL.md` and pasting prose directly into the `verify-prep` shell command line in closing skills. Queue item: `refactor-verify-branch-and-close-branch-paste-the`.

## Result

Both skills load the argument text once at the bottom and keep shell examples free of raw `$ARGUMENTS` substitution; `rule-anchors.sh check` passes.

## Watch

None.

## Back-out

Revert the edits to `claude/.claude/skills/refactor/SKILL.md`, `claude/.claude/skills/close-branch/SKILL.md`, and `docs/rule-anchors.md`.

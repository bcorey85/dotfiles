---
type: "Change"
change_type: "fixed"
title: "The rule-meter gate checks Markdown, not skill scripts"
description: "Changing a script under a skill no longer triggers the merge gate's prompt evidence check."
generated: {"by": "pi/gpt-5.3-codex", "at": "2026-12-10T00:21:56-06:00"}
seq: 2
kind: "fix"
components: ["script/merge-gate"]
evidence: ["census"]
watches: []
test: ""
---

## Change

`claude/.claude/scripts/lib/merge_gate_paths.py` requires the Markdown suffix for rule-prose paths under agents, skills and rules. Top-level Markdown in `claude/.claude/` still counts.

## Evidence

census

## Result

Under `claude/.claude/skills/`, the matcher counts `review/SKILL.md`, but not `review/log-review-finding` or `refactor/scripts/shape_clones.py`.

## Watch

None.

## Back-out

Revert the commit.

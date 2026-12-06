---
type: "Change"
change_type: "removed"
title: "Remove unused orient skill"
description: "Remove the unused orient skill (0 work uses in 104 days) and drop its reference in _shared/nvim-jump.md."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T15:18:45-06:00"}
seq: 10
kind: "user-rule"
components: ["skill/orient"]
evidence: ["census"]
watches: []
asked: "2026-12-06: remove the unused orient skill after confirming zero work uses in 104 days"
---

## Change

- Deleted `claude/.claude/skills/orient/SKILL.md` (821 words; ~60 always-loaded description words removed from every session).
- Removed the `/orient walk` reference in `claude/.claude/skills/_shared/nvim-jump.md`.

## Evidence

census

## Result

Removes an unused skill and its always-loaded description from every session's startup context.

## Watch

-

## Back-out

-

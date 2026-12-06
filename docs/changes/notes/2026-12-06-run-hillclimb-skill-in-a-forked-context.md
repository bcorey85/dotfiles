---
type: "Change"
change_type: "changed"
title: "Run hillclimb skill in a forked context"
description: "Run hillclimb in a forked context so session-read and pricing calls stay out of the main session context."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T14:55:10-06:00"}
seq: 9
kind: "fix"
components: ["skill/hillclimb"]
evidence: ["census"]
watches: []
---

## Change

- Added `context: fork` to `claude/.claude/skills/hillclimb/SKILL.md` so session-read, pricing, and queue calls run in a forked subagent rather than re-reading the main session's ~200k-token context on every call.
- Updated `description` so the main session knows to present the fork's report verbatim to the user without re-reading transcripts or re-queuing.

## Evidence

census

## Result

Session-read, waste, pricing, and queue calls execute in a forked context; the main session receives only the final hillclimb report.

## Watch

-

## Back-out

-

---
type: "Change"
change_type: "fixed"
title: "Hillclimb reader-brief drops --quote heredoc and agy settings allows hillclimb tools"
description: "Switches hillclimb reader-brief next --quote from a heredoc to an inline argument so agy prefix-allow matches, and allows the remaining hillclimb tools in agy settings.json."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T19:37:47-06:00"}
seq: 32
kind: "fix"
components: ["skill/hillclimb"]
evidence: ["session"]
watches: []
test: ""
---

## Change

- `claude/.claude/skills/hillclimb/reader-brief.md`: replaces `next <run> <group> --quote - <<'QUOTE_END'` with inline `next <run> <group> --quote '<the quote>'` (which `hillclimb_reads.py` already supports) so `agy` prefix auto-approval matches on every page.
- `gemini/.gemini/antigravity-cli/settings.json`: adds `hillclimb_waste.py`, `hillclimb_session_waste.py`, and `moment_price.py` to `permissions.allow` alongside `hillclimb_reads.py`.

## Evidence

session

## Result

`agy` hillclimb reader subagents no longer break prefix-allow with a heredoc on `next --quote`.

## Watch

-

## Back-out

Revert the commit on `fix/hillclimb-agy-no-heredoc`.

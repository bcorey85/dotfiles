---
type: "Change"
change_type: "changed"
title: "Load toolkit-script-rules on trigger instead of @-including in every session"
description: "Replace the @docs/toolkit-script-rules.md include in root CLAUDE.md with a trigger pointer so non-script sessions stop re-sending ~6.1K tokens on every model call."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T14:59:23-06:00"}
seq: 9
kind: "user-rule"
components: ["rule/global-claude-md"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-06: replace @docs/toolkit-script-rules.md always-loaded include with a write-a-script trigger pointer"
proof: []
unmeasured: "Rule-meter check confirming script sessions still read toolkit-script-rules.md on the trigger pending Opus rate window reset (2026-12-06T23:00Z)."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- Replaced `follow @docs/toolkit-script-rules.md` in root `CLAUDE.md` with a trigger pointer (`before you write or patch any script under claude/.claude/scripts/ or claude/.claude/skills/*/scripts/, read docs/toolkit-script-rules.md`).
- Left `docs/toolkit-script-rules.md` and its transitive `@~/dotfiles/claude/.claude/scripts/CLAUDE.md` include verbatim so script sessions that read the rules on the trigger still get the scripts owner file.

## Evidence

Seven-day cross-session context waste audit showed `docs/toolkit-script-rules.md` (~1.6K tokens) and its transitive `claude/.claude/scripts/CLAUDE.md` include (~4.5K tokens) re-sending ~6.1K tokens on every model call in non-script sessions (~134K tokens/session across ~29 calls/session). Approved by user on 2026-12-06.

## Result

Removes ~6.1K always-loaded tokens from every non-script session in `dotfiles` (and paired edit in `agent-evals`). Trigger-read rate verification runs after the Opus rate window resets.

## Watch

None (user rule; follow up with session-waste read and rule-meter check after Opus window reset).

## Back-out

Revert the commit on `feat/trigger-script-rules` to restore `@docs/toolkit-script-rules.md` in `CLAUDE.md`.

---
type: "Change"
change_type: "fixed"
title: "Lane brief and docs name build_changes new --body -"
description: "Lane brief, dotfiles docs, and METHOD.md now name build_changes.py new --body - so lanes write and rebuild a change note in one call instead of 7 to 9."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T15:33:29-06:00"}
seq: 11
kind: "fix"
components: ["script/build-changes", "shared/lane-brief"]
evidence: ["judgment"]
watches: []
test: ""
unmeasured: "CLI syntax update (adding the already-shipped --body - flag to the documented invocation); not a behavioral prompt rule competing against model instinct, so no rule-meter run applies."
---

## Change

Updated `claude/.claude/skills/_shared/lane-brief.md`, `docs/agent-evals.md`, `docs/improvement-loop.md`, and `agent-evals/METHOD.md` to document `build_changes.py new "<title>" --by <actor> --body - <<'EOF' ... EOF` and removed the separate fill and rebuild steps.

## Evidence

judgment

## Result

Each of the four files now names `build_changes.py new ... --body -` for single-call validation, write, and rebuild; no file tells a session to fill a printed stub and rerun `build_changes.py`. Verified by writing this change note itself with `--body -`.

## Watch

-

## Back-out

Revert the four documentation lines to the three-step `new`, fill, rebuild instructions.

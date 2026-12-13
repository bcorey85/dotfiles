---
type: "Change"
change_type: "added"
title: "Code logs a user word ruling as a word-ruling line"
description: "/code logs a user word ruling with plan_edit.py deviation in the word-ruling form."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-10T13:00:00-06:00"}
seq: 2
kind: "user-rule"
components: ["skill/code"]
evidence: ["command replay"]
watches: []
asked: "2026-12-10: A word ruling the user gives during /code lands in the plan as a fixed line that checks can read."
proof: ["2026-12-10 lane run: plan_edit.py deviation with a word-ruling line in a scratch glossary repo appended it under Plan Deviations, and plan_check.py read it with no ruling row"]
unmeasured: "The /code line is a prose rule the meter cannot grade."
---

## Change

`claude/.claude/skills/code/SKILL.md` gains one line: a user word ruling is logged with `plan_edit.py deviation <plan> "<word-ruling line>"`, in the form `_shared/plan-format.md` names. `plan_check.py` then reads the line under `## Plan Deviations`.

## Evidence

command replay

## Result

No test (prose only). A refusal in `plan_edit.py` of a ruling with no glossary row and a matching `/fix` line were built and then cut on the user's ruling (2026-12-10): the toolkit must not depend on a glossary's layout.

## Watch

None.

## Back-out

Revert the commit.

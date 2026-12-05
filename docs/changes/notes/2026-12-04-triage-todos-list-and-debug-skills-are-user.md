---
type: "Change"
change_type: "changed"
title: "triage, todos, list and debug skills are user-invoked only"
description: "Four unused or non-triggering skills leave the always-loaded model skill list and keep one-line slash-menu descriptions, cutting routing noise while staying reachable via slash commands."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-04T12:01:33-06:00"}
seq: 1
kind: "user-rule"
components: ["skill/triage", "skill/todos", "skill/list", "skill/debug"]
evidence: ["census", "user rule"]
watches: []
test: ""
asked: "2026-12-04: user asked to disable model invocation on the unused skills after an audit of work-log usage and trigger rates"
proof: []
unmeasured: "No intake number counts how often the model loads these skills on its own; each stays reachable by its slash command."
---

## Change

`skills/triage/SKILL.md`, `skills/todos/SKILL.md`, `skills/list/SKILL.md`, and `skills/debug/SKILL.md` gain `disable-model-invocation: true`, and their descriptions drop their trigger-phrase lists down to one sentence for the slash menu. The model no longer sees these four skills in its Skill tool list; `/triage`, `/todos`, `/list`, and `/debug` still run when invoked by the user.

## Evidence

Work-log skill usage over the 30 days ending 2026-12-04: `triage` 0 calls (last 2026-10-15), `todos` 0 calls (last 2026-10-14), `list` 0 calls, `debug` 2 calls (and 0 of 12 model triggers in the trigger census). Caller check across the toolkit found no skill or agent invoking any of the four via the Skill tool. `escape` was left model-invocable because `skills/peer-review/SKILL.md` invokes `/escape`.

## Result

Four unused skill descriptions leave the always-loaded model skill list at no routing cost.

## Watch

None: see unmeasured.

## Back-out

Remove `disable-model-invocation: true` from the four `SKILL.md` files and restore their trigger-phrase descriptions.

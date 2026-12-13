---
type: "Change"
change_type: "added"
title: "Resume an interview from verified decisions"
description: "Use /interview to explore one decision, keep an explicit record and pick it up in a fresh conversation."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-13T09:06:21-06:00"}
seq: 2
origin: "user"
kind: "user-rule"
components: ["skill/interview"]
evidence: ["judgment"]
watches: []
asked: "2026-12-13: add an opt-in Claude interview that preserves the discussion and its stopping point across sessions"
unmeasured: "The rule meter cannot judge whether an adaptive conversation captured the user's intent or whether a later session preserved that understanding. No model trial."
---

## Change

Call `/interview <topic>` for a numbered overview and concrete questions. `/interview pause` saves the current boundary. `/interview resume <topic>` starts from the verified record. Keep ticket decisions in their existing log, separate from personal preferences. No change to automatic planning or review.

## Evidence

Judgment. The command is user-invoked. Its record lookup and read-back apply to every continuation, including one after compaction.

## Result

One skill in the main conversation. It looks up facts before asking, distinguishes an inference from a confirmed choice and provides a copyable handoff when persistence fails.

## Watch

-

## Back-out

Remove `skills/interview/SKILL.md` and its anchor rows. Leave saved decisions intact.

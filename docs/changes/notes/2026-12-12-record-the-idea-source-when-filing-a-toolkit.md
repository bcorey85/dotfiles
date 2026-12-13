---
type: "Change"
change_type: "changed"
title: "Record the idea source when filing a toolkit change"
description: "The lane brief, hook and docs include the required change-note origin."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T22:05:02-06:00"}
seq: 57
origin: "user"
kind: "procedure-rule"
components: ["script/build-changes", "shared/lane-brief"]
evidence: ["procedure run"]
watches: []
proof: ["Issue 445: build_changes.py new --origin user --queue 445 wrote this note; source-yield 2026-12 counts it under user."]
queue: "445"
---

## Change

`claude/.claude/skills/_shared/lane-brief.md` passes the idea source to the change builder with `--origin`. The monthly source-yield report groups the month's changes by this field instead of inferring a source from the evidence.

## Evidence

procedure run

## Result

The command in the lane brief includes the required argument. Older notes without a source remain valid.

## Watch

-

## Back-out

Revert these command examples with the builder's origin requirement.

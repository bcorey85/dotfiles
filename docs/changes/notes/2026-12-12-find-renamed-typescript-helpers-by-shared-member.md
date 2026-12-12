---
type: "Change"
change_type: "fixed"
title: "Find renamed TypeScript helpers by shared member use"
description: "The opt-in reader can suggest a renamed TypeScript helper when its body and its uncommon member accesses match."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T16:25:07-06:00"}
seq: 45
kind: "fix"
components: ["script/helper-hints"]
evidence: ["reproduction"]
watches: []
queue: "483"
---

## Change

`claude/.claude/skills/refactor/scripts/helper_hints.py` adds a TypeScript candidate when normalized body similarity is at least 0.75 and shared uncommon members cover at least half of each function's distinct members. Require both a method call and a non-call member access in the same roles. A member is uncommon when at most a tenth of the catalog uses it, with a floor of one function. The previous text and shape matches still apply. No new process, cache or hook registration.

## Evidence

In the #469 follow-up probe, a selection helper using array membership instead of a set and a hostname helper using a regular expression both missed their owners. An unrestricted member match also paired unrelated framework handlers.

## Result

On the same two tuning examples the Write and Edit reader went from neither owner to both. Holding out each file against the rest of its app in turn gave identical ranked lists before and after: 14 suggestions across 49 functions in the Nuxt app, 32 across 36 functions in ticketsim. Parsed 68/68 and 41/41 selected files. These totals include old noise, not a precision estimate. Four prior coder proposals using existing helpers stayed silent. Seven-call local medians before and after were 105 and 103 ms for Write, 106 and 106 ms for Edit. Independent probes covered TSX and swapped member roles.

## Watch

Keep opt-in. These two probes are not held-out evidence or a demonstration of changed coder behavior. The #469 baseline still needs a task where a coder misses an existing helper.

## Back-out

Revert the change; no settings or data migration.

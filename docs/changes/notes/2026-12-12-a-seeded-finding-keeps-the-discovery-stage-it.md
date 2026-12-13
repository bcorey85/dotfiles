---
type: "Change"
change_type: "fixed"
title: "A seeded finding keeps the discovery stage it names"
description: "A manual PR catch seeded through /review findings= is logged as pr-human, not cc."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-12T21:26:54-06:00"}
seq: 56
kind: "fix"
components: ["script/fix-loop-end", "script/log-escape", "skill/escape", "skill/review"]
asked: "2026-12-12: the user approved this lane's bug and stale-text fixes in its held components"
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_fix_loop_end.py::SeedAndEscapeTest.test_seed_keeps_the_stage_a_finding_names_and_stamps_cc_only_when_it_names_none"
---

## Change

`review/fix_loop_end.py` `seed` keeps an item's own `stage` when it names no PR comment, and stamps `cc` only when it names none. `skills/escape/SKILL.md` asks for `stage` (`pr-human` for a person's PR read, `cc` only for a `/cc` comment), and the `skills/review-findings/SKILL.md` findings example carries it.

Rule files: `claude/.claude/skills/escape/SKILL.md`, `claude/.claude/skills/review-findings/SKILL.md`.

## Evidence

The second audit traced a manual PR catch to `stage_found: cc`: neither skill asked for the stage, and seed overwrote any given stage with `cc`, so the catch counted against `/cc`.

## Result

A seeded `pr-human` item keeps `pr-human`; an item with no stage gets `cc`.

## Watch

-

## Back-out

Revert the change.

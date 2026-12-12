---
type: "Change"
change_type: "changed"
title: "Plan word rulings can name a preferred term alone"
description: "A word ruling can name the preferred term with or without alternatives. Glossary layout and the meaning of each term stay with the reviewer."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T09:06:58-06:00"}
seq: 3
kind: "procedure-rule"
components: ["skill/eng-spec", "skill/code"]
evidence: ["work incident"]
watches: []
asked: "2026-12-12: the user asked for the remaining glossary mismatch to be fixed across projects with different glossary layouts"
proof: ["2026-12-12 plan_check.py check replay: 12 valid rulings accepted, 9 malformed rejected across three layouts; GIT_TRACE showed one glossary listing per check. Preferred-only failed before this change."]
queue: "438"
---

## Change

`claude/.claude/skills/_shared/plan-format.md` makes the entire `, not …` clause optional. `claude/.claude/skills/eng-spec/templates/spec-template.md` leaves Retired blank when nothing is ruled out. The plan table does not prescribe the glossary format.

`claude/.claude/scripts/code/plan_check.py` checks once for a tracked glossary. `claude/.claude/scripts/lib/domain_language.py` checks the ruling syntax, not the glossary text. Both kinds of ruling scan the same numbered lines through `RulingSource` in `claude/.claude/scripts/lib/standing_rulings.py`.

## Evidence

work incident

## Result

The original plural rejection came from a discarded row matcher. The shipped check already accepted `rights`. The CLI now also accepts a preference alone, including one scoped to output. A dangling `not` still fails. The same checks passed with a retired-word table, an Avoid entry and a heading alone. No model was run.

## Watch

Check the next plan failure that cites a word ruling for a rejected valid form.

## Back-out

Revert the change after checking existing plans for preferred-only rulings.

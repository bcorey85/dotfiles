---
type: "Change"
change_type: "added"
title: "Plan check fails a spec with no Domain Language section and a malformed word ruling"
description: "In a repo that tracks a glossary, plan_check fails a spec with no Domain Language section and a word ruling line off its form."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-10T12:00:00-06:00"}
seq: 1
kind: "user-rule"
components: ["script/plan-check", "skill/eng-spec"]
evidence: ["command replay"]
watches: []
asked: "2026-12-10: Domain words get a plan section and a fixed word-ruling line, checked by plan_check when the repo has a glossary; the toolkit never depends on a glossary layout."
proof: ["2026-12-10 lane run: plan_check.py check on a copy of this branch spec with its Domain Language heading renamed printed the missing-section row; the unedited spec passed it"]
unmeasured: "The spec template section, the phase 5 line and the plan-format line are prose rules the meter cannot grade."
---

## Change

`claude/.claude/scripts/lib/domain_language.py` owns the word-ruling line form and the `## Domain Language` section test, and the list of glossaries a repo tracks (moved from `review_loop_plan.py`). `plan_check.py check` prints a row for a `spec.md` with no such section, and for each word ruling line in `03-decisions.md` or `## Plan Deviations` that does not match the form. Both checks run only when the plan's repo tracks a glossary, and neither reads the glossary's text. The spec template (`claude/.claude/skills/eng-spec/templates/spec-template.md`) gains the section, `claude/.claude/skills/_shared/plan-format.md` names the section and the line form, and eng-spec phase 5 (`claude/.claude/skills/eng-spec/phases/5-decisions.md`) logs a ruled word in that form. `standing_rulings.py` shares its walk of the two ruling sources. To stay under the eng-spec word ceiling, lines that repeated a rule stated elsewhere were cut: two template comments and the close-branch note in `_shared/plan-format.md`, and the emphasis line and a rationale clause in phase 5.

## Evidence

command replay

## Result

Two CLI tests: a word ruling line off the form fails, and a spec with no section fails in a glossary repo. A repo with no glossary still passes a spec with no section (existing test). A check that a glossary row backs each ruling was built and then cut on the user's ruling (2026-12-10): glossaries differ by repo, and the toolkit must not depend on their layout.

## Watch

None.

## Back-out

Revert the commit.

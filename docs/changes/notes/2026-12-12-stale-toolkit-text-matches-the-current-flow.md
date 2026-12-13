---
type: "Change"
change_type: "fixed"
title: "Stale toolkit text matches the current flow"
description: "Agent, skill and README text that named retired steps, wrong files or wrong dispatchers is corrected."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-12T21:26:58-06:00"}
seq: 60
kind: "fix"
components: ["agent/test-intent-reviewer", "agent/code-reviewer", "agent/spec-criteria", "agent/spec-leak-check", "agent/spec-research", "agent/spec-questions", "shared/plan-format", "shared/review-loop", "skill/code", "skill/eng-spec", "skill/audit", "skill/escape"]
asked: "2026-12-12: the user approved this lane's bug and stale-text fixes in its held components"
evidence: ["census"]
watches: []
test: ""
---

## Change

- test-intent-reviewer: uses dispatched plan and criteria paths; else looks up `spec.md`, `plan.md`, one `*-05-plan.md`, and takes resolver exit 5's flat file.
- code-reviewer: a prompt's base and file list are the scope even with no handoff block.
- eng-spec 6b-review: a finding row logs `fixed`, `deferred` or `none`, not always `fixed`.
- plan-format and spec-criteria: criteria are written in Phase 6 step 17 by `spec-criteria` and reconciled by the Close pass.
- spec-questions, spec-leak-check, spec-research: dispatched by `goal_blind_research.py` (the OpenCode copies keep `goal-blind-researcher`, which still exists there).
- fork-runner and `code_wait.py`: a returned or delivered report is used directly; only an id alone waits on the notice or `code_wait.py agent`.
- code skill: the run folder holds the review loop's own files.
- README: one recommendation list, one architect, a stop after every phase, the tick before staging, credit as a push reminder.
- audit/skills, audit/review, triage: no `/fix` skill or `via: agent` count, test-intent rows read as written, no `/code +deep`.
- refactor-rows, review-loop, 6b-review: no `desc=` (the writer drops it). escape: classes from `review_row_vocab.py check-labels --help`.

Rule files: `claude/.claude/README.md`, `claude/.claude/agents/code-reviewer.md`, `claude/.claude/agents/spec-criteria.md`, `claude/.claude/agents/spec-leak-check.md`, `claude/.claude/agents/spec-questions.md`, `claude/.claude/agents/spec-research.md`, `claude/.claude/agents/test-intent-reviewer.md`, `claude/.claude/skills/_shared/fork-runner.md`, `claude/.claude/skills/_shared/plan-format.md`, `claude/.claude/skills/_shared/refactor-rows.md`, `claude/.claude/skills/_shared/review-loop.md`, `claude/.claude/skills/audit/review.md`, `claude/.claude/skills/audit/skills.md`, `claude/.claude/skills/code/SKILL.md`, `claude/.claude/skills/eng-spec/phases/6b-review.md`, `claude/.claude/skills/escape/SKILL.md`, `claude/.claude/skills/triage/SKILL.md`.

## Evidence

The prompt audit and its second opinion, each line checked against the file it names.

## Result

Text only. The eng-spec tree is at 8,698 of 8,700 words by `spec_budget_gate.py`'s count.

## Watch

-

## Back-out

Revert the change.

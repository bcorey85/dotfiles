---
type: "Change"
change_type: "added"
title: "Reviewers grade findings by one severity core and a pack per lens"
description: "code-reviewer, test-reviewer, test-intent-reviewer and smell-reviewer each read the new severity core plus their own pack and tag findings by the core's mapping table: must-fix is fix plus [blocker], should-fix is fix, nit is nit."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T23:58:42-06:00"}
seq: 44
kind: "user-rule"
components: ["agent/code-reviewer", "agent/test-reviewer", "agent/test-intent-reviewer", "agent/smell-reviewer", "shared/severity-core"]
evidence: ["user rule", "bench"]
watches: []
test: ""
asked: "2026-12-06: install the unified reviewer severity rubric that passed the blind bench, one read line per reviewer, old severity prose left in place until the next bench ends"
unmeasured: "The four read lines: the rule meter has no scenario that grades a whole rubric read; the rubric's effect was graded by the blind kappa bench instead."
---

## Change

- New `skills/_shared/severity-core.md` (gate, impact bar, three-level ladder, routing, consumer mapping) and `skills/_shared/severity-packs/{code,test,smell}.md`, copied verbatim from the bench kit (draft v3); the 2026-12-07 change then edits pack lines the bench did not grade.
- One read line in `agents/code-reviewer.md` (code pack, plus the smell pack for its `[smell]` findings), `agents/test-reviewer.md` and `agents/test-intent-reviewer.md` (test pack), `agents/smell-reviewer.md` (smell pack), and in their opencode ports (the opencode code-reviewer hands structure to smell-reviewer, so it reads the code pack only). test-intent-reviewer tags by the test pack's `tags` line, since its report uses CULL and WEAK sections.
- The old severity prose in the agents, `reviewer-calibration.md` and `close-branch` stays until the next bench ends.

## Evidence

Blind kappa bench, draft v3: pooled kappa 0.83 and 0.76 across the two grader pairs, smell lens 0.85.

## Result

Bench in place of rule-meter runs (user ruling 2026-12-07, relayed by agent-evals-e8): off arm, the old ticket-bound rubric on rawkit run 1: the two graders split 7 vs 1 on M1+M3 calls, at most 1 of 7 agreed. On arm, the shipped kit-v4 (byte-identical to these files): round 4 held-out set, 21 of 23 agreed (kappa 0.83); round 1 regrade, 15 of 15 agreed (kappa 1.00).

Rule meter: no scenario grades a rubric read. The user ruled on 2026-12-07 (relayed by agent-evals-e8) that the blind bench counts as the measurement for the four read lines: pooled kappa 0.83 / 0.76, smell lens 0.85.

## Watch

Share of review-loop findings tagged `[blocker]` before and after; a rise past the bench's must-fix share flags the conflicting old prose.

## Back-out

Revert this commit: the four read lines and the four new files go.

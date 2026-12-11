---
type: "Change"
change_type: "changed"
title: "Refactor and close-branch log through the run row, finding rows and escape rows; the handoff and log verbs are gone from the skill text"
description: "/refactor and /close-branch log the prep's run row, one finding row per finding and one escape row per escape through the writers, following _shared/refactor-rows.md; /review gets a model-written handoff block."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-07T07:58:17-06:00"}
seq: 4
kind: "fix"
components: ["skill/refactor", "skill/close-branch"]
evidence: ["judgment"]
watches: []
test: ""
proof: ["session e44bca0a-ba48-43e3-b80e-9a62aa4a6486, 2026-12-07, run_id c9d3350a1d7080e2"]
queue: "139"
---

## Change

The refactor skill's step 5, 6d and 7e/7f and close-branch Step 5 item 3 call the writers directly: the run row the prep printed, finding rows and escape rows. The row shapes live in `_shared/refactor-rows.md`. The review hand-back is a `/review` call with a `handoff:` block of `tests-run:` and `flagged:`. Simplify runs the `Growth check` command that `simplify-prep` printed. The five rules the deleted log script enforced ship as procedure rules in the shared file: (R1) a plan-structure finding is fixed only with `ask_decided_by`; (R2) `miss_reason` is never `unknown`; (R3) an escape row only for a fixed or ask finding; (R4) simplify escapes are `class=complexity` and audit and targeted modes log no escape rows; (R5) one `guard` per escape class.

## Evidence

judgment: procedure rules, no rule-meter runs (agent-evals-9c ruling, 2026-12-07, decision 10). Proof: one real branch-mode /refactor run on this branch from the worktree's skill text (session e44bca0a-ba48-43e3-b80e-9a62aa4a6486, 2026-12-07). The prep printed the run row (diff_loc=2154); the smell-reviewer found one fix; a coder applied it; the writers logged run_id c9d3350a1d7080e2 (gate=smell-reviewer scope=branch-exit), finding_id fe25fd799792d98d (actioned=fixed) and one escape row (class=smell, guard=none, miss_reason=overlooked). R1-R5 held, and /review then ended done with credit recorded.

## Result

The run logged a run row, a finding row and an escape row through the writers with no input file, and every writer accepted its row.

## Watch

-

## Back-out

Revert the commit; the script change before it must be reverted with it.

---
type: "Change"
change_type: "changed"
title: "A new unit's Reuse Map line carries its rg search, and plan_check reruns it"
description: "Each new unit in a plan's Reuse Map carries the rg search it ran and the hit count; plan_check.py reruns the search and fails a count that differs. The architect's reuse section, architect-core's Reuse Map gate, code-reviewer's duplication step and complexity-reviewer's scope are retitled under Convergence, Accretion and Collapse pass, which now live in the dotfiles glossary; reviewers tag findings [accretion] and [collapse]."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T15:13:11-06:00"}
seq: 19
kind: "fix"
components: ["agent/architect", "skill/architect-core", "agent/code-reviewer", "agent/complexity-reviewer", "script/plan-check"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_plan_check.py::PlanCheckCliTest.test_check_fails_a_reuse_map_search_whose_count_differs_from_the_rerun"
proof: ["architect proof run from the worktree prompt, 2026-12-07, scratchpad spec.md: one new unit with a Searched line, plan_check check exit 0"]
queue: "235"
---

## Change

A new unit's Reuse Map line reads ``- New `<name>`: <why>. Searched: `rg <args>` → <N> hits``. `plan_check.py check` reruns each search from the repo root with the plan's folder left out (`lib/reuse_searches.py`) and fails a missing search, a count that differs, a command that is not one `rg` call, an option that runs another program, or a search whose patterns are all the unit's name. The plan-reviewer reruns nothing. `_shared/plan-format.md` names the line. The architect's "Pattern consistency" section becomes "Convergence: reuse before creating", architect-core's gate "Reuse Map: the Accretion gate", code-reviewer step 1 "Accretion: duplication in four forms", complexity-reviewer's scope "the five deletable shapes of a Collapse pass", each pointing at `docs/glossary.md`. Code-reviewer tags step 1 findings `[accretion]`; complexity-reviewer's `[complexity]` prefix becomes `[collapse]`. Net agent and skill prose lines fall by one.

## Evidence

judgment: procedure rules (a line format, a step and a tag), no rule-meter runs. Proof: one architect run from the worktree's architect.md and architect-core on a real dotfiles task wrote a Reuse Map with one new unit on the Searched form; `plan_check.py check` reran its search (1 line) and exited 0. A false count fails, pinned by the test.

## Result

The Reuse Map gate is checked by a rerun, not self-graded prose: a false "nothing does this" claim now fails plan_check when the search the architect ran finds lines it did not report.

## Watch

-

## Back-out

Revert the commit.

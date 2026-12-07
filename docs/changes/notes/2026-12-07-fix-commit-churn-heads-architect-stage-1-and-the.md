---
type: "Change"
change_type: "added"
title: "Fix-commit churn heads architect Stage 1 and the code-reviewer prompt"
description: "lib/fix_churn.py is the one 90-day fix-commit counter; concentration.py churn prints its summary, eng-spec phase 4 puts it first in the architect's Stage 1 prompt, and the review driver puts it first in every code-reviewer prompt."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T15:13:11-06:00"}
seq: 20
kind: "fix"
components: ["skill/eng-spec", "agent/code-reviewer", "script/concentration", "script/review-driver"]
evidence: ["judgment"]
watches: []
test: ""
proof: ["architect Stage 1 proof run, 2026-12-07, brief cites the churn header; role_review_prompt for code-reviewer on plan_format.py printed the churn block"]
queue: "183"
---

## Change

The fix-commit counter moves from agent-evals' tao_scoreboard.py into dotfiles `claude/.claude/scripts/lib/fix_churn.py` (one counter; the scoreboard patch imports it). `concentration.py churn [paths]` prints the churn lines: given paths, or the repo's files with 5 or more fix commits. Only files the concentration gate counts appear: no tests, lockfiles, generated files or docs folders. `concentration.py <base>` adds the churn of the branch's files. Eng-spec phase 4 runs `concentration.py churn` and puts its output first in the Stage 1 prompt; `review_loop_plan.churn_block` puts the churn of the files under review first in each code-reviewer prompt. A file at 5 or more names its Collapse pass command, and the header says a change to it weighs a Collapse pass against one more patch, so no architect or reviewer prose was added. `scripts/CLAUDE.md` names `fix_churn.py`, `rg_options.py` and `reuse_searches.py` as owners.

## Evidence

judgment: procedure step, no rule-meter runs. Proof: the Stage 1 brief of the architect proof run read the header and checked the touched files against it; a real `role_review_prompt` for code-reviewer on `plan_format.py` printed `12 claude/.claude/scripts/lib/plan_format.py Collapse pass: /refactor simplify claude/.claude/scripts/lib` ahead of the instructions.

## Result

Planning and diff review see which touched files keep needing fixes, from script output.

## Watch

-

## Back-out

Revert the commit.

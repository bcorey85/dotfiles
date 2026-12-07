---
type: "Change"
change_type: "fixed"
title: "Round-one smell-reviewer rules on each function in a new file"
description: "The round-one smell-reviewer prompt lists every function in a new non-test Python, TypeScript, Rust or SQL file, with the instruction to keep each in its file or name the shared module it belongs in."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T17:12:51-06:00"}
seq: 29
kind: "fix"
components: ["script/review-loop-plan"]
evidence: ["transcript read"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest.test_round_one_smell_prompt_lists_each_function_of_a_new_source_file"
queue: "255"
---

## Change

review_loop_plan.role_review_prompt adds, for the smell-reviewer, a list of every function in a new non-test Python, TypeScript, Rust or SQL file (path:line name, read by shape_clones.read_path_functions) under a rule-on-each line. The new files come from the review action's `new_files`, the list the loop already keeps in `state["diff"]`. A diff with no new file adds nothing. The nearest-functions catalog that once reached this prompt was lost when the old review loop was deleted.

## Evidence

transcript read: a round-one smell pass on a large diff left new private helpers in a new backend module unruled.

## Result

Replay of role_review_prompt on a temp repo: a committed new file with three functions lists all three under the rule; an untracked new test file and a diff with no new file add nothing.

## Watch

-

## Back-out

Revert the commit; the smell-reviewer prompt loses the list.

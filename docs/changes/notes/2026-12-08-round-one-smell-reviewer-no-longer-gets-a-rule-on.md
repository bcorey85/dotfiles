---
type: "Change"
change_type: "removed"
title: "Round-one smell-reviewer no longer gets a rule-on-each function list"
description: "The round-one smell-reviewer prompt no longer lists each function of a new file to rule on; the smell-reviewer reviews the whole branch-end diff again."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T00:00:00-06:00"}
seq: 10
kind: "user-rule"
reverts: "2026-12-07-round-one-smell-reviewer-rules-on-each-function-in"
components: ["script/review-loop-plan"]
evidence: ["user ruling"]
watches: []
test: ""
asked: "2026-12-08: the user ruled that the per-function list for new files be taken out of the round-one smell-reviewer prompt"
proof: []
unmeasured: "No bench run: a revert to the prompt the smell-reviewer had before the list."
queue: "255"
---

## Change

Reverts the per-function list. `review_loop_plan.role_review_prompt` no longer adds `new_functions_block` for the smell-reviewer; `NEW_FUNCTIONS_RULE`, `NEW_FILE_STATUSES` and the `shape_clones` import go. The review action no longer carries `new_files`. `shape_clones.read_path_functions` folds back into `read_functions`, its only caller. The driver test whose only subject was the list goes with it.

## Evidence

user ruling: the rule-on-each list narrowed the smell-reviewer onto the functions of new files.

## Result

Removing the per-function rule-on-each list restores full diff-wide smell review on branch-end diffs: the round-one smell-reviewer prompt keeps its whole-diff scope line and no longer appends the new-file function list. No run measured the change in findings.

## Watch

-

## Back-out

Revert this commit; the smell-reviewer prompt gets the list again.

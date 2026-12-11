---
type: "Change"
change_type: "changed"
title: "Review core collapse pass: dead code out, prompt text and fix loop end moved to their owners"
description: "review_core and review_driver drop under 800 lines; dead hand-back rows, the old round planner and the full_check re-exports are deleted; /fix escape and reply run from review/fix_loop_end.py."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T16:43:26-06:00"}
seq: 27
kind: "fix"
components: ["skill/review", "skill/fix"]
evidence: ["census"]
watches: []
test: ""
---

## Change

Dead code is deleted: hand-back rows with no reader, the old round planner, the full_check re-export block, and fallbacks for trees that are always written. The driver passes its run options once. Reviewer, fixer and ask-ruler prompt text moves from review_driver.py to review_loop_plan.py, its named owner. The /fix escape and reply commands move from review_core.py to review/fix_loop_end.py with the same arguments and output; its main loads, saves and prints the state once. run_fix_step reads agents_dir from opts only, and every role file is read through harness_call.py (merged from master), which the prompt builders in review_loop_plan.py import. /fix's SKILL.md names the new script.

## Evidence

census: review/ folder 4455 lines before, 3835 after with master's harness_call.py; review_core 929 to 771, review_driver 921 to 632.

## Result

The review suite passes. The escape and reply tests moved to test_fix_loop_end.py, the run_fix_step test call passes agents_dir through opts, and test_review_core.py gains a test for a mostly-UI mixed diff. The other test edits are import paths. One review_driver run on the same mid-size diff before and after ends the same way.

## Watch

-

## Back-out

Revert the branch commit.

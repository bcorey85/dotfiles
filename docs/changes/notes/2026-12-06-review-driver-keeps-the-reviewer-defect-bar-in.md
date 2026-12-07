---
type: "Change"
change_type: "changed"
title: "review_driver keeps the reviewer defect bar in reviewer prompts"
description: "Reviewer prompts now carry the whole role file but its frontmatter, so code-reviewer.md's Output Format section and its defect bar reach the reviewer again. The coder's fix prompt still drops it."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:30:25-06:00"}
seq: 2
kind: "structured"
components: ["script/review-core"]
evidence: ["bench"]
watches: []
test: ""
proof: ["2026-12-06-reviewcore1-b2-review-core-with-live-review-s-two"]
unmeasured: "feat/review-core runs in no live session until a swap, so no intake metric reads it."
overlap: "Measured together with the round-one lens split in one arm; the two cannot be split."
queue: "port-the-lens-split-defect-bar-and-a-fix-checks"
---

## Change

`scripts/review_driver.py` loads reviewer role files through `load_reviewer_instructions`, which strips only the
frontmatter. This reverses the Output Format strip for reviewers; `fix_prompt` keeps `load_role_instructions`.

## Evidence

A bench of planted-bug phases, review_core with and without the two parity fixes against live /review.

## Result

With both fixes review_core fixed 11 of 28 planted key slots, tying live /review, at $50.67 against $79.50; without them 1 of 28.

## Watch

None: unmeasured until a swap.

## Back-out

Call `load_role_instructions` in `review_prompt` again.

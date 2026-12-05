---
type: "Change"
change_type: "added"
title: "Phase 0 contracts for /fix skill hotfixes: aikido_targets owner, fix source constants, string_content move"
description: "Shared contracts for the /fix skill hotfixes: a single owner of Aikido target parsing, named fix-source constants, and string_content in script_utils. No behavior change."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-04T12:22:57-06:00"}
seq: 1
kind: "fix"
components: ["script/aikido-targets", "script/review-launch", "script/review-fix", "script/fork-review", "script/script-utils"]
evidence: ["judgment"]
watches: []
test: ""
asked: ""
proof: []
unmeasured: "Contract-only phase that moves and names existing code; nothing to measure."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

New `lib/aikido_targets.py` owns `parse_aikido` and `unique_targets` (moved or added there). `review_launch.py` gains the `FIX_SOURCES` constants and related fix-only names, and `review_fix.py` reads them. `string_content` moved from `fork_review.py` to `script_utils.py`. No behavior change.

## Evidence

Moves and constants only; no behavior is changed, so no new test.

## Result

Later phases import these names from one place.

## Watch

None.

## Back-out

Revert the change and delete `lib/aikido_targets.py`.


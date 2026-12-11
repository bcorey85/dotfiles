---
type: "Change"
change_type: "changed"
title: "full_check base-run comparison deleted"
description: "full_check no longer runs the check on HEAD to excuse pre-existing failures; its dead helpers, constants and tests are cut."
generated: {"by": "claude-opus-5-5/main", "at": "2026-12-07T00:30:00-06:00"}
seq: 2
kind: "user-rule"
components: ["script/full-check"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_full_check.py"
asked: "2026-12-06: cut the full_check dead code left by the verify stack collapse (#137)"
proof: []
unmeasured: "-"
---

## Change

The base run, the pre-existing comparison and their constants and tests are deleted from full_check and full_check_base. Their only callers were deleted with the verify stack.

## Evidence

user request: collapse the verify stack onto review_driver (#137).

## Result

full_check holds the one check run and its result rules; no result reads as pre-existing.

## Watch

-

## Back-out

Revert this commit; the base run returns.

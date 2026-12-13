---
type: "Change"
change_type: "changed"
title: "Review guard restores a rejected fix pass in one place"
description: "The review guard uses one whole-pass restore for failed stray checks and removed locks or transactions."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T21:10:03-06:00"}
seq: 54
kind: "fix"
components: ["skill/review"]
evidence: ["census"]
watches: []
test: ""
asked: "2026-12-12: The user selected #523 to simplify stray_guard.py."
queue: "523"
---

## Change

Only guard_pass decides to restore the whole pass. put_back_strays returns the check result and the stray diff path when tests pass. The restore saves the original pass and includes files changed by the check, without listing the same tree twice.

## Evidence

census: two whole-pass restore sites in stray_guard.py, one for failed checks and one for removed guards.

## Result

One restore site remains. All 52 review_core tests and targeted lint passed, including the case where a lock or transaction moves into a stray file.

## Watch

-

## Back-out

Revert the stray_guard.py refactor.

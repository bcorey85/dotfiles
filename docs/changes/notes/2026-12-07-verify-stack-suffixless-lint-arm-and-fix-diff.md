---
type: "Change"
change_type: "changed"
title: "Verify stack, suffixless lint arm and fix_diff deleted"
description: "verify-prep, verify-log, verify_common, verify_prep_scope and the suffixless lint arm are deleted; review_driver is the one branch-review entry point."
generated: {"by": "claude-opus-5-5/main", "at": "2026-12-07T00:10:13-06:00"}
seq: 1
kind: "user-rule"
components: ["script/review-driver"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_verifier_rows.py"
asked: "2026-12-06: collapse the branch-verify stack onto review_driver (#137)"
proof: []
unmeasured: "Parity run of old against new verdicts on live checkouts and frozen lane branches; the two mismatch classes (caller or setting skipped receipt, deferred close-pass row) were accepted as a lane ruling, 2026-12-07."
---

## Change

The old branch-verify stack and the suffixless lint arm are deleted. The surviving rule tests moved into plan_format, plan_check, queue_ticket and tree_fingerprint tests.

## Evidence

user request: collapse the verify stack onto review_driver (#137); parity record in the plan folder.

## Result

review_driver, review_credit and verifier_rows hold every verdict the old stack gave, apart from the accepted mismatch classes.

## Watch

-

## Back-out

Revert this commit; the old scripts return.

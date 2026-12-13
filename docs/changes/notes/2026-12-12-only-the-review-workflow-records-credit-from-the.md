---
type: "Change"
change_type: "fixed"
title: "Only the review workflow records credit from the command line"
description: "The review credit CLI checks a tree but can no longer stamp it while a review is waiting for a ruling."
generated: {"by": "openai-codex/gpt-6.3-astra", "at": "2026-12-12T16:47:55-06:00"}
seq: 46
kind: "fix"
components: ["script/review-credit"]
evidence: ["isolated review replay", "CLI regression test"]
watches: []
test: "tests/scripts/test_review_credit.py::ReviewCreditCli.test_direct_record_cannot_grant_review_credit"
queue: "168"
---

## Change

Removed `record` from `lib/review_credit.py`. The remaining `check` command does not write credit records. Git may still write tree objects when comparing merges. Finish the review to record credit through the review loop or driver. Their eligibility checks and the stored row format are unchanged.

## Evidence

In a disposable repository the driver paused on a protected-file ask. The loop refused the ask outcome, but the standalone record command wrote a matching credit. No shipped workflow called that command.

## Result

The regression test failed before the change. Now the old command fails without writing a row, and all 174 focused tests pass. The loop still relies on its caller to report the true ending; the store does not reconstruct review state.

## Watch

-

## Back-out

Revert this change to restore the standalone writer and its flags.

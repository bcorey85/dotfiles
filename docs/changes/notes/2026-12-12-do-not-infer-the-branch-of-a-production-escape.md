---
type: "Change"
change_type: "fixed"
title: "Do not infer the branch of a production escape"
description: "Production escapes without an explicit branch are recorded without borrowing the current checkout branch or its review credit."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T10:20:41-06:00"}
seq: 5
kind: "fix"
components: ["script/escape-rows"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_log_escape.py::LogEscapeTest.test_a_branchless_prod_item_does_not_claim_the_checkout_branch_or_credit"
---

## Change

Resolve the effective stage per finding before choosing a branch. A production finding needs an explicit branch in the findings JSON; other findings still fall back to git.

## Evidence

The CLI regression test reproduced a production item borrowing the checkout branch and its credit before the fix.

## Result

The writer preserves the finding, records branch attribution as failed, and exits 4 instead of claiming the wrong credit.

## Watch

-

## Back-out

Revert stage-aware branch resolution.

---
type: "Change"
change_type: "changed"
title: "reviewed_tree keeps fingerprinting only; saved-HEAD stores deleted"
description: "reviewed_tree.py no longer stores or reads saved-HEAD review records; credit lives in review_credit."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T23:31:22-06:00"}
seq: 44
kind: "fix"
components: ["script/reviewed-tree", "script/review-credit"]
evidence: ["judgment"]
watches: []
test: ""
---

## Change

reviewed_tree.py no longer stores or reads saved-HEAD review records; credit lives in review_credit. LOCK_TIMEOUT_SECONDS moved to review_credit.

## Evidence

judgment

## Result

reviewed_tree.py keeps fingerprinting only.

## Watch

-

## Back-out

Revert this commit.

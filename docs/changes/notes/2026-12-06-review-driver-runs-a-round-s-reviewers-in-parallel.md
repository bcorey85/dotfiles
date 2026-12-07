---
type: "Change"
change_type: "changed"
title: "review_driver runs a round's reviewers in parallel"
description: "review_driver.run_review_step dispatches a round's reviewers at once and records their findings in reviewer order."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T18:53:18-06:00"}
seq: 30
kind: "fix"
components: ["script/review-core"]
evidence: ["census"]
watches: []
test: ""
---

## Change

`review_driver.run_review_step` runs each round's reviewers in a thread pool and joins their findings in the round's reviewer order, as the old /review ran them in parallel. The formatter run before each check (format_review_files) already covers every `review_core.py verify` call: the driver is its only caller. Issue #105.

## Evidence

census

## Result

Targeted tests (test_review_core, test_review_driver, test_full_check): 172 passed.

## Watch

-

## Back-out

-

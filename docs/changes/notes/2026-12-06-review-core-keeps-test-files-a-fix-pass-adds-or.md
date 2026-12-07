---
type: "Change"
change_type: "fixed"
title: "Review core keeps test files a fix pass adds or grows"
description: "The review loop keeps a test file a fix pass grows, which it used to put back, and reviews added and grown test files next round."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T19:39:47-06:00"}
seq: 32
kind: "fix"
components: ["script/review-core"]
evidence: ["session"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest.test_fix_pass_test_file_for_its_finding_is_kept_and_joins_the_scope"
---

## Change

`review_core.py verify` keeps a test file that a fix pass adds, or grows by added lines only, and adds it to the review scope. Before, the stray-file check put back an existing test file that a fix pass grew, because the gate passes without it; a new test file was already kept but did not join the scope. A test file with deleted lines is still put back.

## Evidence

session

## Result

A /fix run keeps the test it writes for its own finding, and the next round's reviewers read it.

## Watch

-

## Back-out

-

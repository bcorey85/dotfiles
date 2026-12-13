---
type: "Change"
change_type: "fixed"
title: "Mark credit attribution unknown for missing PR commits"
description: "When the PR comment commit is unavailable, keep its SHA and report credit attribution as failed rather than recording a pre-credit catch."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:33:42-06:00"}
seq: 27
kind: "fix"
components: ["script/escape-rows"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_log_escape.py::LogEscapeTest.test_a_pr_comment_on_an_unavailable_commit_keeps_the_sha_without_claiming_pre_credit"
---

## Change

When the PR comment commit is unavailable, keep its SHA and report credit attribution as failed rather than recording a pre-credit catch.

## Evidence

Focused local command run. Reproducer: `tests/scripts/test_log_escape.py::LogEscapeTest.test_a_pr_comment_on_an_unavailable_commit_keeps_the_sha_without_claiming_pre_credit`.

## Result

When the PR comment commit is unavailable, keep its SHA and report credit attribution as failed rather than recording a pre-credit catch.

## Watch

-

## Back-out

-

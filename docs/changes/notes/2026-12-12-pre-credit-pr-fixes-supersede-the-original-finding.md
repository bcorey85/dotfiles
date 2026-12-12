---
type: "Change"
change_type: "fixed"
title: "Pre-credit PR fixes supersede the original finding status"
description: "A fixed pre-credit PR defect counts once, and only the exact reported path and line can close it."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T10:51:31-06:00"}
seq: 8
kind: "fix"
components: ["script/escape-rows", "script/fix-loop-end"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_fix_loop_end.py::SeedAndEscapeTest.test_pr_triage_and_fix_share_one_pre_credit_finding"
---

## Change

Give an inline comment or review-body finding a stable id scoped to its repository, branch and location, and use that id when a later fix changes the status. Treat paths from both JSON files as structured values.

## Evidence

The old command wrote distinct finding ids for triage and fix; the regression now gets the same id and fixed status. A scratch run with two same-line paths containing spaces marked only the fixed path as fixed.

## Result

A fixed pre-credit PR defect counts once, and only the exact reported path and line can close it.

## Watch

-

## Back-out

Revert the changed paths together.

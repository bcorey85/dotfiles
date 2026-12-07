---
type: "Change"
change_type: "fixed"
title: "A setting-skipped full check still lints the changed files"
description: "With the suites-on-GitHub setting on, full_check lints the files changed against the base and fails on a lint error, so the review loop fixes it or refuses credit."
generated: {"by": "claude-code/claude-fable-5-2", "at": "2026-12-07T10:13:55-06:00"}
seq: 11
kind: "fix"
components: ["script/full-check", "script/review-driver"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_full_check.py::FullCheckTest.test_main_with_an_on_setting_fails_on_a_lint_error_in_a_file_changed_since_the_base"
---

## Change

When the suites-on-GitHub setting skips the full check, `full_check.py` now runs `format_files.lint_problems` on the files changed against `--base` (HEAD with none). A failing linter gives `failed (lint of the changed files; the suites-on-GitHub setting skipped the rest)`, exit 1 and an unsatisfied receipt. A clean lint leaves the skipped, satisfied receipt as before.

## Evidence

census

## Result

A fix pass that leaves a lint error gets a `fix_checks` pass in the review loop, and credit is refused while the error stands. A lint-clean tree is credited as before.

## Watch

-

## Back-out

Revert the commit.

---
type: "Change"
change_type: "fixed"
title: "Dead helpers removed (is_sole_git_command, has_wordless_command, valid_receipt) and the suites-on-GitHub setting skips the full check only when the repo has .github/workflows/script-tests.yml"
description: "Dead helpers removed, and the suites-on-GitHub setting skips the full check only when the repo has a script-tests workflow."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T23:22:00-06:00"}
seq: 43
kind: "fix"
components: ["script/check-scope"]
evidence: ["judgment"]
watches: []
test: ""
---

## Change

Removed the dead helpers is_sole_git_command, has_wordless_command and valid_receipt. The suites-on-GitHub setting skips the full check only when the repo has .github/workflows/script-tests.yml.

## Evidence

judgment

## Result

No caller used the removed helpers. A repo without the workflow file now runs the full check.

## Watch

-

## Back-out

-

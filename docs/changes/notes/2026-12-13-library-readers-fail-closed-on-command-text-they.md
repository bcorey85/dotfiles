---
type: "Change"
change_type: "changed"
title: "Library readers fail closed on command text they cannot read"
description: "coder_gate, check_output.check_verdict and full_check read command text through bash_ast.read_command and fail closed on text it cannot read; a redirect after the last command of an &&/|| list is read."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-13T03:04:24-06:00"}
seq: 1
origin: "session-report"
kind: "fix"
components: ["script/coder-gate", "script/check-output", "script/full-check", "script/bash-ast"]
evidence: ["tests/scripts/test_coder_gate.py, test_check_output.py, test_full_check.py, test_suites_on_github.py and test_bash_ast.py cover each refusal"]
watches: []
test: "tests/scripts/test_full_check.py::FullCheckTest.test_a_targeted_run_of_unreadable_command_text_is_unverified_not_check_only"
---

## Change

The library readers (`check_scope`, `check_output`, `coder_gate`, `full_check`, `suites_on_github`) read command text through `bash_ast.read_command` instead of the shell scanners. Text it cannot read now fails closed. `coder_gate` refuses it with an unreadable-text reason. `check_output.check_verdict` returns NO_TESTS_RAN when the output shows no test ran, since unreadable text counts as a test command. `full_check` returns UNVERIFIED, not CHECK_ONLY_PASSED, for a targeted run of unreadable text. A redirect after the last command of an `&&` or `||` list is read, and a run of unreadable text is never run locally.

## Evidence

New tests in `test_coder_gate.py`, `test_check_output.py`, `test_full_check.py`, `test_suites_on_github.py` and `test_bash_ast.py` cover each of these cases.

## Result

Unreadable command text no longer passes a gate or earns a check-only receipt. Before, it fell through as a command with no test.

## Watch

None.

## Back-out

Revert the commit.

---
type: "Change"
change_type: "changed"
title: "Call-argument readers read through bash_ast; receipts refuse unreadable command text"
description: "command_call_arguments, script_call_arguments and variable_assignments read through bash_ast.read_command; fork_review, lane_sessions, transcript_waste and user_prompts use them; full_check_receipt refuses a run whose command text is unreadable."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-13T07:12:09-06:00"}
seq: 2
origin: "session-report"
kind: "fix"
components: ["script/shell-parsers", "script/full-check-receipt", "script/coder-gate"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_full_check_receipt.py::ReceiptValidityTest.test_a_satisfied_run_whose_command_text_cannot_be_read_is_not_valid"
---

## Change

`command_call_arguments` and `script_call_arguments` (launched_command) and `variable_assignments` (command_words) read the command through `bash_ast.read_command`. fork_review, lane_sessions, transcript_waste and user_prompts import them there. `receipt_problem` refuses a run whose command text cannot be read. A hook-path test pins the coder_gate deny on unreadable text.

## Evidence

The Phase 4b reader tests, the new receipt test and the coder_gate hook test pass; reverting the coder_gate deny fails the hook test.

## Result

Unreadable text gives no calls and no assignments. Assignments inside `if` or `for` bodies are no longer read. A satisfied receipt for unreadable command text is refused.

## Watch

-

## Back-out

Revert the readers and the receipt check together.

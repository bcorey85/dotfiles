---
type: "Change"
change_type: "fixed"
title: "Correct recap owner and prompt-reader classification"
description: "Use the standard owner-bullet format for the branch recap writer and classify the fix-loop test as a script-only reader."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:33:48-06:00"}
seq: 35
kind: "fix"
components: ["script/log-branch-row"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_owner_lines.py::RealFileTest.test_every_bullet_of_the_real_owners_section_is_an_owner_line"
---

## Change

Use the standard owner-bullet format for the branch recap writer and classify the fix-loop test as a script-only reader.

## Evidence

The owner-line and prompt-reader census tests both pass unchanged. Reproducer: `tests/scripts/test_owner_lines.py::RealFileTest.test_every_bullet_of_the_real_owners_section_is_an_owner_line`.

## Result

Use the standard owner-bullet format for the branch recap writer and classify the fix-loop test as a script-only reader.

## Watch

-

## Back-out

-

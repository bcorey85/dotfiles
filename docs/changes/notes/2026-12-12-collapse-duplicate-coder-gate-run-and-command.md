---
type: "Change"
change_type: "changed"
title: "Collapse duplicate coder gate run and command-scope loops"
description: "The coder gate's hook and finish runs share one locked run, and check_scope and review_core drop repeated loops and key lists."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-12T21:09:36-06:00"}
seq: 54
kind: "fix"
components: ["script/coder-gate", "script/check-scope", "script/review-core"]
evidence: ["tests"]
watches: []
test: ""
queue: ["520", "521", "522", "430"]
---

## Change

`claude/.claude/scripts/code/coder_gate.py` runs the hand-back hook and `finish` through one locked run, `_run_gate_under_lock`, and one record builder, `_run_stored_gate`; `clear` and `finish` delete the gate through `delete_gate`, and summary and finish print the outcome lists through `command_lists_text`. `claude/.claude/scripts/lib/check_scope.py` reads each `cargo test` step's options through one `cargo_test_runs` for the test-filter and test-target questions, and `scan_command` reads assigned names through `dropped_assignment_names`. `claude/.claude/scripts/review/review_core.py` names the required finding keys once for the schema and `validate_one_finding`, which `lib/escape_findings.py` shares. `tests/scripts/test_turn_end_gate.py` shares its JSONL, subfolder-file and hook-payload setup. No output, exit code or stored key changes.

## Evidence

Ran the 14 test files that cover these modules and their callers before and after the change.

## Result

806 of 806 tests passed before and after. Lint passed on the four changed files.

## Watch

-

## Back-out

Revert the commit.

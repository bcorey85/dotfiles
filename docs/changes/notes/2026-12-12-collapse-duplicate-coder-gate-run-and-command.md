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
asked: "2026-12-12: The user asked to do all open collapse tickets. This covers only this behavior-preserving refactor of the coder gate and changes no policy the 2026-11-22 HOLD finding governs."
---

## Change

`claude/.claude/scripts/code/coder_gate.py` runs the hand-back hook and `finish` through one locked run, `_run_gate_under_lock`, and one record builder, `_run_stored_gate`; `clear` and `finish` delete the gate through `delete_gate`, and summary and finish print the outcome lists through `command_lists_text`. `claude/.claude/scripts/lib/check_scope.py` reads each `cargo test` step's options through one `cargo_test_runs` for the test-filter and test-target questions, and `scan_command` reads assigned names through `dropped_assignment_names`. `claude/.claude/scripts/review/review_core.py` `validate_one_finding`, which `lib/escape_findings.py` shares, reads the required finding keys from `FINDINGS_SCHEMA`, and its fix and fix-check actions take their files, notes, plan and phase from one `fix_pass_fields`. `tests/scripts/test_turn_end_gate.py` shares its JSONL, subfolder-file and hook-payload setup. No output, exit code or stored key changes.

## Evidence

Ran the 14 test files that cover these modules and their callers before and after the change.

## Result

806 of 806 tests passed before and after. Lint passed on the four changed files.

## Watch

-

## Back-out

Revert the commit.

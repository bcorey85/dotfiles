---
type: "Change"
change_type: "removed"
title: "Remove orphaned base-check helpers"
description: "Remove the unused install probes, log comparisons, and set-difference helper left behind by the old base check."
generated: {"by": "pi/gpt-5.4", "at": "2026-12-10T00:12:37-06:00"}
seq: 1
kind: "fix"
components: ["script/full-check"]
evidence: ["tests"]
watches: []
queue: "203"
---

## Change

Remove the remaining base-check-only code from `claude/.claude/scripts/lib/check_output.py`, `claude/.claude/scripts/lib/script_state_io.py`, and `claude/.claude/scripts/lib/script_utils.py`, plus the orphaned `linked_installs.py` and `number_masking.py` modules. The live virtualenv directory names move to their only caller in `claude/.claude/scripts/code/gate_commands.py`.

## Evidence

A repository caller search found no production call to the removed helpers. The live failure-line assertions and dependency-runner checks remain. The four affected test files passed all 422 remaining tests.

## Result

No live check behavior changes. Pi direct review, 2026-12-10: only cases or assertions whose subject was the deleted code went with it, under the user's 2026-12-06 standing rule.

## Watch

None.

## Back-out

Revert the cleanup commit to restore the unused code and its tests together.

---
type: "Change"
change_type: "changed"
title: "Share coder gate state reads and split its tests by responsibility"
description: "The coder gate shares state loading, summary and run logging. Its tests separate the CLI and hand-back hooks, execution and session pointers, and command scope."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T23:04:48-06:00"}
seq: 59
origin: "session-report"
kind: "fix"
components: ["script/coder-gate"]
evidence: ["census", "tests"]
watches: []
test: ""
asked: "2026-12-12: The user selected issues 542 and 543 to simplify the coder gate and its tests without changing gate policy."
queue: ["542", "543"]
---

## Change

`claude/.claude/scripts/code/coder_gate.py` reads gate state in one place. Summary, clear and finish use the same loaded gate. The hand-back and fallback runs record telemetry after releasing the lock. A missing session target does not redirect the hook to another checkout.

The test modules share the script location, module loader and Git identity. The CLI and fork tests stay in test_coder_gate.py; command execution and session tests move to test_coder_gate_runs.py, and command scope and package tests to test_coder_gate_scope.py.

## Evidence

census, tests

## Result

The gate went from 832 to 774 lines. All 109 test methods matched by class, name and syntax tree before and after the split. The same 168 tests including command and check-output coverage passed before and after. Targeted lint passed.

## Watch

-

## Back-out

Revert the gate and test reorganization together.

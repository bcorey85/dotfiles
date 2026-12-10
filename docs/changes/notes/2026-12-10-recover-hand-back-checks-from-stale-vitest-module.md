---
type: "Change"
change_type: "fixed"
title: "Recover hand-back checks from stale Vitest module paths"
description: "Retry a direct Vitest run if stale module resolution prevents all tests from running."
generated: {"by": "process:pi", "at": "2026-12-10T00:30:23-06:00"}
seq: 2
kind: "fix"
components: ["script/coder-gate"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_coder_gate_vitest.py::VitestHandbackTest.test_a_warmed_module_move_does_not_block_handback"
---

## Change

The coder gate retries a simple `vitest run` once with filesystem module caching disabled if a missing import stopped the run before any tests. It keeps the original failure unless the retry actually passes tests. It does not rewrite project test scripts, compound commands or explicit cache arguments.

## Evidence

census

## Result

On Vitest 4.1.10, warming the cache, moving `entry.ts` into `entry/index.ts`, and leaving its importer unchanged made the original `coder_gate.py finish` deny hand-back. The same stored command passed with the fixed gate.

## Watch

-

## Back-out

Revert the bounded Vitest retry.

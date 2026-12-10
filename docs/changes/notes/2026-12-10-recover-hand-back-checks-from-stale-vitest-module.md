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
test: "tests/scripts/test_coder_gate_commands.py::VitestHandbackTest.test_finish_retries_a_missing_module_with_the_original_target"
---

## Change

With at least 60 seconds left in its budget, the coder gate retries a direct `vitest run` with literal arguments once with filesystem module caching disabled if a missing import stopped all tests. It keeps the original failure unless the retry passes and Vitest’s final `Tests` summary reports a passed test. It leaves project scripts (including `yarn run vitest`), compound commands and runs with an explicit filesystem module cache option unchanged.
Both attempts capture stdout and stderr together so the final runner summary cannot be reordered behind an earlier diagnostic.

## Evidence

census

## Result

On Vitest 4.1.10, warming the cache, moving `entry.ts` into `entry/index.ts`, and leaving its importer unchanged made the original `coder_gate.py finish` deny hand-back. The same stored command passed with the fixed gate.

## Watch

-

## Back-out

Revert the bounded Vitest retry.

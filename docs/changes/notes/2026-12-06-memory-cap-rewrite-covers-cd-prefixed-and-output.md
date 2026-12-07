---
type: "Change"
change_type: "fixed"
title: "Memory-cap rewrite covers cd-prefixed and output-redirected test steps"
description: "Auto-prefix uncapped test commands that open with a plain cd step or redirect output to a log file."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-06T14:33:09-06:00"}
seq: 6
kind: "fix"
components: ["script/memory-cap-scope"]
evidence: ["transcript-replay"]
watches: []
test: "tests/scripts/test_memory_cap_scope.py::HookTest.test_a_cd_and_redirected_test_step_gets_the_prefix_after_cd"
queue: ["memory-cap-hook-still-denies-a-lane-test-run-that", "reviewer-agents-try-test-runs-with-no-memory-cap"]
---

## Change

`memory_cap_scope.is_rewritable_test_run` and `capped_command` now accept plain output/fd-merge redirections (`> log`, `2>&1`) and a leading plain `cd <literal dir> &&` or `cd <literal dir>;` step, placing `CAPPED_PREFIX` right after the `cd` and any leading literal `NAME=value` assignments. Input redirections, heredocs, variable `cd` targets, pipes, and non-`cd` chains remain non-rewritable.

## Evidence

transcript-replay

## Result

Lane runs redirecting test output to a log file and reviewer agents running `cd <repo> && <test command>` get the memory cap added on the first try instead of burning a turn on a deny and retry.

## Watch

-

## Back-out

-

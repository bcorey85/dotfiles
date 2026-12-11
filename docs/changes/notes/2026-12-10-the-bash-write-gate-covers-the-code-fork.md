---
type: "Change"
change_type: "fixed"
title: "The Bash write gate covers the code fork"
description: "The code fork cannot use detected Bash writes to edit repository files instead of dispatching a coder."
generated: {"by": "pi/openai", "at": "2026-12-10T07:51:10-06:00"}
seq: 4
kind: "fix"
components: ["script/coder-gate"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_coder_gate.py::CommandCheckScopeTests.test_a_code_fork_cannot_write_a_repo_file_through_bash"
queue: "415"
---

## Change

`claude/.claude/scripts/code/coder_gate.py` applies its existing Bash write detector to the code fork, in addition to the coder. A denial tells the fork to dispatch a coder and run review before ticking. The check adds no hook process. Its help now distinguishes the write denial, which applies to both roles, from the whole-package test restriction, which still applies only to coders.

## Evidence

census

## Result

A fork `PreToolUse` Bash event with a redirect into the source tree previously passed; it is now denied. The fork's existing Write-tool and missing-review tests still pass. This change does not claim to detect arbitrary program side effects.

## Watch

The reproducing hook test covers the reported write path.

## Back-out

Revert the fork-specific Bash routing and its regression together.

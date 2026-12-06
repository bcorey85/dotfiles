---
type: "Change"
change_type: "fixed"
title: "rg_path_gate rewrites chains and pipelines without allow"
description: "rg_path_gate drops permissionDecision allow and its sibling whitelist (-82 LOC) and rewrites hanging rg inside chains and pipelines via updatedInput."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T09:52:55-06:00"}
seq: 3
kind: "fix"
components: ["script/rg-path-gate"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_rg_path_gate.py::RgPathGateTest.test_chains_and_pipelines_with_hanging_rg_are_rewritten_without_allow"
queue: "replace-rg-path-gate-py-with-a-tiny-rg-path"
---

## Change

Drop `permissionDecision: allow` and the 82-line read-only sibling whitelist from `gates/rg_path_gate.py`. Rewrite hanging `rg` steps inside plain chains and pipelines (`cd /tmp && rg foo | head`) via `updatedInput` with no permission decision so Claude Code's normal permission flow still evaluates the rewritten command.

## Evidence

census

## Result

Eliminates the 129/wk W49 `rg-path-gate` subagent blocks on `cd ... && rg ... | head` while shrinking `rg_path_gate.py` by 82 LOC.

## Watch

-

## Back-out

-

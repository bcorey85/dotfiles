---
type: "Change"
change_type: "fixed"
title: "Block landings on components with a current HOLD"
description: "The merge gate refuses to land onto a component with a current HOLD unless a newer ruling is recorded."
generated: {"by": "pi/gpt-5.4", "at": "2026-12-10T00:00:01-06:00"}
seq: 1
kind: "fix"
components: ["script/merge-gate"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_merge_gate_checks.py::MergeGateChecksTest::test_a_component_on_hold_refuses_without_a_newer_ruling"
queue: "282"
---

## Change

`claude/.claude/scripts/tools/merge_gate.py` uses the latest finding disposition from `build_findings.py settled` alongside existing settled-avoid rules. An old checkout that omits the disposition fails the check rather than skipping it.

## Evidence

The landing-command regression covers a current HOLD with no Settled lesson and a ruling older than the finding.

## Result

The gate refuses before it pushes. A newer user ruling or newer cited finding still allows a landing past a blocking finding.

## Watch

None.

## Back-out

Revert the merge-gate and settled-ruling edits together. The additive agent-evals output is compatible with the older gate.

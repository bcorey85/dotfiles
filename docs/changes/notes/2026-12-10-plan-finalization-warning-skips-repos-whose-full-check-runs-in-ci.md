---
type: "Change"
change_type: "fixed"
title: "Plan finalization warning skips repos whose full check runs in CI"
description: "The no-full-check warning stays quiet for repos whose full check runs in CI and names the review gate's concrete remedy."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-10T12:00:00-06:00"}
seq: 7
kind: "fix"
components: ["script/plan-check"]
evidence: ["reproduction"]
watches: []
test: ""
queue: "407"
---

## Change

The finalization warning no longer fires in a repo whose full check runs in CI. It now gives the same concrete remedy as the review gate's no-check note.

## Evidence

In a temporary directory holding a `spec.md` of "# Spec", "## Approach", "x", `plan_check.py check --final` was run with three setups. An empty directory printed the warning with the remedy and exited 0. A CLAUDE.md with "Full suite: CI" printed no warning and exited 0. A CLAUDE.md with "Quality check: `true`" printed no warning.

## Result

A repo whose full check runs in CI is no longer told to record a check. A repo with no check is told the step to take.

## Watch

-

## Back-out

Revert the full-check-in-CI condition and the shared remedy constant.

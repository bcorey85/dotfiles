---
type: "Change"
change_type: "fixed"
title: "land_lane refuses only plan files the lane adds"
description: "land_lane refuses only docs/plans files the lane adds over the base, so agent-evals, which tracks its plans, can land."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T23:39:11-06:00"}
seq: 43
kind: "fix"
components: ["script/land-lane"]
evidence: ["agent-evals #182 landing, 2026-12-06"]
watches: []
test: ""
---

## Change

stop_on_tracked_plan_files diffs the lane HEAD against the base for added files under docs/plans, in place of listing
every tracked plan file.

## Evidence

Landing agent-evals fix/callers-gate stopped: agent-evals tracks 126 plan files on its base.

## Result

An agent-evals branch lands; a dotfiles lane that adds a plan file is still refused (existing test passes).

## Watch

-

## Back-out

Revert this commit.

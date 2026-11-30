---
type: "Change"
change_type: "added"
title: "plan_check fails a path marked new that the base tree holds"
description: "plan_check.py check fails a plan that marks a backticked path `(new` in an open, non-closing phase when the plan's base tree already holds that path and no earlier phase lists it."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-29T03:59:37-06:00"}
seq: 3
kind: "fix"
components: ["script/plan-check"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_plan_named_path_check.py::MarkedNewPathTest::test_an_existing_component_marked_new_fails_with_its_row"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

A plan could mark an existing file as new, so a phase planned a create where an edit was needed. The check now compares each path an open, non-closing phase marks `(new` with the base tree and fails the plan, naming the line and the path, when the tree holds it. A path that a phase earlier in Phase Status order lists passes, since an uncommitted plan is read against HEAD, which holds what earlier phases landed. Only an exact path match counts.

## Evidence

Tests run the command on real git repos, with the plan committed and uncommitted.

## Result

An existing path marked new exits 1 with one row; an absent path, a looser mark, a symbol mark, a mark in a fence, a done phase or outside a phase, and a path an earlier phase lists exit 0. A base tree that cannot be read gives one not-read line.

## Watch

—

## Back-out

Revert the change; the plan check reads no mark against the tree.

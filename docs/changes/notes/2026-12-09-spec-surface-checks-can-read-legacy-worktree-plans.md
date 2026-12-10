---
type: "Change"
change_type: "fixed"
title: "Spec surface checks can read legacy worktree plans"
description: "Spec surface checks index the owning checkout when an older task directory lives under Git metadata."
generated: {"by": "pi/gpt-6.2-astra", "at": "2026-12-09T20:24:20-06:00"}
seq: 8
kind: "fix"
components: ["script/spec-surfaces"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_spec_surfaces.py::SpecSurfacesTest::test_census_reads_the_checkout_that_owns_the_task"
queue: "321"
---

## Change

The surface checks and coder packet use one plan-to-worktree resolver. The resolver confirms that Git reports the same metadata directory before indexing a linked checkout.

## Evidence

A linked-worktree census previously exited 2 on a task under its Git metadata. It now reports the same view finding as the task under `docs/plans` in the linked checkout. The existing coder packet suite covers both Git-dir layouts.

## Result

Older spec tasks can be checked without moving them or indexing the main checkout by mistake. This does not change ADR deletion rules.

## Watch

-

## Back-out

Revert the plan root resolver change.

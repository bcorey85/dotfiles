---
type: "Change"
change_type: "fixed"
title: "The base lookup of plan check never fetches"
description: "plan_check.py check looks up a plan's base commit with lazy fetching off, so a treeless clone gets a not-read line and no fetch."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T05:26:57-06:00"}
seq: 6
kind: "fix"
components: ["script/plan-check"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_plan_base.py::PlanBaseTest::test_the_base_lookup_in_a_treeless_clone_is_not_read_and_fetches_nothing"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

The base lookup (`git rev-parse`, `git log --diff-filter=A`) ran without `GIT_NO_LAZY_FETCH`, so in a treeless clone it fetched while every read of the base tree refused to. It now goes through `git_tree_files.run_tree_git`, which sets it.

## Evidence

The branch-final /refactor ask, decision 25 of `docs/plans/plan-check-tree-1129/03-decisions.md`.

## Result

The test above fails without the variable. A treeless clone now gives a not-read line where the lookup fetched before.

## Watch

—

## Back-out

Revert the change; the base lookup in a treeless clone fetches again.

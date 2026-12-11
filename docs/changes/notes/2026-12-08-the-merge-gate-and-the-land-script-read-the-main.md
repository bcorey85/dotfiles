---
type: "Change"
change_type: "fixed"
title: "The merge gate and the land script read the main checkout from the lane"
description: "merge_gate and land_lane take the main checkout from the lane's git common dir, so an agent-evals lane lands through the gate; land_lane drops --main."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T15:30:55-06:00"}
seq: 12
kind: "fix"
components: ["script/merge-gate", "script/land-lane"]
evidence: ["incident"]
watches: []
test: "tests/scripts/test_merge_gate.py::MergeGateTest.test_a_lane_of_another_repo_lands_and_pulls_that_repo"
queue: "334"
---

## Change

`claude/.claude/scripts/tools/land_lane.py` `lane_main_checkout` reads the main checkout of the lane's repo. `--main` and `DEFAULT_MAIN` are gone; merge_gate_revert.py keeps its own default. `claude/.claude/scripts/tools/merge_gate.py` runs the preflight, the land and the pull in that checkout, and still trusts its gate files only from the repo that holds the gate.

## Evidence

incident

## Result

The new test fails on master with `git diff HEAD...<sha> failed in <main>`, as seen on 2026-12-08, and passes with the change.

## Watch

-

## Back-out

Revert the commit.

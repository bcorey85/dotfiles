---
type: "Change"
change_type: "fixed"
title: "land_lane lands a lane's plan files when the base tracks plans"
description: "land_lane lands a lane's plan files when the base tracks plans, and its untrack line names only the files the branch adds."
generated: {"by": "claude-code/claude-fable-5-2", "at": "2026-12-07T11:42:35-06:00"}
seq: 14
kind: "fix"
components: ["script/land-lane"]
evidence: ["session report"]
watches: []
test: "tests/scripts/test_land_lane.py::LandLaneTest.test_a_lane_plan_lands_beside_the_plans_the_base_tracks"
queue: "229"
---

## Change

`land_lane.py` `stop_on_tracked_plan_files` returns with no stop when the base already tracks a file under `docs/plans/`. In any other repo it still stops, and the line it prints runs `git rm -r --cached` on the plan files the branch adds, not on the whole `docs/plans` folder. `merge_gate.py` reaches the check through `land_lane.land`, so it gets the same behavior.

## Evidence

session report

## Result

A lane in a repo whose base tracks plans lands its plan beside the others. The stop, and so its untrack line, no longer shows in a repo whose base tracks plans, which is where the line untracked other work's plans.

## Watch

-

## Back-out

-

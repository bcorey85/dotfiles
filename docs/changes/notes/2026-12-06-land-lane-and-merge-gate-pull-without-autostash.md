---
type: "Change"
change_type: "fixed"
title: "land_lane and merge_gate pull without autostash"
description: "land_lane pulls the main checkout fast-forward only and the lane with no autostash; merge_gate prints the ff-only form and reads credit through check_credit."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T22:46:01-06:00"}
seq: 40
kind: "fix"
components: ["script/land-lane", "script/merge-gate"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_land_lane.py::PullFormTest"
---

## Change

- `scripts/tools/land_lane.py`: the main checkout pulls with `git pull --no-rebase --ff-only`; the lane pulls with `git pull --rebase=merges --no-autostash` (`MAIN_PULL`, `LANE_PULL`).
- `scripts/tools/merge_gate.py`: the printed main pull is the ff-only form; `read_branch_credit` falls back to `review_credit.check_credit` when the verify credit does not cover.

## Evidence

tests

## Result

A dirty main never gets a stash, and a diverged main fails loudly instead of rebasing.

## Watch

-

## Back-out

Revert this commit; both pulls return to `--rebase=merges --autostash`.

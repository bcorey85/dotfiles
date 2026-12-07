---
type: "Change"
change_type: "fixed"
title: "land_lane rebuilds the docs/changes pages after merging the base"
description: "land_lane.py rebuilds the docs/changes pages with build_changes.py after it merges the base into a lane, folds them into the merge commit when they changed, and settles a merge conflict that lies only in those pages, so a stale or conflicted page no longer stops a landing."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T20:00:41-06:00"}
seq: 34
kind: "fix"
components: ["script/land-lane", "script/merge-gate"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_land_lane.py::LandLaneTest.test_a_conflict_only_in_a_built_page_is_settled_by_the_rebuild_inside_the_merge_commit"
---

## Change

After merging the base into the lane, `land_lane.py` runs `build_changes.py --root docs/changes` when the lane has docs/changes and agent-evals has the builder, stages the pages and folds them into the merge commit when they changed (a fast-forward is never rewritten). A conflict only in pages directly under docs/changes is settled by the same rebuild; any other conflict still aborts the merge. A failed build undoes the merge and stops.

## Evidence

census

## Result

A stale index.md no longer fails the lane push, and a conflict in changelog.md or index.md no longer aborts the landing.

## Watch

-

## Back-out

Revert the commit.
